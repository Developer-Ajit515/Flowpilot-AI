"""Tenant isolation: organization A must never see organization B's data."""


def test_cross_org_lead_access_denied(make_user):
    org_a = make_user("Alpha Agency")
    org_b = make_user("Beta Consulting")

    created = org_a.post("/api/v1/leads", json={"name": "Secret Lead", "budget": 50000})
    assert created.status_code == 201
    lead_id = created.json()["id"]

    # Org B cannot read, update, or archive org A's lead.
    assert org_b.get(f"/api/v1/leads/{lead_id}").status_code == 404
    assert org_b.patch(f"/api/v1/leads/{lead_id}", json={"name": "Stolen"}).status_code == 404
    assert org_b.delete(f"/api/v1/leads/{lead_id}").status_code == 404

    # Org B's list is empty; org A still sees its lead.
    assert org_b.get("/api/v1/leads").json()["total"] == 0
    assert org_a.get("/api/v1/leads").json()["total"] == 1


def test_membership_header_is_verified(client, make_user):
    """A user cannot simply send another org's id in the header."""
    org_a = make_user()
    org_b = make_user()
    response = client.get(
        "/api/v1/leads",
        headers={
            "Authorization": f"Bearer {org_a.access_token}",
            "X-Organization-Id": org_b.org_id,
        },
    )
    assert response.status_code == 403
    assert response.json()["error"]["code"] == "FORBIDDEN"


def test_cross_org_analytics_and_search_are_scoped(make_user):
    org_a = make_user()
    org_b = make_user()
    org_a.post("/api/v1/clients", json={"name": "Confidential GmbH"})
    results = org_b.get("/api/v1/search", params={"q": "Confidential"}).json()
    assert results == []
    metrics = org_b.get("/api/v1/analytics/dashboard").json()
    assert metrics["active_clients"] == 0


def test_cross_org_conversation_access(make_user, fake_llm):
    org_a = make_user()
    org_b = make_user()
    chat = org_a.post("/api/v1/ai/chat", json={"message": "Show me overdue invoices."})
    assert chat.status_code == 200
    conversation_id = chat.json()["conversation_id"]
    response = org_b.get(f"/api/v1/ai/conversations/{conversation_id}/messages")
    assert response.status_code == 404
