import uuid
from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, Field

from app.schemas.common import ORMModel

ProjectStatusLiteral = Literal["planning", "in_progress", "review", "completed", "on_hold"]
TaskStatusLiteral = Literal["todo", "in_progress", "review", "done"]
Priority = Literal["low", "medium", "high"]


class ProjectCreate(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    description: str | None = Field(default=None, max_length=10000)
    client_id: uuid.UUID | None = None
    status: ProjectStatusLiteral = "planning"
    budget: float | None = Field(default=None, ge=0)
    start_date: date | None = None
    due_date: date | None = None
    member_ids: list[uuid.UUID] = []


class ProjectUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=200)
    description: str | None = None
    client_id: uuid.UUID | None = None
    status: ProjectStatusLiteral | None = None
    budget: float | None = Field(default=None, ge=0)
    start_date: date | None = None
    due_date: date | None = None


class ProjectMemberOut(ORMModel):
    id: uuid.UUID
    user_id: uuid.UUID
    role: str


class ProjectOut(ORMModel):
    id: uuid.UUID
    organization_id: uuid.UUID
    client_id: uuid.UUID | None
    name: str
    description: str | None
    status: str
    budget: float | None
    start_date: date | None
    due_date: date | None
    health: str | None
    health_details: dict
    created_at: datetime
    updated_at: datetime
    members: list[ProjectMemberOut] = []
    task_counts: dict[str, int] | None = None


class TaskCreate(BaseModel):
    title: str = Field(min_length=1, max_length=300)
    description: str | None = Field(default=None, max_length=10000)
    project_id: uuid.UUID | None = None
    status: TaskStatusLiteral = "todo"
    priority: Priority = "medium"
    assignee_id: uuid.UUID | None = None
    due_date: date | None = None


class TaskUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=300)
    description: str | None = None
    project_id: uuid.UUID | None = None
    status: TaskStatusLiteral | None = None
    priority: Priority | None = None
    assignee_id: uuid.UUID | None = None
    due_date: date | None = None
    is_blocked: bool | None = None
    blocked_reason: str | None = None


class TaskOut(ORMModel):
    id: uuid.UUID
    organization_id: uuid.UUID
    project_id: uuid.UUID | None
    title: str
    description: str | None
    status: str
    priority: str
    assignee_id: uuid.UUID | None
    due_date: date | None
    completed_at: datetime | None
    is_blocked: bool
    blocked_reason: str | None
    created_by_ai: bool
    created_at: datetime
    updated_at: datetime


class TaskCommentCreate(BaseModel):
    content: str = Field(min_length=1, max_length=10000)


class TaskCommentOut(ORMModel):
    id: uuid.UUID
    author_id: uuid.UUID | None
    content: str
    created_at: datetime


class ProjectHealthOut(BaseModel):
    health: Literal["healthy", "at_risk", "critical"]
    score: int
    factors: list[str]
    metrics: dict


class ProjectAIAnalysis(BaseModel):
    """Structured output contract for the AI project risk analysis."""

    health: Literal["HEALTHY", "AT_RISK", "CRITICAL"]
    risk_score: int = Field(ge=0, le=100)
    risks: list[str]
    recommendations: list[str]
    priority_actions: list[str]
