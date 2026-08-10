import uuid

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.api.deps import Membership, get_current_membership, require_permission
from app.core.permissions import Permission
from app.db.session import get_db
from app.schemas.common import MessageResponse, Page
from app.schemas.project import TaskCommentCreate, TaskCommentOut, TaskCreate, TaskOut, TaskUpdate
from app.services import task_service

router = APIRouter(prefix="/tasks", tags=["tasks"])


@router.get("", response_model=Page[TaskOut])
def list_tasks(
    project_id: uuid.UUID | None = None,
    status: str | None = None,
    assignee_id: uuid.UUID | None = None,
    only_overdue: bool = False,
    search: str | None = None,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=50, ge=1, le=100),
    membership: Membership = Depends(get_current_membership),
    db: Session = Depends(get_db),
):
    tasks, total = task_service.list_tasks(
        db,
        membership,
        project_id=project_id,
        status=status,
        assignee_id=assignee_id,
        only_overdue=only_overdue,
        search=search,
        offset=(page - 1) * page_size,
        limit=page_size,
    )
    return Page(
        items=[TaskOut.model_validate(t) for t in tasks], total=total, page=page, page_size=page_size
    )


@router.post("", response_model=TaskOut, status_code=201)
def create_task(
    data: TaskCreate,
    membership: Membership = Depends(require_permission(Permission.TASKS_WRITE)),
    db: Session = Depends(get_db),
):
    return TaskOut.model_validate(task_service.create_task(db, membership, data))


@router.get("/{task_id}", response_model=TaskOut)
def get_task(
    task_id: uuid.UUID,
    membership: Membership = Depends(get_current_membership),
    db: Session = Depends(get_db),
):
    return TaskOut.model_validate(task_service.get_task(db, membership, task_id))


@router.patch("/{task_id}", response_model=TaskOut)
def update_task(
    task_id: uuid.UUID,
    data: TaskUpdate,
    membership: Membership = Depends(require_permission(Permission.TASKS_WRITE)),
    db: Session = Depends(get_db),
):
    return TaskOut.model_validate(task_service.update_task(db, membership, task_id, data))


@router.delete("/{task_id}", response_model=MessageResponse)
def delete_task(
    task_id: uuid.UUID,
    membership: Membership = Depends(require_permission(Permission.TASKS_WRITE)),
    db: Session = Depends(get_db),
):
    task_service.delete_task(db, membership, task_id)
    return MessageResponse(message="Task deleted")


@router.get("/{task_id}/comments", response_model=list[TaskCommentOut])
def list_comments(
    task_id: uuid.UUID,
    membership: Membership = Depends(get_current_membership),
    db: Session = Depends(get_db),
):
    task = task_service.get_task(db, membership, task_id)
    return [TaskCommentOut.model_validate(c) for c in task.comments[:200]]


@router.post("/{task_id}/comments", response_model=TaskCommentOut, status_code=201)
def add_comment(
    task_id: uuid.UUID,
    data: TaskCommentCreate,
    membership: Membership = Depends(get_current_membership),
    db: Session = Depends(get_db),
):
    return TaskCommentOut.model_validate(task_service.add_comment(db, membership, task_id, data))
