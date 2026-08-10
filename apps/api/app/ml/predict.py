"""Lead conversion prediction + feature-grounded explanation."""
from __future__ import annotations

import uuid
from functools import lru_cache

import joblib
import numpy as np
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.errors import BadRequestError
from app.ml.features import FEATURE_NAMES, extract_features, features_to_vector
from app.models.crm import Lead, LeadScore
from app.models.ml import MLModelVersion, MLPrediction


def get_active_model_version(db: Session, organization_id: uuid.UUID) -> MLModelVersion | None:
    """Org-specific active model, falling back to the global model."""
    org_model = db.scalar(
        select(MLModelVersion).where(
            MLModelVersion.kind == "lead_scoring",
            MLModelVersion.organization_id == organization_id,
            MLModelVersion.is_active.is_(True),
        )
    )
    if org_model is not None:
        return org_model
    return db.scalar(
        select(MLModelVersion).where(
            MLModelVersion.kind == "lead_scoring",
            MLModelVersion.organization_id.is_(None),
            MLModelVersion.is_active.is_(True),
        )
    )


@lru_cache(maxsize=16)
def _load_artifact(artifact_path: str):
    return joblib.load(artifact_path)


def _explain(model, features: dict[str, float], vector: np.ndarray) -> dict:
    """Explanation grounded in the actual model.

    For tree models we use per-feature importances weighted by how far
    the lead's feature value deviates from a neutral point; for the
    linear baseline we use coefficient * value contributions.
    """
    contributions: list[tuple[str, float]] = []
    inner = model.named_steps["clf"] if hasattr(model, "named_steps") else model

    if hasattr(inner, "coef_"):  # logistic regression pipeline
        scaler = model.named_steps.get("scaler") if hasattr(model, "named_steps") else None
        x = scaler.transform(vector.reshape(1, -1))[0] if scaler is not None else vector
        for name, weight, value in zip(FEATURE_NAMES, inner.coef_[0], x):
            contributions.append((name, float(weight * value)))
    elif hasattr(inner, "feature_importances_"):
        importances = inner.feature_importances_
        for name, importance, value in zip(FEATURE_NAMES, importances, vector):
            contributions.append((name, float(importance) * (1.0 if value > 0 else -0.2)))
    contributions.sort(key=lambda item: abs(item[1]), reverse=True)

    labels = {
        "log_budget": f"budget ({int(np.expm1(features['log_budget'])):,})",
        "log_company_size": f"company size (~{int(np.expm1(features['log_company_size']))})",
        "urgency_score": f"urgency ({'high' if features['urgency_score'] > 0.7 else 'medium' if features['urgency_score'] > 0.3 else 'low'})",
        "priority_score": "priority",
        "interaction_count": f"{int(features['interaction_count'])} interactions",
        "days_since_last_activity": f"{int(features['days_since_last_activity'])} days since last activity",
        "days_since_created": "lead age",
        "source_referral": "referral source",
        "source_website": "website source",
        "source_ads": "ads source",
        "source_outbound": "outbound source",
        "source_event": "event source",
        "has_email": "email on file",
        "has_phone": "phone on file",
        "has_requirements": "requirements captured",
    }
    positive = [labels[n] for n, c in contributions[:6] if c > 0][:3]
    negative = [labels[n] for n, c in contributions[:6] if c < 0][:3]
    return {
        "top_positive_factors": positive,
        "top_negative_factors": negative,
        "feature_contributions": [
            {"feature": name, "contribution": round(value, 4)} for name, value in contributions[:8]
        ],
    }


def score_lead(db: Session, membership, lead: Lead) -> LeadScore:
    model_version = get_active_model_version(db, lead.organization_id)
    if model_version is None:
        raise BadRequestError(
            "No trained lead-scoring model is available yet. Train a model first "
            "(POST /api/v1/ml/lead-scoring/train) once enough leads are closed."
        )
    artifact = _load_artifact(model_version.artifact_path)
    model = artifact["model"]

    features = extract_features(db, lead)
    vector = np.asarray(features_to_vector(features), dtype=np.float32)
    probability = float(model.predict_proba(vector.reshape(1, -1))[0, 1])
    score = int(round(probability * 100))
    risk = "low" if probability >= 0.65 else "medium" if probability >= 0.35 else "high"

    explanation = _explain(model, features, vector)
    explanation["summary"] = _summary_sentence(score, explanation)

    lead_score = LeadScore(
        lead_id=lead.id,
        organization_id=lead.organization_id,
        model_version_id=model_version.id,
        probability=round(probability, 4),
        score=score,
        risk=risk,
        features=features,
        explanation=explanation,
    )
    db.add(lead_score)
    db.add(
        MLPrediction(
            organization_id=lead.organization_id,
            model_version_id=model_version.id,
            subject_type="lead",
            subject_id=lead.id,
            prediction=round(probability, 4),
            features=features,
        )
    )
    db.flush()
    return lead_score


def _summary_sentence(score: int, explanation: dict) -> str:
    positives = explanation.get("top_positive_factors") or []
    negatives = explanation.get("top_negative_factors") or []
    if score >= 65:
        base = f"High score ({score}/100)"
    elif score >= 35:
        base = f"Moderate score ({score}/100)"
    else:
        base = f"Low score ({score}/100)"
    parts = [base]
    if positives:
        parts.append("driven by " + ", ".join(positives))
    if negatives:
        parts.append("held back by " + ", ".join(negatives))
    return "; ".join(parts) + "."
