import uuid
from datetime import datetime

from sqlalchemy import Boolean, DateTime, Float, ForeignKey, Index, Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, TimestampMixin, UUIDPrimaryKeyMixin
from app.db.types import GUID, JSONType


class MLModelVersion(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """A trained model artifact + its evaluation metrics.

    Exactly one version per (organization scope, kind) should be active.
    organization_id NULL means a global model trained on pooled data.
    """

    __tablename__ = "ml_model_versions"

    organization_id: Mapped[uuid.UUID | None] = mapped_column(
        GUID(), ForeignKey("organizations.id", ondelete="CASCADE"), index=True
    )
    kind: Mapped[str] = mapped_column(String(40), default="lead_scoring", nullable=False)
    version: Mapped[int] = mapped_column(Integer, nullable=False)
    algorithm: Mapped[str] = mapped_column(String(60), nullable=False)  # xgboost | logistic_baseline
    artifact_path: Mapped[str] = mapped_column(String(500), nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    trained_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    training_rows: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    feature_names: Mapped[list] = mapped_column(JSONType, default=list, nullable=False)
    metrics: Mapped[dict] = mapped_column(JSONType, default=dict, nullable=False)  # accuracy, f1, roc_auc, ...
    notes: Mapped[str | None] = mapped_column(String(1000))


class MLPrediction(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "ml_predictions"
    __table_args__ = (Index("ix_ml_predictions_org", "organization_id", "created_at"),)

    organization_id: Mapped[uuid.UUID] = mapped_column(
        GUID(), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False
    )
    model_version_id: Mapped[uuid.UUID | None] = mapped_column(
        GUID(), ForeignKey("ml_model_versions.id", ondelete="SET NULL")
    )
    subject_type: Mapped[str] = mapped_column(String(40), nullable=False)  # lead
    subject_id: Mapped[uuid.UUID] = mapped_column(GUID(), nullable=False)
    prediction: Mapped[float] = mapped_column(Float, nullable=False)
    features: Mapped[dict] = mapped_column(JSONType, default=dict, nullable=False)
