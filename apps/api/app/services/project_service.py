"""Projects, membership, and deterministic project-health calculation."""
import uuid
from datetime import timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from app.api.deps import Membership
from app.core.errors import ForbiddenError, NotFoundError
from app.core.permissions import Role
from app.db.base import utcnow
from app.models.project import Project, ProjectMember, Task
from app.schemas.project import ProjectCreate, ProjectUpdate
from app.services import audit_service


def _base_query(organization_id: uuid.UUID):
    return (
        select(Project)
        .where(Project.organization_id == organization_id, Project.deleted_at.is_(None))
        .options(selectinload(Project.members))
    )


def _scope_for_role(query, membership: Membership):
    """EMPLOYEEs see only projects they are members of; CLIENTs only their client's."""
    if membership.role == Role.CLIENT:
        return query.where(Project.client_id == membership.client_id)
    if membership.role == Role.EMPLOYEE:
        return query.where(
            Project.id.in_(
                select(ProjectMember.project_id).where(ProjectMember.user_id == membership.user.id)
            )
        )
    return query


def get_project(db: Session, membership: Membership, project_id: uuid.UUID) -> Project:
    query = _scope_for_role(_base_query(membership.organization_id), membership)
    project = db.scalar(query.where(Project.id == project_id))
    if project is None:
        # Distinguish "doesn't exist in org" from "exists but not assigned".
        exists = db.scalar(
            select(Project.id).where(
                Project.id == project_id,
                Project.organization_id == membership.organization_id,
                Project.deleted_at.is_(None),
            )
        )
        if exists is not None:
            raise ForbiddenError("You do not have access to this project")
        raise NotFoundError("Project not found")
    return project


def list_projects(
    db: Session,
    membership: Membership,
    *,
    search: str | None = None,
    status: str | None = None,
    client_id: uuid.UUID | None = None,
    offset: int = 0,
    limit: int = 20,
) -> tuple[list[Project], int]:
    query = _scope_for_role(_base_query(membership.organization_id), membership)
    if search:
        query = query.where(Project.name.ilike(f"%{search.strip()}%"))
    if status:
        query = query.where(Project.status == status)
    if client_id:
        query = query.where(Project.client_id == client_id)
    total = db.scalar(select(func.count()).select_from(query.subquery())) or 0
    projects = list(
        db.scalars(query.order_by(Project.created_at.desc()).offset(offset).limit(limit)).all()
    )
    return projects, total


def task_counts(db: Session, project_ids: list[uuid.UUID]) -> dict[uuid.UUID, dict[str, int]]:
    if not project_ids:
        return {}
    rows = db.execute(
        select(Task.project_id, Task.status, func.count(Task.id))
        .where(Task.project_id.in_(project_ids), Task.deleted_at.is_(None))
        .group_by(Task.project_id, Task.status)
    ).all()
    result: dict[uuid.UUID, dict[str, int]] = {pid: {} for pid in project_ids}
    for pid, status, count in rows:
        result.setdefault(pid, {})[status] = count
    return result


def create_project(db: Session, membership: Membership, data: ProjectCreate) -> Project:
    payload = data.model_dump(exclude={"member_ids"})
    project = Project(organization_id=membership.organization_id, **payload)
    db.add(project)
    db.flush()
    member_ids = set(data.member_ids) | {membership.user.id}
    for user_id in member_ids:
        role = "lead" if user_id == membership.user.id else "member"
        db.add(ProjectMember(project_id=project.id, user_id=user_id, role=role))
    audit_service.record(
        db,
        organization_id=membership.organization_id,
        actor_id=membership.user.id,
        actor_label=membership.actor_label,
        action="project.created",
        resource_type="project",
        resource_id=project.id,
        meta={"name": project.name},
    )
    recompute_health(db, project)
    return project


def update_project(db: Session, membership: Membership, project_id: uuid.UUID, data: ProjectUpdate) -> Project:
    project = get_project(db, membership, project_id)
    changes = data.model_dump(exclude_unset=True)
    for field, value in changes.items():
        setattr(project, field, value)
    if changes.get("status") == "completed" and project.completed_at is None:
        project.completed_at = utcnow()
    audit_service.record(
        db,
        organization_id=membership.organization_id,
        actor_id=membership.user.id,
        actor_label=membership.actor_label,
        action="project.updated",
        resource_type="project",
        resource_id=project.id,
        meta={"fields": sorted(changes.keys())},
    )
    recompute_health(db, project)
    return project


def archive_project(db: Session, membership: Membership, project_id: uuid.UUID) -> None:
    project = get_project(db, membership, project_id)
    project.deleted_at = utcnow()
    audit_service.record(
        db,
        organization_id=membership.organization_id,
        actor_id=membership.user.id,
        actor_label=membership.actor_label,
        action="project.archived",
        resource_type="project",
        resource_id=project.id,
    )


def add_member(db: Session, membership: Membership, project_id: uuid.UUID, user_id: uuid.UUID) -> None:
    project = get_project(db, membership, project_id)
    existing = db.scalar(
        select(ProjectMember).where(
            ProjectMember.project_id == project.id, ProjectMember.user_id == user_id
        )
    )
    if existing is None:
        db.add(ProjectMember(project_id=project.id, user_id=user_id))


def compute_health(db: Session, project: Project) -> dict:
    """Deterministic health from overdue tasks, completion rate, deadline
    proximity, and blockers. Returns {health, score, factors, metrics}."""
    today = utcnow().date()
    rows = db.execute(
        select(Task.status, Task.due_date, Task.is_blocked)
        .where(Task.project_id == project.id, Task.deleted_at.is_(None))
    ).all()

    total = len(rows)
    done = sum(1 for r in rows if r[0] == "done")
    overdue = sum(1 for r in rows if r[1] is not None and r[1] < today and r[0] != "done")
    blocked = sum(1 for r in rows if r[2] and r[0] != "done")
    completion_rate = (done / total) if total else 0.0

    score = 0
    factors: list[str] = []
    if total == 0:
        factors.append("No tasks created yet")
    if overdue:
        pct_overdue = overdue / total if total else 0
        score += 2 if pct_overdue > 0.25 else 1
        factors.append(f"{overdue} overdue task(s)")
    if blocked:
        score += 2 if blocked > 2 else 1
        factors.append(f"{blocked} blocked task(s)")
    if project.due_date and project.status not in ("completed",):
        days_left = (project.due_date - today).days
        remaining = total - done
        if days_left < 0:
            score += 3
            factors.append(f"Project deadline passed {-days_left} day(s) ago")
        elif days_left <= 7 and remaining > 0 and completion_rate < 0.7:
            score += 2
            factors.append(
                f"Deadline in {days_left} day(s) with {remaining} task(s) remaining"
            )
    if total > 0 and completion_rate >= 0.7:
        factors.append(f"Strong completion rate ({round(completion_rate * 100)}%)")

    health = "healthy" if score <= 1 else "at_risk" if score <= 3 else "critical"
    return {
        "health": health,
        "score": min(score * 20, 100),
        "factors": factors,
        "metrics": {
            "total_tasks": total,
            "done_tasks": done,
            "overdue_tasks": overdue,
            "blocked_tasks": blocked,
            "completion_rate": round(completion_rate, 3),
            "due_date": project.due_date.isoformat() if project.due_date else None,
        },
    }


def recompute_health(db: Session, project: Project) -> dict:
    result = compute_health(db, project)
    project.health = result["health"]
    project.health_details = result
    return result


def build_ai_context(db: Session, project: Project) -> dict:
    """Structured project snapshot handed to the AI risk analysis."""
    today = utcnow().date()
    tasks = db.scalars(
        select(Task).where(Task.project_id == project.id, Task.deleted_at.is_(None))
    ).all()
    recent_cutoff = utcnow() - timedelta(days=14)
    return {
        "name": project.name,
        "status": project.status,
        "due_date": project.due_date.isoformat() if project.due_date else None,
        "days_to_deadline": (project.due_date - today).days if project.due_date else None,
        "task_summary": {
            "total": len(tasks),
            "done": sum(1 for t in tasks if t.status == "done"),
            "in_progress": sum(1 for t in tasks if t.status == "in_progress"),
            "todo": sum(1 for t in tasks if t.status == "todo"),
            "overdue": [
                {"title": t.title, "due_date": t.due_date.isoformat(), "priority": t.priority}
                for t in tasks
                if t.due_date and t.due_date < today and t.status != "done"
            ][:15],
            "blocked": [
                {"title": t.title, "reason": t.blocked_reason}
                for t in tasks
                if t.is_blocked and t.status != "done"
            ][:15],
        },
        "recent_activity_count": sum(
            1
            for t in tasks
            if (t.updated_at.replace(tzinfo=None) if t.updated_at.tzinfo else t.updated_at)
            >= recent_cutoff.replace(tzinfo=None)
        ),
        "deterministic_health": project.health_details,
    }
