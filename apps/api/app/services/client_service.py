"""Client management + data-driven client health."""
import uuid
from datetime import timedelta

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session, selectinload

from app.api.deps import Membership
from app.core.errors import ForbiddenError, NotFoundError
from app.core.permissions import Role
from app.db.base import utcnow
from app.models.crm import Client, ClientContact, ClientNote
from app.models.invoice import Invoice
from app.models.project import Project, Task
from app.schemas.crm import ClientCreate, ClientNoteCreate, ClientUpdate
from app.services import audit_service


def _base_query(organization_id: uuid.UUID):
    return (
        select(Client)
        .where(Client.organization_id == organization_id, Client.deleted_at.is_(None))
        .options(selectinload(Client.contacts))
    )


def get_client(db: Session, membership: Membership, client_id: uuid.UUID) -> Client:
    # CLIENT-role members may only see their own client record.
    if membership.role == Role.CLIENT and membership.client_id != client_id:
        raise ForbiddenError("Not allowed to access this client")
    client = db.scalar(_base_query(membership.organization_id).where(Client.id == client_id))
    if client is None:
        raise NotFoundError("Client not found")
    return client


def list_clients(
    db: Session,
    membership: Membership,
    *,
    search: str | None = None,
    status: str | None = None,
    offset: int = 0,
    limit: int = 20,
) -> tuple[list[Client], int]:
    query = _base_query(membership.organization_id)
    if membership.role == Role.CLIENT:
        query = query.where(Client.id == membership.client_id)
    if search:
        pattern = f"%{search.strip()}%"
        query = query.where(or_(Client.name.ilike(pattern), Client.company.ilike(pattern)))
    if status:
        query = query.where(Client.status == status)
    total = db.scalar(select(func.count()).select_from(query.subquery())) or 0
    clients = list(db.scalars(query.order_by(Client.name).offset(offset).limit(limit)).all())
    return clients, total


def create_client(db: Session, membership: Membership, data: ClientCreate) -> Client:
    payload = data.model_dump(exclude={"contacts"})
    client = Client(organization_id=membership.organization_id, **payload)
    db.add(client)
    db.flush()
    for contact in data.contacts:
        db.add(ClientContact(client_id=client.id, **contact.model_dump()))
    audit_service.record(
        db,
        organization_id=membership.organization_id,
        actor_id=membership.user.id,
        actor_label=membership.actor_label,
        action="client.created",
        resource_type="client",
        resource_id=client.id,
        meta={"name": client.name},
    )
    return client


def update_client(db: Session, membership: Membership, client_id: uuid.UUID, data: ClientUpdate) -> Client:
    client = get_client(db, membership, client_id)
    changes = data.model_dump(exclude_unset=True)
    for field, value in changes.items():
        setattr(client, field, value)
    audit_service.record(
        db,
        organization_id=membership.organization_id,
        actor_id=membership.user.id,
        actor_label=membership.actor_label,
        action="client.updated",
        resource_type="client",
        resource_id=client.id,
        meta={"fields": sorted(changes.keys())},
    )
    return client


def archive_client(db: Session, membership: Membership, client_id: uuid.UUID) -> None:
    client = get_client(db, membership, client_id)
    client.deleted_at = utcnow()
    audit_service.record(
        db,
        organization_id=membership.organization_id,
        actor_id=membership.user.id,
        actor_label=membership.actor_label,
        action="client.archived",
        resource_type="client",
        resource_id=client.id,
    )


def add_note(db: Session, membership: Membership, client_id: uuid.UUID, data: ClientNoteCreate) -> ClientNote:
    client = get_client(db, membership, client_id)
    note = ClientNote(
        client_id=client.id,
        organization_id=membership.organization_id,
        author_id=membership.user.id,
        content=data.content,
    )
    db.add(note)
    return note


def client_health(db: Session, membership: Membership, client_id: uuid.UUID) -> dict:
    """Health computed from real invoice/project/task data — no hardcoding."""
    client = get_client(db, membership, client_id)
    org_id = membership.organization_id
    now = utcnow()
    today = now.date()

    overdue_invoices = db.scalar(
        select(func.count(Invoice.id)).where(
            Invoice.organization_id == org_id,
            Invoice.client_id == client.id,
            Invoice.deleted_at.is_(None),
            Invoice.status.in_(["sent", "overdue"]),
            Invoice.due_date < today,
        )
    ) or 0
    outstanding_amount = float(
        db.scalar(
            select(func.coalesce(func.sum(Invoice.total - Invoice.amount_paid), 0)).where(
                Invoice.organization_id == org_id,
                Invoice.client_id == client.id,
                Invoice.deleted_at.is_(None),
                Invoice.status.in_(["sent", "overdue"]),
            )
        )
        or 0
    )
    active_projects = db.scalar(
        select(func.count(Project.id)).where(
            Project.organization_id == org_id,
            Project.client_id == client.id,
            Project.deleted_at.is_(None),
            Project.status.in_(["planning", "in_progress", "review"]),
        )
    ) or 0
    critical_projects = db.scalar(
        select(func.count(Project.id)).where(
            Project.organization_id == org_id,
            Project.client_id == client.id,
            Project.deleted_at.is_(None),
            Project.health == "critical",
        )
    ) or 0
    recent_activity = db.scalar(
        select(func.count(Task.id))
        .select_from(Task)
        .join(Project, Task.project_id == Project.id)
        .where(
            Project.client_id == client.id,
            Task.organization_id == org_id,
            Task.updated_at >= now - timedelta(days=14),
        )
    ) or 0

    factors: list[str] = []
    score = 0
    if overdue_invoices == 0:
        factors.append("Payments on time")
    else:
        factors.append(f"{overdue_invoices} overdue invoice(s)")
        score += min(overdue_invoices * 2, 4)
    if active_projects > 0:
        factors.append(f"{active_projects} active project(s)")
    else:
        factors.append("No active projects")
        score += 1
    if critical_projects > 0:
        factors.append(f"{critical_projects} project(s) in critical state")
        score += 2
    if recent_activity > 0:
        factors.append("Recent engagement in the last 14 days")
    else:
        factors.append("No activity in the last 14 days")
        score += 1

    status = "healthy" if score <= 1 else "at_risk" if score <= 3 else "critical"
    return {
        "status": status,
        "factors": factors,
        "metrics": {
            "overdue_invoices": overdue_invoices,
            "outstanding_amount": outstanding_amount,
            "active_projects": active_projects,
            "critical_projects": critical_projects,
            "recent_task_updates": recent_activity,
        },
    }
