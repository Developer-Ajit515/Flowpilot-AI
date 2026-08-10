import uuid

from fastapi import APIRouter, Depends, File, Form, Query, UploadFile
from fastapi.responses import Response
from sqlalchemy.orm import Session

from app.api.deps import Membership, get_current_membership, require_permission
from app.core.permissions import Permission
from app.db.session import get_db
from app.schemas.common import MessageResponse, Page
from app.schemas.document import DocumentChunkOut, DocumentOut, DocumentUpdate
from app.services import document_service

router = APIRouter(prefix="/documents", tags=["documents"])


@router.get("", response_model=Page[DocumentOut])
def list_documents(
    search: str | None = None,
    status: str | None = None,
    client_id: uuid.UUID | None = None,
    project_id: uuid.UUID | None = None,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    membership: Membership = Depends(get_current_membership),
    db: Session = Depends(get_db),
):
    documents, total = document_service.list_documents(
        db,
        membership,
        search=search,
        status=status,
        client_id=client_id,
        project_id=project_id,
        offset=(page - 1) * page_size,
        limit=page_size,
    )
    return Page(
        items=[DocumentOut.model_validate(d) for d in documents],
        total=total,
        page=page,
        page_size=page_size,
    )


@router.post("/upload", response_model=DocumentOut, status_code=201)
async def upload_document(
    file: UploadFile = File(...),
    title: str | None = Form(default=None),
    client_id: uuid.UUID | None = Form(default=None),
    project_id: uuid.UUID | None = Form(default=None),
    membership: Membership = Depends(require_permission(Permission.DOCUMENTS_WRITE)),
    db: Session = Depends(get_db),
):
    data = await file.read()
    document = document_service.create_document(
        db,
        membership,
        filename=file.filename or "upload",
        content_type=file.content_type or "application/octet-stream",
        data=data,
        title=title,
        client_id=client_id,
        project_id=project_id,
    )
    # Commit first so the async processing job (separate session) sees the row.
    db.commit()
    document_service.enqueue_processing(document.id)
    db.refresh(document)
    return DocumentOut.model_validate(document)


@router.get("/{document_id}", response_model=DocumentOut)
def get_document(
    document_id: uuid.UUID,
    membership: Membership = Depends(get_current_membership),
    db: Session = Depends(get_db),
):
    return DocumentOut.model_validate(document_service.get_document(db, membership, document_id))


@router.patch("/{document_id}", response_model=DocumentOut)
def update_document(
    document_id: uuid.UUID,
    data: DocumentUpdate,
    membership: Membership = Depends(require_permission(Permission.DOCUMENTS_WRITE)),
    db: Session = Depends(get_db),
):
    return DocumentOut.model_validate(
        document_service.update_document(
            db, membership, document_id, data.model_dump(exclude_unset=True)
        )
    )


@router.delete("/{document_id}", response_model=MessageResponse)
def delete_document(
    document_id: uuid.UUID,
    membership: Membership = Depends(require_permission(Permission.DOCUMENTS_WRITE)),
    db: Session = Depends(get_db),
):
    document_service.delete_document(db, membership, document_id)
    return MessageResponse(message="Document deleted")


@router.get("/{document_id}/download")
def download_document(
    document_id: uuid.UUID,
    membership: Membership = Depends(get_current_membership),
    db: Session = Depends(get_db),
):
    from app.storage.base import get_storage

    document = document_service.get_document(db, membership, document_id)
    data = get_storage().load(document.storage_key)
    return Response(
        content=data,
        media_type=document.content_type,
        headers={"Content-Disposition": f'attachment; filename="{document.filename}"'},
    )


@router.get("/{document_id}/chunks", response_model=list[DocumentChunkOut])
def list_chunks(
    document_id: uuid.UUID,
    membership: Membership = Depends(get_current_membership),
    db: Session = Depends(get_db),
):
    document = document_service.get_document(db, membership, document_id)
    return [DocumentChunkOut.model_validate(c) for c in document.chunks[:100]]
