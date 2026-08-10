"""Automation engine: triggers, conditions, approval-gated actions."""
from datetime import date, timedelta



def test_invoice_overdue_rule_creates_pending_reminder(make_user):
    user = make_user()
    client = user.post("/api/v1/clients", json={"name": "Slowpay Ltd"}).json()
    invoice = user.post(
        "/api/v1/invoices",
        json={
            "client_id": client["id"],
            "due_date": (date.today() - timedelta(days=20)).isoformat(),
            "items": [{"description": "Retainer", "quantity": 1, "unit_price": 1200}],
        },
    ).json()
    user.patch(f"/api/v1/invoices/{invoice['id']}", json={"status": "sent"})

    rule = user.post(
        "/api/v1/automation/rules",
        json={
            "name": "Chase overdue invoices",
            "trigger": "invoice_overdue",
            "conditions": {"min_days_overdue": 7},
            "action": "draft_payment_reminder",
        },
    ).json()
    run = user.post(f"/api/v1/automation/rules/{rule['id']}/run").json()
    assert run["status"] == "matched"
    assert run["matched_count"] == 1

    pending = user.get("/api/v1/ai/actions", params={"status": "pending"}).json()
    reminder = next(a for a in pending["items"] if "Payment reminder" in a["title"])
    assert invoice["number"] in reminder["payload"]["subject"]

    # Re-running does not duplicate the pending action.
    user.post(f"/api/v1/automation/rules/{rule['id']}/run")
    pending_after = user.get("/api/v1/ai/actions", params={"status": "pending"}).json()
    reminders = [a for a in pending_after["items"] if "Payment reminder" in a["title"]]
    assert len(reminders) == 1


def test_lead_inactive_rule_with_status_condition(make_user, db_session):
    user = make_user()
    lead = user.post(
        "/api/v1/leads", json={"name": "Sleepy Lead", "status": "qualified"}
    ).json()
    # Backdate the last activity to trigger inactivity.
    import uuid
    from datetime import datetime, timezone

    from app.models.crm import Lead

    row = db_session.get(Lead, uuid.UUID(lead["id"]))
    row.last_activity_at = datetime.now(timezone.utc) - timedelta(days=14)
    db_session.commit()

    rule = user.post(
        "/api/v1/automation/rules",
        json={
            "name": "Follow up on quiet qualified leads",
            "trigger": "lead_inactive",
            "conditions": {"days_inactive": 7, "lead_status": "qualified"},
            "action": "draft_followup_email",
        },
    ).json()
    run = user.post(f"/api/v1/automation/rules/{rule['id']}/run").json()
    assert run["matched_count"] == 1
    pending = user.get("/api/v1/ai/actions", params={"status": "pending"}).json()
    assert any("Sleepy Lead" in a["title"] for a in pending["items"])


def test_project_critical_rule_notifies_managers(make_user):
    user = make_user()
    project = user.post(
        "/api/v1/projects",
        json={"name": "Doomed Project", "due_date": (date.today() - timedelta(days=3)).isoformat()},
    ).json()
    for i in range(3):
        user.post(
            "/api/v1/tasks",
            json={
                "title": f"Overdue {i}",
                "project_id": project["id"],
                "due_date": (date.today() - timedelta(days=10)).isoformat(),
            },
        )
    user.get(f"/api/v1/projects/{project['id']}/health")

    rule = user.post(
        "/api/v1/automation/rules",
        json={
            "name": "Escalate critical projects",
            "trigger": "project_critical",
            "conditions": {"health_levels": ["critical", "at_risk"]},
            "action": "notify_manager",
        },
    ).json()
    run = user.post(f"/api/v1/automation/rules/{rule['id']}/run").json()
    assert run["matched_count"] >= 1
    notifications = user.get("/api/v1/notifications").json()
    assert any(n["kind"] == "automation_alert" for n in notifications["items"])
