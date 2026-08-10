"""Initial schema — all FlowPilot AI tables.

Revision ID: 0001
Revises:
Create Date: 2026-08-10

This initial revision creates the full schema from the SQLAlchemy
metadata (the models are the single source of truth for revision 1).
On PostgreSQL it also enables the pgvector extension and builds an
IVFFlat index for document-chunk similarity search. Subsequent schema
changes must be added as normal incremental Alembic revisions
(`alembic revision --autogenerate`).
"""
from alembic import op

from app.db.base import Base
import app.models  # noqa: F401

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    if bind.dialect.name == "postgresql":
        op.execute("CREATE EXTENSION IF NOT EXISTS vector")
    Base.metadata.create_all(bind=bind)
    if bind.dialect.name == "postgresql":
        op.execute(
            "CREATE INDEX IF NOT EXISTS ix_document_chunks_embedding "
            "ON document_chunks USING ivfflat (embedding vector_cosine_ops) WITH (lists = 100)"
        )


def downgrade() -> None:
    Base.metadata.drop_all(bind=op.get_bind())
