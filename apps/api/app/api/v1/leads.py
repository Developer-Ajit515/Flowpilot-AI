import uuid

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.api.deps import Membership, require_permission
from app.core.permissions import Permission
from app.db.session import get_db
from app.schemas.common import MessageResponse, Page
from app.schemas.crm import (
    LeadActivityCreate,
    LeadActivityOut,
    LeadCreate,
    LeadOut,
    LeadScoreOut,
    LeadUpdate,
)
from app.services import lead_service

router = APIRouter(prefix="/leads", tags=["leads"])


def _to_out(db: Session, lead) -> LeadOut:
    out = LeadOut.model_validate(lead)
    score = lead_service.latest_score(db, lead.id)
    if score is not None:
        out.latest_score = LeadScoreOut.model_validate(score)
    return out


@router.get("", response_model=Page[LeadOut])
def list_leads(
    search: str | None = None,
    status: str | None = None,
    source: str | None = None,
    priority: str | None = None,
    sort_by: str = "created_at",
    sort_dir: str = Query(default="desc", pattern="^(asc|desc)$"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    membership: Membership = Depends(require_permission(Permission.LEADS_READ)),
    db: Session = Depends(get_db),
):
    leads, total = lead_service.list_leads(
        db,
        membership,
        search=search,
        status=status,
        source=source,
        priority=priority,
        sort_by=sort_by,
        sort_dir=sort_dir,
        offset=(page - 1) * page_size,
        limit=page_size,
    )
    return Page(items=[_to_out(db, lead) for lead in leads], total=total, page=page, page_size=page_size)


@router.post("", response_model=LeadOut, status_code=201)
def create_lead(
    data: LeadCreate,
    membership: Membership = Depends(require_permission(Permission.LEADS_WRITE)),
    db: Session = Depends(get_db),
):
    return _to_out(db, lead_service.create_lead(db, membership, data))


@router.get("/{lead_id}", response_model=LeadOut)
def get_lead(
    lead_id: uuid.UUID,
    membership: Membership = Depends(require_permission(Permission.LEADS_READ)),
    db: Session = Depends(get_db),
):
    return _to_out(db, lead_service.get_lead(db, membership, lead_id))


@router.patch("/{lead_id}", response_model=LeadOut)
def update_lead(
    lead_id: uuid.UUID,
    data: LeadUpdate,
    membership: Membership = Depends(require_permission(Permission.LEADS_WRITE)),
    db: Session = Depends(get_db),
):
    return _to_out(db, lead_service.update_lead(db, membership, lead_id, data))


@router.delete("/{lead_id}", response_model=MessageResponse)
def archive_lead(
    lead_id: uuid.UUID,
    membership: Membership = Depends(require_permission(Permission.LEADS_WRITE)),
    db: Session = Depends(get_db),
):
    lead_service.archive_lead(db, membership, lead_id)
    return MessageResponse(message="Lead archived")


@router.get("/{lead_id}/activities", response_model=list[LeadActivityOut])
def list_activities(
    lead_id: uuid.UUID,
    membership: Membership = Depends(require_permission(Permission.LEADS_READ)),
    db: Session = Depends(get_db),
):
    return [
        LeadActivityOut.model_validate(a)
        for a in lead_service.list_activities(db, membership, lead_id)
    ]


@router.post("/{lead_id}/activities", response_model=LeadActivityOut, status_code=201)
def add_activity(
    lead_id: uuid.UUID,
    data: LeadActivityCreate,
    membership: Membership = Depends(require_permission(Permission.LEADS_WRITE)),
    db: Session = Depends(get_db),
):
    return LeadActivityOut.model_validate(lead_service.add_activity(db, membership, lead_id, data))


@router.post("/{lead_id}/score", response_model=LeadScoreOut)
def score_lead(
    lead_id: uuid.UUID,
    membership: Membership = Depends(require_permission(Permission.LEADS_READ)),
    db: Session = Depends(get_db),
):
    from app.ml.predict import score_lead as ml_score_lead

    lead = lead_service.get_lead(db, membership, lead_id)
    return LeadScoreOut.model_validate(ml_score_lead(db, membership, lead))


@router.get("/{lead_id}/scores", response_model=list[LeadScoreOut])
def score_history(
    lead_id: uuid.UUID,
    membership: Membership = Depends(require_permission(Permission.LEADS_READ)),
    db: Session = Depends(get_db),
):
    lead = lead_service.get_lead(db, membership, lead_id)
    return [LeadScoreOut.model_validate(s) for s in lead.scores[:20]]
