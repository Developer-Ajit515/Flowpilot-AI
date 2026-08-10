"""AI assistant: tool use, authorization, human-in-the-loop, usage tracking."""
from datetime import date, timedelta


def test_chat_uses_tools_and_logs_them(make_user, fake_llm, db_session):
    user = make_user()
    client = user.post("/api/v1/clients", json={"name": "Acme Corp"}).json()
    invoice = user.post(
        "/api/v1/invoices",
        json={
            "client_id": client["id"],
            "due_date": (date.today() - timedelta(days=15)).isoformat(),
            "items": [{"description": "Retainer", "quantity": 1, "unit_price": 2500}],
        },
    ).json()
    user.patch(f"/api/v1/invoices/{invoice['id']}", json={"status": "sent"})

    response = user.post("/api/v1/ai/chat", json={"message": "Show me overdue invoices."})
    assert response.status_code == 200
    body = response.json()
    assert any(tc["tool"] == "get_overdue_invoices" for tc in body["tool_calls"])
    assert "INV-" in body["content"] or "2500" in body["content"]

    from app.models.ai import AIToolCall

    calls = db_session.query(AIToolCall).filter_by(tool_name="get_overdue_invoices").all()
    assert any(str(c.organization_id) == user.org_id and c.status == "ok" for c in calls)


def test_chat_conversation_persists(make_user, fake_llm):
    user = make_user()
    first = user.post("/api/v1/ai/chat", json={"message": "Which leads should I follow up with?"})
    conversation_id = first.json()["conversation_id"]
    second = user.post(
        "/api/v1/ai/chat",
        json={"message": "What about project risks?", "conversation_id": conversation_id},
    )
    assert second.json()["conversation_id"] == conversation_id
    messages = user.get(f"/api/v1/ai/conversations/{conversation_id}/messages").json()
    assert len(messages) == 4  # 2 user + 2 assistant


def test_draft_email_requires_human_approval(make_user, fake_llm):
    user = make_user()
    response = user.post("/api/v1/ai/chat", json={"message": "Please draft an email follow-up."})
    body = response.json()
    assert body["pending_action_ids"], "draft_email should create a pending action"
    action_id = body["pending_action_ids"][0]

    actions = user.get("/api/v1/ai/actions", params={"status": "pending"}).json()
    assert any(a["id"] == action_id for a in actions["items"])

    review = user.post(
        f"/api/v1/ai/actions/{action_id}/review",
        json={"decision": "approve", "payload_override": {"subject": "Edited subject"}},
    )
    assert review.status_code == 200
    reviewed = review.json()
    assert reviewed["status"] == "executed"
    assert reviewed["result"]["delivery"] == "outbox"
    assert reviewed["payload"]["subject"] == "Edited subject"

    # Approving twice fails.
    again = user.post(f"/api/v1/ai/actions/{action_id}/review", json={"decision": "approve"})
    assert again.status_code == 400


def test_reject_action(make_user, fake_llm):
    user = make_user()
    draft = user.post(
        "/api/v1/ai/email/draft",
        json={"client_message": "We would like to renegotiate the contract pricing next week."},
    ).json()
    assert draft["analysis"]["intent"] == "negotiation"
    action_id = draft["action_id"]
    review = user.post(f"/api/v1/ai/actions/{action_id}/review", json={"decision": "reject"})
    assert review.json()["status"] == "rejected"


def test_employee_cannot_approve_actions(make_user, make_member, fake_llm):
    owner = make_user()
    employee = make_member(owner, "employee")
    draft = owner.post(
        "/api/v1/ai/email/draft", json={"client_message": "Please send the invoice again."}
    ).json()
    response = employee.post(
        f"/api/v1/ai/actions/{draft['action_id']}/review", json={"decision": "approve"}
    )
    assert response.status_code == 403


def test_meeting_intelligence_flow(make_user, fake_llm):
    user = make_user()
    project = user.post("/api/v1/projects", json={"name": "Client Portal"}).json()
    meeting = user.post(
        "/api/v1/meetings/analyze",
        json={
            "title": "Sprint planning with client",
            "transcript": "Client wants dashboard redesign by September 20. John will own it.",
            "project_id": project["id"],
        },
    ).json()
    assert meeting["analysis"]["summary"]
    tasks = user.get(f"/api/v1/meetings/{meeting['id']}/tasks").json()
    assert len(tasks) == 1 and tasks[0]["status"] == "pending"

    approved = user.post(
        f"/api/v1/meetings/{meeting['id']}/tasks/{tasks[0]['id']}/approve"
    ).json()
    assert approved["status"] == "approved"
    assert approved["created_task_id"]

    project_tasks = user.get("/api/v1/tasks", params={"project_id": project["id"]}).json()
    assert any(t["created_by_ai"] and t["title"] == "Dashboard redesign" for t in project_tasks["items"])
    assert any(t["due_date"] == "2026-09-20" for t in project_tasks["items"])


def test_project_ai_analysis(make_user, fake_llm):
    user = make_user()
    project = user.post("/api/v1/projects", json={"name": "Risky Build"}).json()
    analysis = user.post(f"/api/v1/projects/{project['id']}/analyze").json()
    assert analysis["health"] in ("HEALTHY", "AT_RISK", "CRITICAL")
    assert 0 <= analysis["risk_score"] <= 100


def test_ai_insights_and_usage_tracking(make_user, fake_llm):
    user = make_user()
    user.post("/api/v1/ai/chat", json={"message": "How much revenue did we make?"})
    insights = user.get("/api/v1/ai/insights").json()
    assert insights["signals"], "signals are always computed from the database"
    usage = user.get("/api/v1/ai/usage").json()
    assert usage["total_requests"] >= 1
    assert usage["estimated_cost_usd"] >= 0
    assert any(f["feature"] == "chat" for f in usage["by_feature"])


def test_ai_disabled_fails_explicitly(make_user):
    """Without a configured provider, AI endpoints return 503 — no fakes."""
    user = make_user()
    response = user.post("/api/v1/ai/chat", json={"message": "hello"})
    assert response.status_code == 503
    assert response.json()["error"]["code"] == "AI_UNAVAILABLE"
