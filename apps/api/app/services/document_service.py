"""Document upload + async processing pipeline.

Upload -> validation -> stored via FileStorage -> background job:
text extraction (PDF/DOCX/TXT/CSV) -> cleaning -> chunking ->
embedding generation -> chunks + vectors stored -> status 'ready'.
"""
from __future__ import annotations

import re
import time
import uuid
from io import BytesIO

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.deps import Membership
from app.ai.embeddings import get_embedder
from app.ai.usage import record_usage
from app.core.config import get_settings
from app.core.errors import BadRequestError, NotFoundError
from app.core.permissions import Role
from app.db.base import utcnow
from app.models.document import Document, DocumentChunk, DocumentStatus
from app.services import audit_service
from app.storage.base import get_storage
from app.workers.queue import enqueue

ALLOWED_TYPES = {
    "application/pdf": ".pdf",
    "application/vnd.openxmlformats-officedocument.wordprocessingml.document": ".docx",
    "text/plain": ".txt",
    "text/csv": ".csv",
    "application/csv": ".csv",
}
ALLOWED_EXTENSIONS = {".pdf", ".docx", ".txt", ".csv"}

CHUNK_SIZE_CHARS = 1800
CHUNK_OVERLAP_CHARS = 250


def _validate_upload(filename: str, content_type: str, size: int) -> str:
    settings = get_settings()
    if size == 0:
        raise BadRequestError("Uploaded file is empty")
    if size > settings.max_upload_bytes:
        raise BadRequestError(
            f"File exceeds the maximum size of {settings.max_upload_bytes // (1024 * 1024)} MB"
        )
    ext = ("." + filename.rsplit(".", 1)[-1].lower()) if "." in filename else ""
    if ext not in ALLOWED_EXTENSIONS:
        raise BadRequestError("Only PDF, DOCX, TXT and CSV files are supported")
    if content_type not in ALLOWED_TYPES and not content_type.startswith("text/"):
        raise BadRequestError(f"Unsupported content type: {content_type}")
    return ext


def create_document(
    db: Session,
    membership: Membership,
    *,
    filename: str,
    content_type: str,
    data: bytes,
    title: str | None = None,
    client_id: uuid.UUID | None = None,
    project_id: uuid.UUID | None = None,
) -> Document:
    ext = _validate_upload(filename, content_type, len(data))
    storage_key = f"{membership.organization_id}/{uuid.uuid4().hex}{ext}"
    get_storage().save(storage_key, data, content_type)

    document = Document(
        organization_id=membership.organization_id,
        client_id=client_id,
        project_id=project_id,
        uploaded_by_id=membership.user.id,
        title=(title or filename)[:300],
        filename=filename[:300],
        content_type=content_type[:120],
        size_bytes=len(data),
        storage_key=storage_key,
        status=DocumentStatus.UPLOADED.value,
    )
    db.add(document)
    db.flush()
    audit_service.record(
        db,
        organization_id=membership.organization_id,
        actor_id=membership.user.id,
        actor_label=membership.actor_label,
        action="document.uploaded",
        resource_type="document",
        resource_id=document.id,
        meta={"filename": filename, "size": len(data)},
    )
    # NOTE: the caller commits the transaction and then calls
    # enqueue_processing() — the worker opens its own session and must be
    # able to see the committed row.
    return document


def enqueue_processing(document_id: uuid.UUID) -> None:
    enqueue("app.workers.tasks.process_document", str(document_id))


def _base_query(membership: Membership):
    query = select(Document).where(
        Document.organization_id == membership.organization_id, Document.deleted_at.is_(None)
    )
    if membership.role == Role.CLIENT:
        query = query.where(
            Document.client_id == membership.client_id, Document.is_client_visible.is_(True)
        )
    return query


def get_document(db: Session, membership: Membership, document_id: uuid.UUID) -> Document:
    document = db.scalar(_base_query(membership).where(Document.id == document_id))
    if document is None:
        raise NotFoundError("Document not found")
    return document


def list_documents(
    db: Session,
    membership: Membership,
    *,
    search: str | None = None,
    status: str | None = None,
    client_id: uuid.UUID | None = None,
    project_id: uuid.UUID | None = None,
    offset: int = 0,
    limit: int = 20,
) -> tuple[list[Document], int]:
    query = _base_query(membership)
    if search:
        query = query.where(Document.title.ilike(f"%{search.strip()}%"))
    if status:
        query = query.where(Document.status == status)
    if client_id:
        query = query.where(Document.client_id == client_id)
    if project_id:
        query = query.where(Document.project_id == project_id)
    total = db.scalar(select(func.count()).select_from(query.subquery())) or 0
    documents = list(
        db.scalars(query.order_by(Document.created_at.desc()).offset(offset).limit(limit)).all()
    )
    return documents, total


def update_document(db: Session, membership: Membership, document_id: uuid.UUID, changes: dict) -> Document:
    document = get_document(db, membership, document_id)
    for field, value in changes.items():
        setattr(document, field, value)
    return document


def delete_document(db: Session, membership: Membership, document_id: uuid.UUID) -> None:
    document = get_document(db, membership, document_id)
    document.deleted_at = utcnow()
    audit_service.record(
        db,
        organization_id=membership.organization_id,
        actor_id=membership.user.id,
        actor_label=membership.actor_label,
        action="document.deleted",
        resource_type="document",
        resource_id=document.id,
    )


# ------------------------------------------------------------------ pipeline
def extract_text(data: bytes, content_type: str, filename: str) -> str:
    ext = ("." + filename.rsplit(".", 1)[-1].lower()) if "." in filename else ""
    if ext == ".pdf" or content_type == "application/pdf":
        from pypdf import PdfReader

        reader = PdfReader(BytesIO(data))
        return "\n\n".join(page.extract_text() or "" for page in reader.pages)
    if ext == ".docx":
        from docx import Document as DocxDocument

        docx = DocxDocument(BytesIO(data))
        parts = [p.text for p in docx.paragraphs]
        for table in docx.tables:
            for row in table.rows:
                parts.append(" | ".join(cell.text for cell in row.cells))
        return "\n".join(parts)
    # txt / csv
    return data.decode("utf-8", errors="replace")


def clean_text(text: str) -> str:
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def chunk_text(text: str, *, size: int = CHUNK_SIZE_CHARS, overlap: int = CHUNK_OVERLAP_CHARS) -> list[str]:
    """Paragraph-aware sliding window chunking."""
    if not text:
        return []
    paragraphs = [p.strip() for p in text.split("\n\n") if p.strip()]
    chunks: list[str] = []
    current = ""
    for paragraph in paragraphs:
        candidate = f"{current}\n\n{paragraph}".strip() if current else paragraph
        if len(candidate) <= size:
            current = candidate
            continue
        if current:
            chunks.append(current)
            current = current[-overlap:] + "\n\n" + paragraph if overlap else paragraph
        # Hard-split paragraphs longer than the window.
        while len(current) > size:
            chunks.append(current[:size])
            current = current[size - overlap :]
    if current.strip():
        chunks.append(current.strip())
    return chunks


def process_document_pipeline(db: Session, document_id: uuid.UUID) -> None:
    """Runs inside a worker; sets status ready/failed."""
    document = db.get(Document, document_id)
    if document is None:
        return
    document.status = DocumentStatus.PROCESSING.value
    db.flush()
    try:
        data = get_storage().load(document.storage_key)
        text = clean_text(extract_text(data, document.content_type, document.filename))
        if not text:
            raise ValueError("No text could be extracted from this file")
        chunks = chunk_text(text)

        embedder = get_embedder()
        started = time.perf_counter()
        total_tokens = 0
        # Embed in batches to bound request sizes.
        vectors: list[list[float]] = []
        for i in range(0, len(chunks), 32):
            batch_vectors, tokens = embedder.embed(chunks[i : i + 32])
            vectors.extend(batch_vectors)
            total_tokens += tokens
        record_usage(
            db,
            organization_id=document.organization_id,
            user_id=document.uploaded_by_id,
            feature="embedding",
            model=embedder.model_name,
            input_tokens=total_tokens,
            output_tokens=0,
            latency_ms=int((time.perf_counter() - started) * 1000),
            is_embedding=True,
        )

        # Replace any previous chunks (idempotent reprocessing).
        for old in db.scalars(
            select(DocumentChunk).where(DocumentChunk.document_id == document.id)
        ).all():
            db.delete(old)
        db.flush()
        for index, (content, vector) in enumerate(zip(chunks, vectors)):
            db.add(
                DocumentChunk(
                    document_id=document.id,
                    organization_id=document.organization_id,
                    chunk_index=index,
                    content=content,
                    token_estimate=len(content) // 4,
                    embedding=vector,
                )
            )
        document.chunk_count = len(chunks)
        document.status = DocumentStatus.READY.value
        document.processed_at = utcnow()
        document.error = None
    except Exception as exc:
        document.status = DocumentStatus.FAILED.value
        document.error = str(exc)[:1000]
        raise
    finally:
        db.flush()
