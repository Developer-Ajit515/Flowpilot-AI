import uuid

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.api.deps import Membership, get_current_membership, require_permission
from app.core.permissions import Permission
from app.db.session import get_db
from app.schemas.common import MessageResponse, Page
from app.schemas.crm import (
    ClientCreate,
    ClientHealthOut,
    ClientNoteCreate,
    ClientNoteOut,
    ClientOut,
    ClientUpdate,
)
from app.services import client_service

router = APIRouter(prefix="/clients", tags=["clients"])


@router.get("", response_model=Page[ClientOut])
def list_clients(
    search: str | None = None,
    status: str | None = None,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    membership: Membership = Depends(get_current_membership),
    db: Session = Depends(get_db),
):
    clients, total = client_service.list_clients(
        db, membership, search=search, status=status, offset=(page - 1) * page_size, limit=page_size
    )
    return Page(
        items=[ClientOut.model_validate(c) for c in clients],
        total=total,
        page=page,
        page_size=page_size,
    )


@router.post("", response_model=ClientOut, status_code=201)
def create_client(
    data: ClientCreate,
    membership: Membership = Depends(require_permission(Permission.CLIENTS_WRITE)),
    db: Session = Depends(get_db),
):
    client = client_service.create_client(db, membership, data)
    db.flush()
    return ClientOut.model_validate(client_service.get_client(db, membership, client.id))


@router.get("/{client_id}", response_model=ClientOut)
def get_client(
    client_id: uuid.UUID,
    membership: Membership = Depends(get_current_membership),
    db: Session = Depends(get_db),
):
    return ClientOut.model_validate(client_service.get_client(db, membership, client_id))


@router.patch("/{client_id}", response_model=ClientOut)
def update_client(
    client_id: uuid.UUID,
    data: ClientUpdate,
    membership: Membership = Depends(require_permission(Permission.CLIENTS_WRITE)),
    db: Session = Depends(get_db),
):
    return ClientOut.model_validate(client_service.update_client(db, membership, client_id, data))


@router.delete("/{client_id}", response_model=MessageResponse)
def archive_client(
    client_id: uuid.UUID,
    membership: Membership = Depends(require_permission(Permission.CLIENTS_WRITE)),
    db: Session = Depends(get_db),
):
    client_service.archive_client(db, membership, client_id)
    return MessageResponse(message="Client archived")


@router.get("/{client_id}/health", response_model=ClientHealthOut)
def get_client_health(
    client_id: uuid.UUID,
    membership: Membership = Depends(get_current_membership),
    db: Session = Depends(get_db),
):
    return ClientHealthOut.model_validate(client_service.client_health(db, membership, client_id))


@router.get("/{client_id}/notes", response_model=list[ClientNoteOut])
def list_notes(
    client_id: uuid.UUID,
    membership: Membership = Depends(require_permission(Permission.CLIENTS_READ)),
    db: Session = Depends(get_db),
):
    client = client_service.get_client(db, membership, client_id)
    return [ClientNoteOut.model_validate(n) for n in client.notes[:100]]


@router.post("/{client_id}/notes", response_model=ClientNoteOut, status_code=201)
def add_note(
    client_id: uuid.UUID,
    data: ClientNoteCreate,
    membership: Membership = Depends(require_permission(Permission.CLIENTS_WRITE)),
    db: Session = Depends(get_db),
):
    return ClientNoteOut.model_validate(client_service.add_note(db, membership, client_id, data))
