"""AI Action Center: review and execution of AI proposals.

LLM proposes -> human approves/rejects -> backend re-validates ->
action executes -> everything audited.
"""
import uuid

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.deps import Membership
from app.core.errors import BadRequestError, NotFoundError
from app.db.base import utcnow
from app.models.ai import AIAction, AIActionStatus
from app.schemas.project import TaskCreate
from app.services import audit_service, task_service
from app.services.email_provider import get_email_provider


def get_action(db: Session, membership: Membership, action_id: uuid.UUID) -> AIAction:
    action = db.scalar(
        select(AIAction).where(
            AIAction.id == action_id, AIAction.organization_id == membership.organization_id
        )
    )
    if action is None:
        raise NotFoundError("AI action not found")
    return action


def list_actions(
    db: Session, membership: Membership, *, status: str | None = None, offset: int = 0, limit: int = 20
) -> tuple[list[AIAction], int]:
    query = select(AIAction).where(AIAction.organization_id == membership.organization_id)
    if status:
        query = query.where(AIAction.status == status)
    total = db.scalar(select(func.count()).select_from(query.subquery())) or 0
    actions = list(
        db.scalars(query.order_by(AIAction.created_at.desc()).offset(offset).limit(limit)).all()
    )
    return actions, total


def _execute(db: Session, membership: Membership, action: AIAction) -> dict:
    """Server-side execution of an approved action. Each branch validates
    the payload independently — the model's word is never enough."""
    payload = action.payload or {}
    if action.action_type == "create_task":
        project_id = payload.get("project_id")
        data = TaskCreate(
            title=str(payload.get("title", ""))[:300],
            description=payload.get("description"),
            project_id=uuid.UUID(project_id) if project_id else None,
            priority=payload.get("priority", "medium"),
            due_date=payload.get("due_date") or None,
        )
        task = task_service.create_task(db, membership, data, created_by_ai=True)
        return {"task_id": str(task.id), "title": task.title}
    if action.action_type == "send_email":
        provider = get_email_provider()
        result = provider.send(
            to_label=payload.get("to_label") or payload.get("client_id") or "recipient",
            subject=str(payload.get("subject", ""))[:200],
            body=str(payload.get("body", "")),
        )
        return result
    raise BadRequestError(f"Unknown action type: {action.action_type}")


def review_action(
    db: Session,
    membership: Membership,
    action_id: uuid.UUID,
    *,
    decision: str,
    payload_override: dict | None = None,
) -> AIAction:
    action = get_action(db, membership, action_id)
    if action.status != AIActionStatus.PENDING.value:
        raise BadRequestError(f"Action is already {action.status}")

    action.reviewed_by_id = membership.user.id
    action.reviewed_at = utcnow()

    if decision == "reject":
        action.status = AIActionStatus.REJECTED.value
        audit_service.record(
            db,
            organization_id=membership.organization_id,
            actor_id=membership.user.id,
            actor_label=membership.actor_label,
            action="ai_action.rejected",
            resource_type="ai_action",
            resource_id=action.id,
        )
        return action

    if payload_override:
        # Allow the reviewer to edit safe fields only.
        allowed = {"title", "description", "priority", "due_date", "subject", "body", "project_id"}
        merged = dict(action.payload or {})
        merged.update({k: v for k, v in payload_override.items() if k in allowed})
        action.payload = merged

    action.status = AIActionStatus.APPROVED.value
    audit_service.record(
        db,
        organization_id=membership.organization_id,
        actor_id=membership.user.id,
        actor_label=membership.actor_label,
        action="ai_action.approved",
        resource_type="ai_action",
        resource_id=action.id,
    )
    try:
        result = _execute(db, membership, action)
        action.status = AIActionStatus.EXECUTED.value
        action.executed_at = utcnow()
        action.result = result
        audit_service.record(
            db,
            organization_id=membership.organization_id,
            actor_id=membership.user.id,
            actor_label=membership.actor_label,
            action="ai_action.executed",
            resource_type="ai_action",
            resource_id=action.id,
            meta=result,
        )
    except Exception as exc:
        action.status = AIActionStatus.FAILED.value
        action.result = {"error": str(exc)[:500]}
    return action
