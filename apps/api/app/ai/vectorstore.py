"""Vector similarity search over document chunks.

- PgVectorStore: cosine distance via pgvector (`<=>`), index-accelerated.
- PythonVectorStore: exact cosine similarity computed in numpy. Used on
  SQLite (tests/dev). Fine for small corpora, not for production scale.

Both are strictly organization-scoped: the org id is a mandatory filter,
so RAG can never retrieve another tenant's chunks.
"""
from __future__ import annotations

import uuid
from dataclasses import dataclass

import numpy as np
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.document import Document, DocumentChunk


@dataclass
class RetrievedChunk:
    chunk_id: uuid.UUID
    document_id: uuid.UUID
    document_title: str
    chunk_index: int
    content: str
    similarity: float


def _chunk_filters(
    org_id: uuid.UUID, document_id: uuid.UUID | None, client_id: uuid.UUID | None
):
    filters = [
        DocumentChunk.organization_id == org_id,
        Document.deleted_at.is_(None),
        Document.status == "ready",
        DocumentChunk.embedding.isnot(None),
    ]
    if document_id is not None:
        filters.append(DocumentChunk.document_id == document_id)
    if client_id is not None:
        filters.append(Document.client_id == client_id)
    return filters


def search_chunks(
    db: Session,
    *,
    organization_id: uuid.UUID,
    query_vector: list[float],
    top_k: int = 6,
    document_id: uuid.UUID | None = None,
    client_id: uuid.UUID | None = None,
) -> list[RetrievedChunk]:
    if db.bind.dialect.name == "postgresql":
        return _search_pgvector(
            db,
            organization_id=organization_id,
            query_vector=query_vector,
            top_k=top_k,
            document_id=document_id,
            client_id=client_id,
        )
    return _search_python(
        db,
        organization_id=organization_id,
        query_vector=query_vector,
        top_k=top_k,
        document_id=document_id,
        client_id=client_id,
    )


def _search_pgvector(db, *, organization_id, query_vector, top_k, document_id, client_id):
    distance = DocumentChunk.embedding.cosine_distance(query_vector)
    query = (
        select(DocumentChunk, Document.title, distance.label("distance"))
        .join(Document, DocumentChunk.document_id == Document.id)
        .where(*_chunk_filters(organization_id, document_id, client_id))
        .order_by(distance)
        .limit(top_k)
    )
    results = []
    for chunk, title, dist in db.execute(query).all():
        results.append(
            RetrievedChunk(
                chunk_id=chunk.id,
                document_id=chunk.document_id,
                document_title=title,
                chunk_index=chunk.chunk_index,
                content=chunk.content,
                similarity=round(1.0 - float(dist), 4),
            )
        )
    return results


def _search_python(db, *, organization_id, query_vector, top_k, document_id, client_id):
    rows = db.execute(
        select(DocumentChunk, Document.title)
        .join(Document, DocumentChunk.document_id == Document.id)
        .where(*_chunk_filters(organization_id, document_id, client_id))
    ).all()
    if not rows:
        return []
    q = np.asarray(query_vector, dtype=np.float32)
    q_norm = np.linalg.norm(q) or 1.0
    scored = []
    for chunk, title in rows:
        v = np.asarray(chunk.embedding, dtype=np.float32)
        denom = (np.linalg.norm(v) or 1.0) * q_norm
        similarity = float(np.dot(q, v) / denom)
        scored.append((similarity, chunk, title))
    scored.sort(key=lambda item: item[0], reverse=True)
    return [
        RetrievedChunk(
            chunk_id=chunk.id,
            document_id=chunk.document_id,
            document_title=title,
            chunk_index=chunk.chunk_index,
            content=chunk.content,
            similarity=round(similarity, 4),
        )
        for similarity, chunk, title in scored[:top_k]
    ]
