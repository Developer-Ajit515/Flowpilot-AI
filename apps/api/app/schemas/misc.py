import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

from app.schemas.common import ORMModel


class NotificationOut(ORMModel):
    id: uuid.UUID
    kind: str
    title: str
    body: str | None
    link: str | None
    read_at: datetime | None
    created_at: datetime


class AuditLogOut(ORMModel):
    id: uuid.UUID
    actor_id: uuid.UUID | None
    actor_label: str | None
    action: str
    resource_type: str | None
    resource_id: str | None
    meta: dict
    created_at: datetime


class AutomationRuleCreate(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    description: str | None = None
    trigger: Literal["lead_inactive", "invoice_overdue", "project_critical"]
    conditions: dict = {}
    action: Literal["draft_followup_email", "draft_payment_reminder", "notify_manager"]
    requires_approval: bool = True
    is_enabled: bool = True


class AutomationRuleUpdate(BaseModel):
    name: str | None = None
    description: str | None = None
    conditions: dict | None = None
    requires_approval: bool | None = None
    is_enabled: bool | None = None


class AutomationRuleOut(ORMModel):
    id: uuid.UUID
    name: str
    description: str | None
    is_enabled: bool
    trigger: str
    conditions: dict
    action: str
    requires_approval: bool
    last_run_at: datetime | None
    created_at: datetime


class AutomationRunOut(ORMModel):
    id: uuid.UUID
    rule_id: uuid.UUID
    status: str
    matched_count: int
    detail: dict
    created_at: datetime


class SearchResult(BaseModel):
    type: Literal["lead", "client", "project", "task", "document", "invoice"]
    id: uuid.UUID
    title: str
    subtitle: str | None = None
    url: str


class MemberInvite(BaseModel):
    email: str
    full_name: str = Field(min_length=1, max_length=200)
    role: Literal["admin", "manager", "employee", "client"]
    # Required when role == client
    client_id: uuid.UUID | None = None
    # Dev/demo convenience: initial password (a production deployment
    # would send an invite email instead; see docs/architecture.md).
    password: str = Field(min_length=8, max_length=128)


class MemberRoleUpdate(BaseModel):
    role: Literal["admin", "manager", "employee", "client"]


class MemberOut(BaseModel):
    id: uuid.UUID
    user_id: uuid.UUID
    email: str
    full_name: str
    role: str
    title: str | None = None
    client_id: uuid.UUID | None = None
