import uuid
from datetime import datetime

from sqlalchemy import Boolean, DateTime, ForeignKey, Index, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, TimestampMixin, UUIDPrimaryKeyMixin
from app.db.types import GUID, JSONType


class AutomationRule(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """A declarative workflow rule: trigger -> conditions -> action.

    Rules are evaluated by the automation engine (periodically or on
    events). Actions that draft content or create work items go through
    the AI Action approval queue rather than executing silently.
    """

    __tablename__ = "automation_rules"

    organization_id: Mapped[uuid.UUID] = mapped_column(
        GUID(), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True
    )
    created_by_id: Mapped[uuid.UUID | None] = mapped_column(
        GUID(), ForeignKey("users.id", ondelete="SET NULL")
    )
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[str | None] = mapped_column(Text)
    is_enabled: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    trigger: Mapped[str] = mapped_column(String(60), nullable=False)  # lead_inactive, invoice_overdue, project_critical
    # e.g. {"days_inactive": 7, "lead_status": "qualified"}
    conditions: Mapped[dict] = mapped_column(JSONType, default=dict, nullable=False)
    action: Mapped[str] = mapped_column(String(60), nullable=False)  # draft_followup_email, draft_payment_reminder, notify_manager
    requires_approval: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    last_run_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class AutomationRun(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "automation_runs"
    __table_args__ = (Index("ix_automation_runs_rule", "rule_id", "created_at"),)

    rule_id: Mapped[uuid.UUID] = mapped_column(
        GUID(), ForeignKey("automation_rules.id", ondelete="CASCADE"), nullable=False
    )
    organization_id: Mapped[uuid.UUID] = mapped_column(
        GUID(), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True
    )
    status: Mapped[str] = mapped_column(String(20), nullable=False)  # matched | no_match | error
    matched_count: Mapped[int] = mapped_column(default=0, nullable=False)
    detail: Mapped[dict] = mapped_column(JSONType, default=dict, nullable=False)
