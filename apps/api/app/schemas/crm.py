import uuid
from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, EmailStr, Field

from app.schemas.common import ORMModel

Priority = Literal["low", "medium", "high"]
LeadStatusLiteral = Literal["new", "contacted", "qualified", "proposal", "negotiation", "won", "lost"]


class LeadCreate(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    company: str | None = Field(default=None, max_length=200)
    email: EmailStr | None = None
    phone: str | None = Field(default=None, max_length=40)
    source: str | None = Field(default=None, max_length=60)
    budget: float | None = Field(default=None, ge=0)
    company_size: int | None = Field(default=None, ge=1)
    industry: str | None = Field(default=None, max_length=120)
    requirements: str | None = Field(default=None, max_length=10000)
    priority: Priority = "medium"
    urgency: Priority = "medium"
    status: LeadStatusLiteral = "new"
    assigned_to_id: uuid.UUID | None = None
    expected_close_date: date | None = None


class LeadUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=200)
    company: str | None = None
    email: EmailStr | None = None
    phone: str | None = None
    source: str | None = None
    budget: float | None = Field(default=None, ge=0)
    company_size: int | None = Field(default=None, ge=1)
    industry: str | None = None
    requirements: str | None = None
    priority: Priority | None = None
    urgency: Priority | None = None
    status: LeadStatusLiteral | None = None
    assigned_to_id: uuid.UUID | None = None
    expected_close_date: date | None = None


class LeadScoreOut(ORMModel):
    id: uuid.UUID
    probability: float
    score: int
    risk: str
    explanation: dict
    created_at: datetime


class LeadOut(ORMModel):
    id: uuid.UUID
    organization_id: uuid.UUID
    name: str
    company: str | None
    email: str | None
    phone: str | None
    source: str | None
    budget: float | None
    company_size: int | None
    industry: str | None
    requirements: str | None
    priority: str
    urgency: str
    status: str
    assigned_to_id: uuid.UUID | None
    expected_close_date: date | None
    last_activity_at: datetime | None
    created_at: datetime
    updated_at: datetime
    latest_score: LeadScoreOut | None = None


class LeadActivityCreate(BaseModel):
    kind: Literal["note", "call", "email", "meeting"] = "note"
    content: str = Field(min_length=1, max_length=10000)


class LeadActivityOut(ORMModel):
    id: uuid.UUID
    kind: str
    content: str | None
    actor_id: uuid.UUID | None
    meta: dict
    created_at: datetime


class ClientContactIn(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    email: EmailStr | None = None
    phone: str | None = None
    title: str | None = None
    is_primary: bool = False


class ClientCreate(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    company: str | None = None
    email: EmailStr | None = None
    phone: str | None = None
    website: str | None = None
    industry: str | None = None
    address: str | None = None
    contacts: list[ClientContactIn] = []


class ClientUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=200)
    company: str | None = None
    email: EmailStr | None = None
    phone: str | None = None
    website: str | None = None
    industry: str | None = None
    address: str | None = None
    status: Literal["active", "inactive"] | None = None


class ClientContactOut(ORMModel):
    id: uuid.UUID
    name: str
    email: str | None
    phone: str | None
    title: str | None
    is_primary: bool


class ClientOut(ORMModel):
    id: uuid.UUID
    organization_id: uuid.UUID
    name: str
    company: str | None
    email: str | None
    phone: str | None
    website: str | None
    industry: str | None
    address: str | None
    status: str
    created_at: datetime
    contacts: list[ClientContactOut] = []


class ClientHealthOut(BaseModel):
    status: Literal["healthy", "at_risk", "critical"]
    factors: list[str]
    metrics: dict


class ClientNoteCreate(BaseModel):
    content: str = Field(min_length=1, max_length=10000)


class ClientNoteOut(ORMModel):
    id: uuid.UUID
    content: str
    author_id: uuid.UUID | None
    created_at: datetime
