"""Lead-scoring model training with evaluation and versioning.

- Trains on the organization's closed leads (won=1 / lost=0). When an
  org lacks labeled volume, pooled cross-org training builds a global
  model (organization_id NULL) used as fallback.
- Compares an XGBoost classifier against a logistic-regression baseline
  on a held-out split; the better ROC-AUC wins and its metrics are
  persisted on the MLModelVersion row.
- Artifacts are saved with joblib under ML_MODEL_DIR and versioned in
  the database. Training never replaces the active model silently unless
  activate=True.
"""
from __future__ import annotations

import uuid
from pathlib import Path

import joblib
import numpy as np
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.errors import BadRequestError
from app.db.base import utcnow
from app.ml.features import FEATURE_NAMES, extract_features, features_to_vector
from app.models.crm import Lead
from app.models.ml import MLModelVersion

MIN_TRAINING_ROWS = 30
MIN_CLASS_COUNT = 8


def _collect_training_data(
    db: Session, organization_id: uuid.UUID | None
) -> tuple[np.ndarray, np.ndarray]:
    query = select(Lead).where(Lead.status.in_(["won", "lost"]), Lead.deleted_at.is_(None))
    if organization_id is not None:
        query = query.where(Lead.organization_id == organization_id)
    leads = db.scalars(query).all()
    X, y = [], []
    for lead in leads:
        X.append(features_to_vector(extract_features(db, lead)))
        y.append(1 if lead.status == "won" else 0)
    return np.asarray(X, dtype=np.float32), np.asarray(y, dtype=np.int32)


def _evaluate(model, X_test: np.ndarray, y_test: np.ndarray) -> dict:
    from sklearn.metrics import (
        accuracy_score,
        f1_score,
        precision_score,
        recall_score,
        roc_auc_score,
    )

    probabilities = model.predict_proba(X_test)[:, 1]
    predictions = (probabilities >= 0.5).astype(int)
    metrics = {
        "accuracy": round(float(accuracy_score(y_test, predictions)), 4),
        "precision": round(float(precision_score(y_test, predictions, zero_division=0)), 4),
        "recall": round(float(recall_score(y_test, predictions, zero_division=0)), 4),
        "f1": round(float(f1_score(y_test, predictions, zero_division=0)), 4),
    }
    try:
        metrics["roc_auc"] = round(float(roc_auc_score(y_test, probabilities)), 4)
    except ValueError:
        metrics["roc_auc"] = None
    return metrics


def train_lead_scoring_model(
    db: Session, *, organization_id: uuid.UUID | None, activate: bool = True
) -> MLModelVersion:
    from sklearn.linear_model import LogisticRegression
    from sklearn.model_selection import train_test_split
    from sklearn.pipeline import Pipeline
    from sklearn.preprocessing import StandardScaler
    from xgboost import XGBClassifier

    X, y = _collect_training_data(db, organization_id)
    if len(y) < MIN_TRAINING_ROWS or y.sum() < MIN_CLASS_COUNT or (len(y) - y.sum()) < MIN_CLASS_COUNT:
        raise BadRequestError(
            f"Not enough labeled leads to train: need at least {MIN_TRAINING_ROWS} closed leads "
            f"with {MIN_CLASS_COUNT}+ in each class (won/lost). "
            f"Currently: {len(y)} closed, {int(y.sum())} won."
        )

    X_train, X_test, y_train, y_test = train_test_split(
        X, y, test_size=0.25, random_state=42, stratify=y
    )

    baseline = Pipeline(
        [("scaler", StandardScaler()), ("clf", LogisticRegression(max_iter=1000))]
    )
    baseline.fit(X_train, y_train)
    baseline_metrics = _evaluate(baseline, X_test, y_test)

    xgb = XGBClassifier(
        n_estimators=200,
        max_depth=4,
        learning_rate=0.08,
        subsample=0.9,
        colsample_bytree=0.9,
        eval_metric="logloss",
        random_state=42,
    )
    xgb.fit(X_train, y_train)
    xgb_metrics = _evaluate(xgb, X_test, y_test)

    def _auc(metrics: dict) -> float:
        return metrics.get("roc_auc") or 0.0

    if _auc(xgb_metrics) >= _auc(baseline_metrics):
        chosen, chosen_metrics, algorithm = xgb, xgb_metrics, "xgboost"
    else:
        chosen, chosen_metrics, algorithm = baseline, baseline_metrics, "logistic_baseline"

    settings = get_settings()
    model_dir = Path(settings.ml_model_dir)
    model_dir.mkdir(parents=True, exist_ok=True)

    latest = db.scalar(
        select(func.max(MLModelVersion.version)).where(
            MLModelVersion.kind == "lead_scoring",
            MLModelVersion.organization_id == organization_id
            if organization_id is not None
            else MLModelVersion.organization_id.is_(None),
        )
    ) or 0
    version_number = latest + 1
    scope = str(organization_id) if organization_id else "global"
    artifact_path = model_dir / f"lead_scoring_{scope}_v{version_number}.joblib"
    joblib.dump({"model": chosen, "feature_names": FEATURE_NAMES}, artifact_path)

    if activate:
        # Deactivate previous versions in this scope.
        previous = db.scalars(
            select(MLModelVersion).where(
                MLModelVersion.kind == "lead_scoring",
                MLModelVersion.organization_id == organization_id
                if organization_id is not None
                else MLModelVersion.organization_id.is_(None),
                MLModelVersion.is_active.is_(True),
            )
        ).all()
        for old in previous:
            old.is_active = False

    version = MLModelVersion(
        organization_id=organization_id,
        kind="lead_scoring",
        version=version_number,
        algorithm=algorithm,
        artifact_path=str(artifact_path),
        is_active=activate,
        trained_at=utcnow(),
        training_rows=int(len(y)),
        feature_names=FEATURE_NAMES,
        metrics={
            "chosen": chosen_metrics,
            "baseline_logistic": baseline_metrics,
            "xgboost": xgb_metrics,
            "test_size": int(len(y_test)),
            "positive_rate": round(float(y.mean()), 4),
        },
    )
    db.add(version)
    db.flush()
    return version
