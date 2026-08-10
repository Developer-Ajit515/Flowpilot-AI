"""CRUD + business rules for leads, projects/tasks, invoices, analytics."""
from datetime import date, timedelta


def test_lead_crud_and_activity_timeline(make_user):
    user = make_user()
    created = user.post(
        "/api/v1/leads",
        json={
            "name": "Priya Sharma",
            "company": "Northwind Retail",
            "email": "priya@northwind.example",
            "source": "referral",
            "budget": 150000,
            "urgency": "high",
            "status": "qualified",
        },
    )
    assert created.status_code == 201
    lead = created.json()

    updated = user.patch(f"/api/v1/leads/{lead['id']}", json={"status": "proposal"})
    assert updated.status_code == 200 and updated.json()["status"] == "proposal"

    user.post(
        f"/api/v1/leads/{lead['id']}/activities",
        json={"kind": "call", "content": "Discovery call went well"},
    )
    activities = user.get(f"/api/v1/leads/{lead['id']}/activities").json()
    kinds = {a["kind"] for a in activities}
    assert {"created", "status_change", "call"} <= kinds

    filtered = user.get("/api/v1/leads", params={"search": "Northwind", "status": "proposal"})
    assert filtered.json()["total"] == 1
    empty = user.get("/api/v1/leads", params={"search": "Nonexistent"})
    assert empty.json()["total"] == 0


def test_project_health_and_task_lifecycle(make_user):
    user = make_user()
    project = user.post(
        "/api/v1/projects",
        json={"name": "Website Revamp", "due_date": (date.today() + timedelta(days=30)).isoformat()},
    ).json()

    done_task = user.post(
        "/api/v1/tasks", json={"title": "Kickoff", "project_id": project["id"], "status": "done"}
    ).json()
    assert done_task["completed_at"] is not None

    overdue = user.post(
        "/api/v1/tasks",
        json={
            "title": "Wireframes",
            "project_id": project["id"],
            "due_date": (date.today() - timedelta(days=5)).isoformat(),
        },
    ).json()
    user.patch(
        f"/api/v1/tasks/{overdue['id']}",
        json={"is_blocked": True, "blocked_reason": "Waiting on brand assets"},
    )

    health = user.get(f"/api/v1/projects/{project['id']}/health").json()
    assert health["health"] in ("at_risk", "critical")
    assert any("overdue" in f for f in health["factors"])
    assert health["metrics"]["blocked_tasks"] == 1

    comment = user.post(
        f"/api/v1/tasks/{overdue['id']}/comments", json={"content": "Assets arrived"}
    )
    assert comment.status_code == 201
    assert len(user.get(f"/api/v1/tasks/{overdue['id']}/comments").json()) == 1


def test_task_assignment_creates_notification(make_user, make_member):
    owner = make_user()
    employee = make_member(owner, "employee")
    owner.post(
        "/api/v1/tasks", json={"title": "Review contract", "assignee_id": employee.user_id}
    )
    notifications = employee.get("/api/v1/notifications").json()
    assert notifications["total"] == 1
    assert notifications["items"][0]["kind"] == "task_assigned"
    assert employee.get("/api/v1/notifications/unread-count").json()["count"] == 1
    employee.post("/api/v1/notifications/read-all")
    assert employee.get("/api/v1/notifications/unread-count").json()["count"] == 0


def test_invoice_totals_payments_and_overdue(make_user):
    user = make_user()
    client = user.post("/api/v1/clients", json={"name": "Globex"}).json()
    invoice = user.post(
        "/api/v1/invoices",
        json={
            "client_id": client["id"],
            "due_date": (date.today() - timedelta(days=10)).isoformat(),
            "tax_rate": 10,
            "items": [
                {"description": "Design sprint", "quantity": 2, "unit_price": 1000},
                {"description": "Development", "quantity": 1, "unit_price": 3000},
            ],
        },
    ).json()
    assert invoice["subtotal"] == 5000
    assert invoice["total"] == 5500
    assert invoice["number"].startswith("INV-")

    user.patch(f"/api/v1/invoices/{invoice['id']}", json={"status": "sent"})
    overdue = user.get("/api/v1/invoices", params={"only_overdue": True}).json()
    assert overdue["total"] == 1

    partial = user.post(
        f"/api/v1/invoices/{invoice['id']}/payments", json={"amount": 2000, "method": "bank_transfer"}
    ).json()
    assert partial["status"] == "sent"
    paid = user.post(
        f"/api/v1/invoices/{invoice['id']}/payments", json={"amount": 3500}
    ).json()
    assert paid["status"] == "paid"
    assert paid["amount_paid"] == 5500


def test_dashboard_metrics_reflect_real_data(make_user):
    user = make_user()
    client = user.post("/api/v1/clients", json={"name": "Initech"}).json()
    user.post("/api/v1/leads", json={"name": "Open Lead"})
    user.post("/api/v1/leads", json={"name": "Won Lead", "status": "won"})
    user.post("/api/v1/leads", json={"name": "Lost Lead", "status": "lost"})
    invoice = user.post(
        "/api/v1/invoices",
        json={
            "client_id": client["id"],
            "items": [{"description": "Retainer", "quantity": 1, "unit_price": 4000}],
        },
    ).json()
    user.post(f"/api/v1/invoices/{invoice['id']}/payments", json={"amount": 4000})

    metrics = user.get("/api/v1/analytics/dashboard").json()
    assert metrics["active_clients"] == 1
    assert metrics["open_leads"] == 1
    assert metrics["lead_conversion_rate"] == 50.0
    assert metrics["total_revenue"] == 4000.0

    analytics = user.get("/api/v1/analytics").json()
    assert analytics["lead_funnel"][0]["status"] == "new"
    assert any(m["revenue"] == 4000.0 for m in analytics["revenue_over_time"])


def test_global_search(make_user):
    user = make_user()
    user.post("/api/v1/clients", json={"name": "Wayne Enterprises"})
    user.post("/api/v1/leads", json={"name": "Bruce Wayne"})
    results = user.get("/api/v1/search", params={"q": "Wayne"}).json()
    types = {r["type"] for r in results}
    assert {"client", "lead"} <= types
