"""ML lead scoring: training, evaluation, prediction, explainability."""
import random

import pytest


def _seed_labeled_leads(user, count: int = 60):
    """Create a labeled dataset with a learnable signal:
    high budget + referral + high urgency leads mostly win."""
    rng = random.Random(42)
    for i in range(count):
        strong = i % 2 == 0
        budget = rng.uniform(80000, 200000) if strong else rng.uniform(1000, 20000)
        source = "referral" if strong else rng.choice(["ads", "website"])
        urgency = "high" if strong else "low"
        won = rng.random() < (0.85 if strong else 0.15)
        response = user.post(
            "/api/v1/leads",
            json={
                "name": f"Lead {i}",
                "company": f"Company {i}",
                "budget": round(budget, 2),
                "company_size": rng.randint(5, 500),
                "source": source,
                "urgency": urgency,
                "status": "won" if won else "lost",
            },
        )
        assert response.status_code == 201


@pytest.fixture()
def trained_org(make_user):
    user = make_user()
    _seed_labeled_leads(user)
    result = user.post("/api/v1/ml/lead-scoring/train")
    assert result.status_code == 200, result.text
    return user, result.json()


def test_training_produces_versioned_model_with_metrics(trained_org):
    user, training = trained_org
    assert training["version"] == 1
    assert training["algorithm"] in ("xgboost", "logistic_baseline")
    metrics = training["metrics"]
    for key in ("accuracy", "precision", "recall", "f1", "roc_auc"):
        assert key in metrics["chosen"]
    # The learnable signal should beat coin flips comfortably.
    assert metrics["chosen"]["roc_auc"] > 0.7
    assert "baseline_logistic" in metrics and "xgboost" in metrics

    model_info = user.get("/api/v1/ml/lead-scoring/model").json()
    assert model_info["active"] is True
    assert model_info["training_rows"] >= 30
    assert "log_budget" in model_info["feature_names"]


def test_retraining_bumps_version(trained_org):
    user, _ = trained_org
    second = user.post("/api/v1/ml/lead-scoring/train").json()
    assert second["version"] == 2
    assert user.get("/api/v1/ml/lead-scoring/model").json()["version"] == 2


def test_scoring_open_lead_with_explanation(trained_org):
    user, _ = trained_org
    strong_lead = user.post(
        "/api/v1/leads",
        json={
            "name": "Hot Prospect",
            "budget": 180000,
            "company_size": 120,
            "source": "referral",
            "urgency": "high",
            "status": "qualified",
        },
    ).json()
    weak_lead = user.post(
        "/api/v1/leads",
        json={"name": "Cold Prospect", "budget": 2000, "source": "ads", "urgency": "low"},
    ).json()

    strong = user.post(f"/api/v1/leads/{strong_lead['id']}/score").json()
    weak = user.post(f"/api/v1/leads/{weak_lead['id']}/score").json()

    assert 0 <= strong["score"] <= 100 and 0 <= weak["score"] <= 100
    assert strong["score"] > weak["score"]
    assert strong["risk"] in ("low", "medium", "high")
    assert strong["explanation"]["summary"]
    assert strong["explanation"]["feature_contributions"]

    # Prediction history is persisted and shown on the lead.
    history = user.get(f"/api/v1/leads/{strong_lead['id']}/scores").json()
    assert len(history) == 1
    lead_out = user.get(f"/api/v1/leads/{strong_lead['id']}").json()
    assert lead_out["latest_score"]["score"] == strong["score"]


def test_training_requires_enough_labels(make_user):
    user = make_user()
    user.post("/api/v1/leads", json={"name": "Only Lead", "status": "won"})
    response = user.post("/api/v1/ml/lead-scoring/train")
    assert response.status_code == 400
    assert "Not enough labeled leads" in response.json()["error"]["message"]


def test_scoring_without_model_fails_cleanly(make_user):
    user = make_user()
    lead = user.post("/api/v1/leads", json={"name": "Unscored"}).json()
    response = user.post(f"/api/v1/leads/{lead['id']}/score")
    assert response.status_code == 400
    assert "No trained lead-scoring model" in response.json()["error"]["message"]
