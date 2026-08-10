"""Lead management service. Every query is scoped to the organization."""
import uuid

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.api.deps import Membership
from app.core.errors import NotFoundError
from app.db.base import utcnow
from app.models.crm import Lead, LeadActivity, LeadScore
from app.schemas.crm import LeadActivityCreate, LeadCreate, LeadUpdate
from app.services import audit_service


def _base_query(organization_id: uuid.UUID):
    return select(Lead).where(Lead.organization_id == organization_id, Lead.deleted_at.is_(None))


def get_lead(db: Session, membership: Membership, lead_id: uuid.UUID) -> Lead:
    lead = db.scalar(_base_query(membership.organization_id).where(Lead.id == lead_id))
    if lead is None:
        raise NotFoundError("Lead not found")
    return lead


def list_leads(
    db: Session,
    membership: Membership,
    *,
    search: str | None = None,
    status: str | None = None,
    source: str | None = None,
    priority: str | None = None,
    assigned_to_id: uuid.UUID | None = None,
    sort_by: str = "created_at",
    sort_dir: str = "desc",
    offset: int = 0,
    limit: int = 20,
) -> tuple[list[Lead], int]:
    query = _base_query(membership.organization_id)
    if search:
        pattern = f"%{search.strip()}%"
        query = query.where(
            or_(Lead.name.ilike(pattern), Lead.company.ilike(pattern), Lead.email.ilike(pattern))
        )
    if status:
        query = query.where(Lead.status == status)
    if source:
        query = query.where(Lead.source == source)
    if priority:
        query = query.where(Lead.priority == priority)
    if assigned_to_id:
        query = query.where(Lead.assigned_to_id == assigned_to_id)

    total = db.scalar(select(func.count()).select_from(query.subquery())) or 0

    sort_columns = {
        "created_at": Lead.created_at,
        "name": Lead.name,
        "budget": Lead.budget,
        "status": Lead.status,
        "expected_close_date": Lead.expected_close_date,
        "last_activity_at": Lead.last_activity_at,
    }
    column = sort_columns.get(sort_by, Lead.created_at)
    query = query.order_by(column.desc() if sort_dir == "desc" else column.asc())
    leads = list(db.scalars(query.offset(offset).limit(limit)).all())
    return leads, total


def create_lead(db: Session, membership: Membership, data: LeadCreate) -> Lead:
    lead = Lead(organization_id=membership.organization_id, **data.model_dump())
    lead.last_activity_at = utcnow()
    db.add(lead)
    db.flush()
    db.add(
        LeadActivity(
            lead_id=lead.id,
            organization_id=membership.organization_id,
            actor_id=membership.user.id,
            kind="created",
            content="Lead created",
        )
    )
    audit_service.record(
        db,
        organization_id=membership.organization_id,
        actor_id=membership.user.id,
        actor_label=membership.actor_label,
        action="lead.created",
        resource_type="lead",
        resource_id=lead.id,
        meta={"name": lead.name},
    )
    return lead


def update_lead(db: Session, membership: Membership, lead_id: uuid.UUID, data: LeadUpdate) -> Lead:
    lead = get_lead(db, membership, lead_id)
    changes = data.model_dump(exclude_unset=True)
    old_status = lead.status
    for field, value in changes.items():
        setattr(lead, field, value)
    lead.last_activity_at = utcnow()
    if "status" in changes and changes["status"] != old_status:
        db.add(
            LeadActivity(
                lead_id=lead.id,
                organization_id=membership.organization_id,
                actor_id=membership.user.id,
                kind="status_change",
                content=f"Status changed from {old_status} to {changes['status']}",
                meta={"from": old_status, "to": changes["status"]},
            )
        )
    audit_service.record(
        db,
        organization_id=membership.organization_id,
        actor_id=membership.user.id,
        actor_label=membership.actor_label,
        action="lead.updated",
        resource_type="lead",
        resource_id=lead.id,
        meta={"fields": sorted(changes.keys())},
    )
    return lead


def archive_lead(db: Session, membership: Membership, lead_id: uuid.UUID) -> None:
    lead = get_lead(db, membership, lead_id)
    lead.deleted_at = utcnow()
    audit_service.record(
        db,
        organization_id=membership.organization_id,
        actor_id=membership.user.id,
        actor_label=membership.actor_label,
        action="lead.archived",
        resource_type="lead",
        resource_id=lead.id,
    )


def add_activity(
    db: Session, membership: Membership, lead_id: uuid.UUID, data: LeadActivityCreate
) -> LeadActivity:
    lead = get_lead(db, membership, lead_id)
    activity = LeadActivity(
        lead_id=lead.id,
        organization_id=membership.organization_id,
        actor_id=membership.user.id,
        kind=data.kind,
        content=data.content,
    )
    lead.last_activity_at = utcnow()
    db.add(activity)
    db.flush()
    return activity


def list_activities(db: Session, membership: Membership, lead_id: uuid.UUID) -> list[LeadActivity]:
    lead = get_lead(db, membership, lead_id)
    return list(
        db.scalars(
            select(LeadActivity)
            .where(LeadActivity.lead_id == lead.id)
            .order_by(LeadActivity.created_at.desc())
            .limit(200)
        ).all()
    )


def latest_score(db: Session, lead_id: uuid.UUID) -> LeadScore | None:
    return db.scalar(
        select(LeadScore).where(LeadScore.lead_id == lead_id).order_by(LeadScore.created_at.desc()).limit(1)
    )
