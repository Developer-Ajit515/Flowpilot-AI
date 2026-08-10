import uuid

from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.deps import Membership, require_permission
from app.core.errors import BadRequestError, NotFoundError
from app.core.permissions import Permission
from app.db.session import get_db
from app.models.meeting import Meeting, MeetingTask
from app.schemas.ai import MeetingAnalyzeRequest, MeetingOut, MeetingTaskOut
from app.schemas.common import Page
from app.schemas.project import TaskCreate
from app.services import task_service

router = APIRouter(prefix="/meetings", tags=["meetings"])


@router.post("/analyze", response_model=MeetingOut)
def analyze(
    data: MeetingAnalyzeRequest,
    membership: Membership = Depends(require_permission(Permission.AI_USE)),
    db: Session = Depends(get_db),
):
    from app.ai.meeting_intelligence import analyze_meeting

    meeting = analyze_meeting(
        db,
        membership,
        title=data.title,
        transcript=data.transcript,
        project_id=data.project_id,
        client_id=data.client_id,
    )
    return MeetingOut.model_validate(meeting)


@router.get("", response_model=Page[MeetingOut])
def list_meetings(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    membership: Membership = Depends(require_permission(Permission.AI_USE)),
    db: Session = Depends(get_db),
):
    query = select(Meeting).where(Meeting.organization_id == membership.organization_id)
    total = db.scalar(select(func.count()).select_from(query.subquery())) or 0
    meetings = db.scalars(
        query.order_by(Meeting.created_at.desc()).offset((page - 1) * page_size).limit(page_size)
    ).all()
    return Page(
        items=[MeetingOut.model_validate(m) for m in meetings],
        total=total,
        page=page,
        page_size=page_size,
    )


def _get_meeting(db: Session, membership: Membership, meeting_id: uuid.UUID) -> Meeting:
    meeting = db.scalar(
        select(Meeting).where(
            Meeting.id == meeting_id, Meeting.organization_id == membership.organization_id
        )
    )
    if meeting is None:
        raise NotFoundError("Meeting not found")
    return meeting


@router.get("/{meeting_id}", response_model=MeetingOut)
def get_meeting(
    meeting_id: uuid.UUID,
    membership: Membership = Depends(require_permission(Permission.AI_USE)),
    db: Session = Depends(get_db),
):
    return MeetingOut.model_validate(_get_meeting(db, membership, meeting_id))


@router.get("/{meeting_id}/tasks", response_model=list[MeetingTaskOut])
def meeting_tasks(
    meeting_id: uuid.UUID,
    membership: Membership = Depends(require_permission(Permission.AI_USE)),
    db: Session = Depends(get_db),
):
    meeting = _get_meeting(db, membership, meeting_id)
    return [MeetingTaskOut.model_validate(t) for t in meeting.extracted_tasks]


@router.post("/{meeting_id}/tasks/{meeting_task_id}/approve", response_model=MeetingTaskOut)
def approve_meeting_task(
    meeting_id: uuid.UUID,
    meeting_task_id: uuid.UUID,
    membership: Membership = Depends(require_permission(Permission.AI_ACTIONS_APPROVE)),
    db: Session = Depends(get_db),
):
    meeting = _get_meeting(db, membership, meeting_id)
    meeting_task = db.scalar(
        select(MeetingTask).where(
            MeetingTask.id == meeting_task_id, MeetingTask.meeting_id == meeting.id
        )
    )
    if meeting_task is None:
        raise NotFoundError("Meeting task not found")
    if meeting_task.status != "pending":
        raise BadRequestError(f"Meeting task is already {meeting_task.status}")

    due_date = None
    if meeting_task.due_date_hint:
        # Only trust the hint when it parses as an ISO date.
        import datetime

        try:
            due_date = datetime.date.fromisoformat(meeting_task.due_date_hint.strip())
        except ValueError:
            due_date = None
    task = task_service.create_task(
        db,
        membership,
        TaskCreate(
            title=meeting_task.title,
            description=(meeting_task.description or "")
            + (f"\n\nSuggested owner: {meeting_task.owner_hint}" if meeting_task.owner_hint else "")
            + f"\n\nExtracted from meeting: {meeting.title}",
            project_id=meeting.project_id,
            priority=meeting_task.priority,
            due_date=due_date,
        ),
        created_by_ai=True,
    )
    meeting_task.status = "approved"
    meeting_task.created_task_id = task.id
    return MeetingTaskOut.model_validate(meeting_task)


@router.post("/{meeting_id}/tasks/{meeting_task_id}/reject", response_model=MeetingTaskOut)
def reject_meeting_task(
    meeting_id: uuid.UUID,
    meeting_task_id: uuid.UUID,
    membership: Membership = Depends(require_permission(Permission.AI_ACTIONS_APPROVE)),
    db: Session = Depends(get_db),
):
    meeting = _get_meeting(db, membership, meeting_id)
    meeting_task = db.scalar(
        select(MeetingTask).where(
            MeetingTask.id == meeting_task_id, MeetingTask.meeting_id == meeting.id
        )
    )
    if meeting_task is None:
        raise NotFoundError("Meeting task not found")
    meeting_task.status = "rejected"
    return MeetingTaskOut.model_validate(meeting_task)
