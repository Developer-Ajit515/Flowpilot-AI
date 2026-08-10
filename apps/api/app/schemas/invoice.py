import uuid
from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, Field

from app.schemas.common import ORMModel

InvoiceStatusLiteral = Literal["draft", "sent", "paid", "overdue", "cancelled"]


class InvoiceItemIn(BaseModel):
    description: str = Field(min_length=1, max_length=500)
    quantity: float = Field(default=1, gt=0)
    unit_price: float = Field(default=0, ge=0)


class InvoiceCreate(BaseModel):
    client_id: uuid.UUID | None = None
    project_id: uuid.UUID | None = None
    number: str | None = Field(default=None, max_length=30, description="Auto-generated when omitted")
    currency: str = Field(default="USD", min_length=3, max_length=3)
    issue_date: date | None = None
    due_date: date | None = None
    tax_rate: float = Field(default=0, ge=0, le=100)
    notes: str | None = Field(default=None, max_length=5000)
    items: list[InvoiceItemIn] = Field(min_length=1)


class InvoiceUpdate(BaseModel):
    client_id: uuid.UUID | None = None
    project_id: uuid.UUID | None = None
    status: InvoiceStatusLiteral | None = None
    issue_date: date | None = None
    due_date: date | None = None
    tax_rate: float | None = Field(default=None, ge=0, le=100)
    notes: str | None = None
    items: list[InvoiceItemIn] | None = None


class InvoiceItemOut(ORMModel):
    id: uuid.UUID
    position: int
    description: str
    quantity: float
    unit_price: float
    amount: float


class PaymentIn(BaseModel):
    amount: float = Field(gt=0)
    method: str | None = None
    reference: str | None = None
    paid_at: datetime | None = None


class PaymentOut(ORMModel):
    id: uuid.UUID
    amount: float
    method: str | None
    reference: str | None
    paid_at: datetime


class InvoiceOut(ORMModel):
    id: uuid.UUID
    organization_id: uuid.UUID
    client_id: uuid.UUID | None
    project_id: uuid.UUID | None
    number: str
    status: str
    currency: str
    issue_date: date | None
    due_date: date | None
    paid_at: datetime | None
    notes: str | None
    subtotal: float
    tax_rate: float
    total: float
    amount_paid: float
    created_at: datetime
    items: list[InvoiceItemOut] = []
    payments: list[PaymentOut] = []
