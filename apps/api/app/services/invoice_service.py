"""Invoices, line items, payments, and overdue detection."""
import uuid
from datetime import timezone
from decimal import Decimal

from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from app.api.deps import Membership
from app.core.errors import NotFoundError
from app.core.permissions import Role
from app.db.base import utcnow
from app.models.invoice import Invoice, InvoiceItem, Payment
from app.schemas.invoice import InvoiceCreate, InvoiceUpdate, PaymentIn
from app.services import audit_service


def _base_query(organization_id: uuid.UUID):
    return (
        select(Invoice)
        .where(Invoice.organization_id == organization_id, Invoice.deleted_at.is_(None))
        .options(selectinload(Invoice.items), selectinload(Invoice.payments))
    )


def get_invoice(db: Session, membership: Membership, invoice_id: uuid.UUID) -> Invoice:
    query = _base_query(membership.organization_id).where(Invoice.id == invoice_id)
    if membership.role == Role.CLIENT:
        query = query.where(Invoice.client_id == membership.client_id)
    invoice = db.scalar(query)
    if invoice is None:
        raise NotFoundError("Invoice not found")
    return invoice


def list_invoices(
    db: Session,
    membership: Membership,
    *,
    status: str | None = None,
    client_id: uuid.UUID | None = None,
    only_overdue: bool = False,
    offset: int = 0,
    limit: int = 20,
) -> tuple[list[Invoice], int]:
    query = _base_query(membership.organization_id)
    if membership.role == Role.CLIENT:
        query = query.where(Invoice.client_id == membership.client_id)
    if status:
        query = query.where(Invoice.status == status)
    if client_id:
        query = query.where(Invoice.client_id == client_id)
    if only_overdue:
        query = query.where(
            Invoice.status.in_(["sent", "overdue"]), Invoice.due_date < utcnow().date()
        )
    total = db.scalar(select(func.count()).select_from(query.subquery())) or 0
    invoices = list(
        db.scalars(query.order_by(Invoice.created_at.desc()).offset(offset).limit(limit)).all()
    )
    return invoices, total


def _next_number(db: Session, organization_id: uuid.UUID) -> str:
    count = db.scalar(
        select(func.count(Invoice.id)).where(Invoice.organization_id == organization_id)
    ) or 0
    return f"INV-{count + 1:04d}"


def _apply_items(db: Session, invoice: Invoice, items: list) -> None:
    for existing in list(invoice.items):
        db.delete(existing)
    subtotal = Decimal("0")
    for position, item in enumerate(items):
        amount = Decimal(str(item.quantity)) * Decimal(str(item.unit_price))
        subtotal += amount
        db.add(
            InvoiceItem(
                invoice_id=invoice.id,
                position=position,
                description=item.description,
                quantity=item.quantity,
                unit_price=item.unit_price,
                amount=amount,
            )
        )
    invoice.subtotal = subtotal
    invoice.total = subtotal * (Decimal("1") + Decimal(str(invoice.tax_rate)) / Decimal("100"))


def create_invoice(db: Session, membership: Membership, data: InvoiceCreate) -> Invoice:
    invoice = Invoice(
        organization_id=membership.organization_id,
        client_id=data.client_id,
        project_id=data.project_id,
        number=data.number or _next_number(db, membership.organization_id),
        currency=data.currency.upper(),
        issue_date=data.issue_date,
        due_date=data.due_date,
        tax_rate=data.tax_rate,
        notes=data.notes,
    )
    db.add(invoice)
    db.flush()
    _apply_items(db, invoice, data.items)
    audit_service.record(
        db,
        organization_id=membership.organization_id,
        actor_id=membership.user.id,
        actor_label=membership.actor_label,
        action="invoice.created",
        resource_type="invoice",
        resource_id=invoice.id,
        meta={"number": invoice.number, "total": float(invoice.total)},
    )
    return invoice


def update_invoice(db: Session, membership: Membership, invoice_id: uuid.UUID, data: InvoiceUpdate) -> Invoice:
    invoice = get_invoice(db, membership, invoice_id)
    changes = data.model_dump(exclude_unset=True)
    items = changes.pop("items", None)
    for field, value in changes.items():
        setattr(invoice, field, value)
    if items is not None:
        _apply_items(db, invoice, data.items or [])
    elif "tax_rate" in changes:
        invoice.total = Decimal(str(invoice.subtotal)) * (
            Decimal("1") + Decimal(str(invoice.tax_rate)) / Decimal("100")
        )
    audit_service.record(
        db,
        organization_id=membership.organization_id,
        actor_id=membership.user.id,
        actor_label=membership.actor_label,
        action="invoice.updated",
        resource_type="invoice",
        resource_id=invoice.id,
        meta={"fields": sorted(changes.keys())},
    )
    return invoice


def record_payment(db: Session, membership: Membership, invoice_id: uuid.UUID, data: PaymentIn) -> Invoice:
    invoice = get_invoice(db, membership, invoice_id)
    paid_at = data.paid_at or utcnow()
    if paid_at.tzinfo is None:
        paid_at = paid_at.replace(tzinfo=timezone.utc)
    db.add(
        Payment(
            invoice_id=invoice.id,
            organization_id=membership.organization_id,
            amount=data.amount,
            method=data.method,
            reference=data.reference,
            paid_at=paid_at,
        )
    )
    invoice.amount_paid = Decimal(str(invoice.amount_paid)) + Decimal(str(data.amount))
    if Decimal(str(invoice.amount_paid)) >= Decimal(str(invoice.total)):
        invoice.status = "paid"
        invoice.paid_at = paid_at
    audit_service.record(
        db,
        organization_id=membership.organization_id,
        actor_id=membership.user.id,
        actor_label=membership.actor_label,
        action="invoice.payment_recorded",
        resource_type="invoice",
        resource_id=invoice.id,
        meta={"amount": data.amount},
    )
    return invoice


def mark_overdue_invoices(db: Session, organization_id: uuid.UUID | None = None) -> int:
    """Flip past-due 'sent' invoices to 'overdue'. Run by the scheduler."""
    query = select(Invoice).where(
        Invoice.status == "sent",
        Invoice.due_date < utcnow().date(),
        Invoice.deleted_at.is_(None),
    )
    if organization_id is not None:
        query = query.where(Invoice.organization_id == organization_id)
    invoices = db.scalars(query).all()
    for invoice in invoices:
        invoice.status = "overdue"
    return len(invoices)
