"""ML lead-scoring evaluation.

Builds a synthetic-but-plausible labeled dataset through the public API
surface (Lead rows), trains via the production training pipeline
(XGBoost vs logistic-regression baseline on a held-out split), and
prints a model card: metrics, baseline comparison, features, and
limitations.

    python -m evals.run_ml_eval
"""
from __future__ import annotations

import os
import random
import sys
import tempfile
import uuid
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

tmp = tempfile.mkdtemp(prefix="flowpilot-ml-eval-")
os.environ.update(
    {
        "DATABASE_URL": f"sqlite:///{tmp}/eval.db",
        "ENVIRONMENT": "test",
        "ML_MODEL_DIR": f"{tmp}/models",
    }
)

from app.core.config import get_settings

get_settings.cache_clear()

from app.db.base import Base
from app.db.session import get_engine, get_session_factory, reset_engine
import app.models  # noqa: F401
from app.models.crm import Lead
from app.models.organization import Organization
from app.ml.train import train_lead_scoring_model
from app.ml.features import FEATURE_NAMES


def main() -> int:
    reset_engine()
    Base.metadata.create_all(get_engine())
    db = get_session_factory()()
    rng = random.Random(7)

    org = Organization(name="ML Eval Org", slug=f"ml-eval-{uuid.uuid4().hex[:8]}")
    db.add(org)
    db.flush()

    # Labeled dataset with a realistic signal + noise: strong leads
    # (high budget, referral, high urgency) win ~80% of the time.
    n = 300
    for i in range(n):
        strong = i % 2 == 0
        won = rng.random() < (0.85 if strong else 0.12)
        db.add(
            Lead(
                organization_id=org.id,
                name=f"Lead {i}",
                budget=rng.uniform(80_000, 400_000) if strong else rng.uniform(1_000, 60_000),
                company_size=rng.randint(30, 500) if strong else rng.randint(1, 50),
                source="referral" if strong and rng.random() < 0.7 else rng.choice(
                    ["website", "ads", "outbound", "event"]
                ),
                urgency="high" if strong else rng.choice(["low", "medium"]),
                priority=rng.choice(["low", "medium", "high"]),
                email=f"lead{i}@example.com" if rng.random() < 0.8 else None,
                phone="+1 555" if rng.random() < 0.6 else None,
                requirements="Needs a full rebuild" if rng.random() < 0.5 else None,
                status="won" if won else "lost",
            )
        )
    db.commit()

    version = train_lead_scoring_model(db, organization_id=org.id)
    db.commit()
    metrics = version.metrics

    print("\nLead-scoring model card")
    print("=" * 60)
    print(f"algorithm       : {version.algorithm}")
    print(f"training rows   : {version.training_rows} (held-out test: {metrics['test_size']})")
    print(f"positive rate   : {metrics['positive_rate']:.1%}")
    print(f"features ({len(FEATURE_NAMES)})   : {', '.join(FEATURE_NAMES)}")
    print("-" * 60)
    print(f"{'metric':<12}{'chosen':>10}{'xgboost':>10}{'baseline':>10}")
    for key in ("accuracy", "precision", "recall", "f1", "roc_auc"):
        print(
            f"{key:<12}{metrics['chosen'].get(key) or 0:>10.3f}"
            f"{metrics['xgboost'].get(key) or 0:>10.3f}"
            f"{metrics['baseline_logistic'].get(key) or 0:>10.3f}"
        )
    print("-" * 60)
    print(
        "Limitations: trained on synthetic labels for this evaluation; in\n"
        "production the model trains per-organization on real closed leads\n"
        "and must reach 30+ labeled rows (8+ per class) before training is\n"
        "allowed. Scores are decision support, not decisions."
    )
    auc = metrics["chosen"].get("roc_auc") or 0
    ok = auc > 0.75
    print(f"\nRESULT: {'PASS' if ok else 'FAIL'} (ROC-AUC {auc:.3f} vs required > 0.75)")
    db.close()
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
