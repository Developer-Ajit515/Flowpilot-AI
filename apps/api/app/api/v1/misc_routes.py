"""Analytics, notifications, audit, search, automation, org, ml, ws routers."""
import uuid

from fastapi import APIRouter, Depends, Query, WebSocket, WebSocketDisconnect
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.deps import Membership, get_current_membership, require_permission
from app.core.permissions import Permission
from app.db.session import get_db, get_session_factory
from app.models.audit import AuditLog
from app.models.automation import AutomationRule, AutomationRun
from app.models.notification import Notification
from app.schemas.common import MessageResponse, Page
from app.schemas.misc import (
    AuditLogOut,
    AutomationRuleCreate,
    AutomationRuleOut,
    AutomationRuleUpdate,
    AutomationRunOut,
    MemberInvite,
    MemberOut,
    MemberRoleUpdate,
    NotificationOut,
    SearchResult,
)
from app.services import (
    analytics_service,
    automation_service,
    notification_service,
    org_service,
    search_service,
)

analytics_router = APIRouter(prefix="/analytics", tags=["analytics"])
notifications_router = APIRouter(prefix="/notifications", tags=["notifications"])
audit_router = APIRouter(prefix="/audit-logs", tags=["audit"])
search_router = APIRouter(prefix="/search", tags=["search"])
automation_router = APIRouter(prefix="/automation", tags=["automation"])
org_router = APIRouter(prefix="/organization", tags=["organization"])
ml_router = APIRouter(prefix="/ml", tags=["ml"])
ws_router = APIRouter()


# ------------------------------------------------------------------ analytics
@analytics_router.get("/dashboard")
def dashboard(
    membership: Membership = Depends(get_current_membership),
    db: Session = Depends(get_db),
):
    return analytics_service.dashboard_metrics(db, membership.organization_id)


@analytics_router.get("")
def full_analytics(
    membership: Membership = Depends(require_permission(Permission.ANALYTICS_VIEW)),
    db: Session = Depends(get_db),
):
    return analytics_service.full_analytics(db, membership.organization_id)


# -------------------------------------------------------------- notifications
@notifications_router.get("", response_model=Page[NotificationOut])
def list_notifications(
    unread_only: bool = False,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    membership: Membership = Depends(get_current_membership),
    db: Session = Depends(get_db),
):
    query = select(Notification).where(
        Notification.user_id == membership.user.id,
        Notification.organization_id == membership.organization_id,
    )
    if unread_only:
        query = query.where(Notification.read_at.is_(None))
    total = db.scalar(select(func.count()).select_from(query.subquery())) or 0
    notifications = db.scalars(
        query.order_by(Notification.created_at.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()
    return Page(
        items=[NotificationOut.model_validate(n) for n in notifications],
        total=total,
        page=page,
        page_size=page_size,
    )


@notifications_router.get("/unread-count")
def unread_count(
    membership: Membership = Depends(get_current_membership), db: Session = Depends(get_db)
):
    return {
        "count": notification_service.unread_count(
            db, membership.user.id, membership.organization_id
        )
    }


@notifications_router.post("/{notification_id}/read", response_model=MessageResponse)
def mark_read(
    notification_id: uuid.UUID,
    membership: Membership = Depends(get_current_membership),
    db: Session = Depends(get_db),
):
    notification_service.mark_read(db, membership.user.id, notification_id)
    return MessageResponse(message="Marked as read")


@notifications_router.post("/read-all", response_model=MessageResponse)
def mark_all_read(
    membership: Membership = Depends(get_current_membership), db: Session = Depends(get_db)
):
    notification_service.mark_all_read(db, membership.user.id, membership.organization_id)
    return MessageResponse(message="All notifications marked as read")


# --------------------------------------------------------------------- audit
@audit_router.get("", response_model=Page[AuditLogOut])
def list_audit_logs(
    action: str | None = None,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=50, ge=1, le=200),
    membership: Membership = Depends(require_permission(Permission.AUDIT_VIEW)),
    db: Session = Depends(get_db),
):
    query = select(AuditLog).where(AuditLog.organization_id == membership.organization_id)
    if action:
        query = query.where(AuditLog.action.ilike(f"{action}%"))
    total = db.scalar(select(func.count()).select_from(query.subquery())) or 0
    logs = db.scalars(
        query.order_by(AuditLog.created_at.desc()).offset((page - 1) * page_size).limit(page_size)
    ).all()
    return Page(
        items=[AuditLogOut.model_validate(l) for l in logs],
        total=total,
        page=page,
        page_size=page_size,
    )


# -------------------------------------------------------------------- search
@search_router.get("", response_model=list[SearchResult])
def global_search(
    q: str = Query(min_length=2, max_length=200),
    membership: Membership = Depends(get_current_membership),
    db: Session = Depends(get_db),
):
    return [SearchResult(**r) for r in search_service.global_search(db, membership, q)]


# ---------------------------------------------------------------- automation
@automation_router.get("/rules", response_model=list[AutomationRuleOut])
def list_rules(
    membership: Membership = Depends(require_permission(Permission.AUTOMATION_MANAGE)),
    db: Session = Depends(get_db),
):
    rules = db.scalars(
        select(AutomationRule)
        .where(AutomationRule.organization_id == membership.organization_id)
        .order_by(AutomationRule.created_at.desc())
    ).all()
    return [AutomationRuleOut.model_validate(r) for r in rules]


@automation_router.post("/rules", response_model=AutomationRuleOut, status_code=201)
def create_rule(
    data: AutomationRuleCreate,
    membership: Membership = Depends(require_permission(Permission.AUTOMATION_MANAGE)),
    db: Session = Depends(get_db),
):
    rule = AutomationRule(
        organization_id=membership.organization_id,
        created_by_id=membership.user.id,
        **data.model_dump(),
    )
    db.add(rule)
    db.flush()
    return AutomationRuleOut.model_validate(rule)


@automation_router.patch("/rules/{rule_id}", response_model=AutomationRuleOut)
def update_rule(
    rule_id: uuid.UUID,
    data: AutomationRuleUpdate,
    membership: Membership = Depends(require_permission(Permission.AUTOMATION_MANAGE)),
    db: Session = Depends(get_db),
):
    from app.core.errors import NotFoundError

    rule = db.scalar(
        select(AutomationRule).where(
            AutomationRule.id == rule_id,
            AutomationRule.organization_id == membership.organization_id,
        )
    )
    if rule is None:
        raise NotFoundError("Automation rule not found")
    for field, value in data.model_dump(exclude_unset=True).items():
        setattr(rule, field, value)
    return AutomationRuleOut.model_validate(rule)


@automation_router.post("/rules/{rule_id}/run", response_model=AutomationRunOut)
def run_rule_now(
    rule_id: uuid.UUID,
    membership: Membership = Depends(require_permission(Permission.AUTOMATION_MANAGE)),
    db: Session = Depends(get_db),
):
    from app.core.errors import NotFoundError

    rule = db.scalar(
        select(AutomationRule).where(
            AutomationRule.id == rule_id,
            AutomationRule.organization_id == membership.organization_id,
        )
    )
    if rule is None:
        raise NotFoundError("Automation rule not found")
    run = automation_service.run_rule(db, rule)
    return AutomationRunOut.model_validate(run)


@automation_router.get("/runs", response_model=list[AutomationRunOut])
def list_runs(
    membership: Membership = Depends(require_permission(Permission.AUTOMATION_MANAGE)),
    db: Session = Depends(get_db),
):
    runs = db.scalars(
        select(AutomationRun)
        .where(AutomationRun.organization_id == membership.organization_id)
        .order_by(AutomationRun.created_at.desc())
        .limit(50)
    ).all()
    return [AutomationRunOut.model_validate(r) for r in runs]


# --------------------------------------------------------------- organization
@org_router.get("/members", response_model=list[MemberOut])
def list_members(
    membership: Membership = Depends(get_current_membership), db: Session = Depends(get_db)
):
    return [MemberOut(**m) for m in org_service.list_members(db, membership)]


@org_router.post("/members", response_model=MemberOut, status_code=201)
def invite_member(
    data: MemberInvite,
    membership: Membership = Depends(require_permission(Permission.MEMBERS_MANAGE)),
    db: Session = Depends(get_db),
):
    return MemberOut(**org_service.invite_member(db, membership, data))


@org_router.patch("/members/{member_id}/role", response_model=MessageResponse)
def change_role(
    member_id: uuid.UUID,
    data: MemberRoleUpdate,
    membership: Membership = Depends(require_permission(Permission.MEMBERS_MANAGE)),
    db: Session = Depends(get_db),
):
    org_service.change_role(db, membership, member_id, data.role)
    return MessageResponse(message="Role updated")


@org_router.delete("/members/{member_id}", response_model=MessageResponse)
def remove_member(
    member_id: uuid.UUID,
    membership: Membership = Depends(require_permission(Permission.MEMBERS_MANAGE)),
    db: Session = Depends(get_db),
):
    org_service.remove_member(db, membership, member_id)
    return MessageResponse(message="Member removed")


# ------------------------------------------------------------------------ ml
@ml_router.post("/lead-scoring/train")
def train_lead_model(
    membership: Membership = Depends(require_permission(Permission.ORG_MANAGE)),
    db: Session = Depends(get_db),
):
    from app.ml.train import train_lead_scoring_model

    version = train_lead_scoring_model(db, organization_id=membership.organization_id)
    return {
        "version": version.version,
        "algorithm": version.algorithm,
        "training_rows": version.training_rows,
        "metrics": version.metrics,
    }


@ml_router.get("/lead-scoring/model")
def active_lead_model(
    membership: Membership = Depends(get_current_membership),
    db: Session = Depends(get_db),
):
    from app.ml.predict import get_active_model_version

    version = get_active_model_version(db, membership.organization_id)
    if version is None:
        return {"active": False}
    return {
        "active": True,
        "scope": "organization" if version.organization_id else "global",
        "version": version.version,
        "algorithm": version.algorithm,
        "trained_at": version.trained_at,
        "training_rows": version.training_rows,
        "feature_names": version.feature_names,
        "metrics": version.metrics,
    }


# ------------------------------------------------------------------ websocket
@ws_router.websocket("/ws")
async def websocket_endpoint(websocket: WebSocket, token: str = Query(...)):
    """Realtime channel. Authenticated via ?token=<access_token>."""
    from app.core.errors import UnauthorizedError
    from app.core.security import decode_access_token
    from app.ws.manager import ws_manager

    try:
        payload = decode_access_token(token)
    except UnauthorizedError:
        await websocket.close(code=4401)
        return
    user_id = payload["sub"]

    session = get_session_factory()()
    try:
        from app.models.user import User

        user = session.get(User, uuid.UUID(user_id))
        if user is None or not user.is_active:
            await websocket.close(code=4401)
            return
    finally:
        session.close()

    await ws_manager.connect(user_id, websocket)
    try:
        while True:
            # Client messages are ping/pong only; server pushes events.
            await websocket.receive_text()
            await websocket.send_json({"type": "pong"})
    except WebSocketDisconnect:
        ws_manager.disconnect(user_id, websocket)
