"""Task management with realtime updates and notifications."""
import uuid

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.deps import Membership
from app.core.errors import NotFoundError
from app.core.permissions import Role
from app.db.base import utcnow
from app.models.project import Project, Task, TaskComment
from app.schemas.project import TaskCommentCreate, TaskCreate, TaskUpdate
from app.services import audit_service, notification_service, project_service
from app.ws.manager import ws_manager


def get_task(db: Session, membership: Membership, task_id: uuid.UUID) -> Task:
    task = db.scalar(
        select(Task).where(
            Task.id == task_id,
            Task.organization_id == membership.organization_id,
            Task.deleted_at.is_(None),
        )
    )
    if task is None:
        raise NotFoundError("Task not found")
    if membership.role in (Role.EMPLOYEE, Role.CLIENT) and task.project_id is not None:
        # Raises ForbiddenError if the member can't access the parent project.
        project_service.get_project(db, membership, task.project_id)
    return task


def list_tasks(
    db: Session,
    membership: Membership,
    *,
    project_id: uuid.UUID | None = None,
    status: str | None = None,
    assignee_id: uuid.UUID | None = None,
    only_overdue: bool = False,
    search: str | None = None,
    offset: int = 0,
    limit: int = 50,
) -> tuple[list[Task], int]:
    query = select(Task).where(
        Task.organization_id == membership.organization_id, Task.deleted_at.is_(None)
    )
    if membership.role == Role.EMPLOYEE:
        from app.models.project import ProjectMember

        query = query.where(
            (Task.assignee_id == membership.user.id)
            | Task.project_id.in_(
                select(ProjectMember.project_id).where(ProjectMember.user_id == membership.user.id)
            )
        )
    elif membership.role == Role.CLIENT:
        query = query.where(
            Task.project_id.in_(
                select(Project.id).where(Project.client_id == membership.client_id)
            )
        )
    if project_id:
        query = query.where(Task.project_id == project_id)
    if status:
        query = query.where(Task.status == status)
    if assignee_id:
        query = query.where(Task.assignee_id == assignee_id)
    if only_overdue:
        query = query.where(Task.due_date < utcnow().date(), Task.status != "done")
    if search:
        query = query.where(Task.title.ilike(f"%{search.strip()}%"))
    total = db.scalar(select(func.count()).select_from(query.subquery())) or 0
    tasks = list(
        db.scalars(query.order_by(Task.created_at.desc()).offset(offset).limit(limit)).all()
    )
    return tasks, total


def _broadcast_task_event(db: Session, task: Task, event: str) -> None:
    """Push realtime task updates to members of the task's project."""
    if task.project_id is None:
        return
    from app.models.project import ProjectMember

    user_ids = db.scalars(
        select(ProjectMember.user_id).where(ProjectMember.project_id == task.project_id)
    ).all()
    payload = {
        "type": event,
        "data": {
            "task_id": str(task.id),
            "project_id": str(task.project_id),
            "title": task.title,
            "status": task.status,
        },
    }
    for user_id in user_ids:
        ws_manager.send_to_user_threadsafe(str(user_id), payload)


def create_task(
    db: Session, membership: Membership, data: TaskCreate, *, created_by_ai: bool = False
) -> Task:
    if data.project_id is not None:
        project_service.get_project(db, membership, data.project_id)  # validates access
    task = Task(
        organization_id=membership.organization_id,
        created_by_ai=created_by_ai,
        **data.model_dump(),
    )
    if task.status == "done":
        task.completed_at = utcnow()
    db.add(task)
    db.flush()
    if task.assignee_id and task.assignee_id != membership.user.id:
        notification_service.notify(
            db,
            organization_id=membership.organization_id,
            user_id=task.assignee_id,
            kind="task_assigned",
            title=f"{membership.user.full_name} assigned you a task",
            body=task.title,
            link=f"/tasks?task={task.id}",
        )
    audit_service.record(
        db,
        organization_id=membership.organization_id,
        actor_id=membership.user.id,
        actor_label="ai" if created_by_ai else membership.actor_label,
        action="task.created_by_ai" if created_by_ai else "task.created",
        resource_type="task",
        resource_id=task.id,
        meta={"title": task.title},
    )
    if task.project_id is not None:
        project = db.get(Project, task.project_id)
        if project is not None:
            project_service.recompute_health(db, project)
    _broadcast_task_event(db, task, "task_created")
    return task


def update_task(db: Session, membership: Membership, task_id: uuid.UUID, data: TaskUpdate) -> Task:
    task = get_task(db, membership, task_id)
    changes = data.model_dump(exclude_unset=True)
    old_assignee = task.assignee_id
    for field, value in changes.items():
        setattr(task, field, value)
    if changes.get("status") == "done" and task.completed_at is None:
        task.completed_at = utcnow()
    elif "status" in changes and changes["status"] != "done":
        task.completed_at = None
    if task.assignee_id and task.assignee_id not in (old_assignee, membership.user.id):
        notification_service.notify(
            db,
            organization_id=membership.organization_id,
            user_id=task.assignee_id,
            kind="task_assigned",
            title=f"{membership.user.full_name} assigned you a task",
            body=task.title,
            link=f"/tasks?task={task.id}",
        )
    audit_service.record(
        db,
        organization_id=membership.organization_id,
        actor_id=membership.user.id,
        actor_label=membership.actor_label,
        action="task.updated",
        resource_type="task",
        resource_id=task.id,
        meta={"fields": sorted(changes.keys())},
    )
    if task.project_id is not None:
        project = db.get(Project, task.project_id)
        if project is not None:
            project_service.recompute_health(db, project)
    _broadcast_task_event(db, task, "task_updated")
    return task


def delete_task(db: Session, membership: Membership, task_id: uuid.UUID) -> None:
    task = get_task(db, membership, task_id)
    task.deleted_at = utcnow()
    audit_service.record(
        db,
        organization_id=membership.organization_id,
        actor_id=membership.user.id,
        actor_label=membership.actor_label,
        action="task.deleted",
        resource_type="task",
        resource_id=task.id,
    )


def add_comment(
    db: Session, membership: Membership, task_id: uuid.UUID, data: TaskCommentCreate
) -> TaskComment:
    task = get_task(db, membership, task_id)
    comment = TaskComment(task_id=task.id, author_id=membership.user.id, content=data.content)
    db.add(comment)
    db.flush()
    if task.assignee_id and task.assignee_id != membership.user.id:
        notification_service.notify(
            db,
            organization_id=membership.organization_id,
            user_id=task.assignee_id,
            kind="task_comment",
            title=f"{membership.user.full_name} commented on \"{task.title}\"",
            body=data.content[:200],
            link=f"/tasks?task={task.id}",
        )
    _broadcast_task_event(db, task, "task_comment_added")
    return comment
