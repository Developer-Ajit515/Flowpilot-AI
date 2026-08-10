import uuid
from datetime import datetime

from pydantic import BaseModel, Field

from app.schemas.common import ORMModel


class DocumentOut(ORMModel):
    id: uuid.UUID
    organization_id: uuid.UUID
    client_id: uuid.UUID | None
    project_id: uuid.UUID | None
    uploaded_by_id: uuid.UUID | None
    title: str
    filename: str
    content_type: str
    size_bytes: int
    status: str
    error: str | None
    is_client_visible: bool
    chunk_count: int
    processed_at: datetime | None
    created_at: datetime


class DocumentUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=300)
    client_id: uuid.UUID | None = None
    project_id: uuid.UUID | None = None
    is_client_visible: bool | None = None


class DocumentChunkOut(ORMModel):
    id: uuid.UUID
    chunk_index: int
    content: str
    token_estimate: int
