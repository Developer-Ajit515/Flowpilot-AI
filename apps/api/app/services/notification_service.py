"""In-app notifications + realtime fan-out over WebSockets."""
import uuid

from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from app.db.base import utcnow
from app.models.notification import Notification
from app.ws.manager import ws_manager


def notify(
    db: Session,
    *,
    organization_id: uuid.UUID,
    user_id: uuid.UUID,
    kind: str,
    title: str,
    body: str | None = None,
    link: str | None = None,
    meta: dict | None = None,
) -> Notification:
    notification = Notification(
        organization_id=organization_id,
        user_id=user_id,
        kind=kind,
        title=title,
        body=body,
        link=link,
        meta=meta or {},
    )
    db.add(notification)
    db.flush()
    ws_manager.send_to_user_threadsafe(
        str(user_id),
        {
            "type": "notification",
            "data": {
                "id": str(notification.id),
                "kind": kind,
                "title": title,
                "body": body,
                "link": link,
            },
        },
    )
    return notification


def unread_count(db: Session, user_id: uuid.UUID, organization_id: uuid.UUID) -> int:
    return db.scalar(
        select(func.count(Notification.id)).where(
            Notification.user_id == user_id,
            Notification.organization_id == organization_id,
            Notification.read_at.is_(None),
        )
    ) or 0


def mark_read(db: Session, user_id: uuid.UUID, notification_id: uuid.UUID) -> None:
    db.execute(
        update(Notification)
        .where(Notification.id == notification_id, Notification.user_id == user_id)
        .values(read_at=utcnow())
    )


def mark_all_read(db: Session, user_id: uuid.UUID, organization_id: uuid.UUID) -> None:
    db.execute(
        update(Notification)
        .where(
            Notification.user_id == user_id,
            Notification.organization_id == organization_id,
            Notification.read_at.is_(None),
        )
        .values(read_at=utcnow())
    )
