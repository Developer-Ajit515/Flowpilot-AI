import uuid

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.api.deps import Membership, get_current_membership, require_permission
from app.core.permissions import Permission
from app.db.session import get_db
from app.schemas.common import Page
from app.schemas.invoice import InvoiceCreate, InvoiceOut, InvoiceUpdate, PaymentIn
from app.services import invoice_service

router = APIRouter(prefix="/invoices", tags=["invoices"])


@router.get("", response_model=Page[InvoiceOut])
def list_invoices(
    status: str | None = None,
    client_id: uuid.UUID | None = None,
    only_overdue: bool = False,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    membership: Membership = Depends(get_current_membership),
    db: Session = Depends(get_db),
):
    invoices, total = invoice_service.list_invoices(
        db,
        membership,
        status=status,
        client_id=client_id,
        only_overdue=only_overdue,
        offset=(page - 1) * page_size,
        limit=page_size,
    )
    return Page(
        items=[InvoiceOut.model_validate(i) for i in invoices],
        total=total,
        page=page,
        page_size=page_size,
    )


@router.post("", response_model=InvoiceOut, status_code=201)
def create_invoice(
    data: InvoiceCreate,
    membership: Membership = Depends(require_permission(Permission.INVOICES_WRITE)),
    db: Session = Depends(get_db),
):
    invoice = invoice_service.create_invoice(db, membership, data)
    db.flush()
    return InvoiceOut.model_validate(invoice_service.get_invoice(db, membership, invoice.id))


@router.get("/{invoice_id}", response_model=InvoiceOut)
def get_invoice(
    invoice_id: uuid.UUID,
    membership: Membership = Depends(get_current_membership),
    db: Session = Depends(get_db),
):
    return InvoiceOut.model_validate(invoice_service.get_invoice(db, membership, invoice_id))


@router.patch("/{invoice_id}", response_model=InvoiceOut)
def update_invoice(
    invoice_id: uuid.UUID,
    data: InvoiceUpdate,
    membership: Membership = Depends(require_permission(Permission.INVOICES_WRITE)),
    db: Session = Depends(get_db),
):
    invoice = invoice_service.update_invoice(db, membership, invoice_id, data)
    db.flush()
    return InvoiceOut.model_validate(invoice_service.get_invoice(db, membership, invoice.id))


@router.post("/{invoice_id}/payments", response_model=InvoiceOut, status_code=201)
def record_payment(
    invoice_id: uuid.UUID,
    data: PaymentIn,
    membership: Membership = Depends(require_permission(Permission.INVOICES_WRITE)),
    db: Session = Depends(get_db),
):
    invoice = invoice_service.record_payment(db, membership, invoice_id, data)
    db.flush()
    return InvoiceOut.model_validate(invoice_service.get_invoice(db, membership, invoice.id))
