"""Feature engineering for lead conversion prediction.

Features are derived from real lead attributes and activity history.
The same function serves training (from historical won/lost leads) and
inference (for open leads), so there is no train/serve skew.
"""
from __future__ import annotations

import math
from datetime import timezone

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.db.base import utcnow
from app.models.crm import Lead, LeadActivity

FEATURE_NAMES = [
    "log_budget",
    "log_company_size",
    "urgency_score",
    "priority_score",
    "interaction_count",
    "days_since_last_activity",
    "days_since_created",
    "source_referral",
    "source_website",
    "source_ads",
    "source_outbound",
    "source_event",
    "has_email",
    "has_phone",
    "has_requirements",
]

_LEVEL = {"low": 0.0, "medium": 0.5, "high": 1.0}
_KNOWN_SOURCES = ("referral", "website", "ads", "outbound", "event")


def extract_features(db: Session, lead: Lead) -> dict[str, float]:
    interaction_count = db.scalar(
        select(func.count(LeadActivity.id)).where(
            LeadActivity.lead_id == lead.id,
            LeadActivity.kind.in_(["note", "call", "email", "meeting"]),
        )
    ) or 0

    now = utcnow()
    last = lead.last_activity_at or lead.created_at
    if last is not None and last.tzinfo is None:
        last = last.replace(tzinfo=timezone.utc)
    created = lead.created_at
    if created is not None and created.tzinfo is None:
        created = created.replace(tzinfo=timezone.utc)

    source = (lead.source or "").lower()
    features: dict[str, float] = {
        "log_budget": math.log1p(float(lead.budget or 0.0)),
        "log_company_size": math.log1p(float(lead.company_size or 0)),
        "urgency_score": _LEVEL.get(lead.urgency, 0.5),
        "priority_score": _LEVEL.get(lead.priority, 0.5),
        "interaction_count": float(interaction_count),
        "days_since_last_activity": float((now - last).days if last else 90),
        "days_since_created": float((now - created).days if created else 0),
        "has_email": 1.0 if lead.email else 0.0,
        "has_phone": 1.0 if lead.phone else 0.0,
        "has_requirements": 1.0 if (lead.requirements or "").strip() else 0.0,
    }
    for known in _KNOWN_SOURCES:
        features[f"source_{known}"] = 1.0 if source == known else 0.0
    return features


def features_to_vector(features: dict[str, float]) -> list[float]:
    return [features[name] for name in FEATURE_NAMES]
