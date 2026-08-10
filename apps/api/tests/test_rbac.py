"""RBAC enforcement on the backend."""


def test_employee_cannot_manage_clients_or_members(make_user, make_member):
    owner = make_user()
    employee = make_member(owner, "employee")

    assert employee.post("/api/v1/clients", json={"name": "Nope Inc"}).status_code == 403
    assert (
        employee.post(
            "/api/v1/organization/members",
            json={
                "email": "x@example.com",
                "full_name": "X",
                "role": "employee",
                "password": "Sup3rSecret!x",
            },
        ).status_code
        == 403
    )
    # But employees can read leads and create tasks.
    assert employee.get("/api/v1/leads").status_code == 200
    assert employee.post("/api/v1/tasks", json={"title": "My task"}).status_code == 201


def test_employee_sees_only_assigned_projects(make_user, make_member):
    owner = make_user()
    employee = make_member(owner, "employee")

    p_assigned = owner.post(
        "/api/v1/projects", json={"name": "Assigned", "member_ids": [employee.user_id]}
    ).json()
    p_hidden = owner.post("/api/v1/projects", json={"name": "Hidden"}).json()

    listing = employee.get("/api/v1/projects").json()
    names = [p["name"] for p in listing["items"]]
    assert "Assigned" in names and "Hidden" not in names
    assert employee.get(f"/api/v1/projects/{p_assigned['id']}").status_code == 200
    assert employee.get(f"/api/v1/projects/{p_hidden['id']}").status_code == 403


def test_client_role_is_restricted_to_own_client(make_user, make_member):
    owner = make_user()
    client_record = owner.post("/api/v1/clients", json={"name": "Acme Corp"}).json()
    other_client = owner.post("/api/v1/clients", json={"name": "Other LLC"}).json()
    portal_user = make_member(owner, "client", client_id=client_record["id"])

    # Sees own client only.
    assert portal_user.get(f"/api/v1/clients/{client_record['id']}").status_code == 200
    assert portal_user.get(f"/api/v1/clients/{other_client['id']}").status_code == 403
    # Cannot read leads or use the AI assistant.
    assert portal_user.get("/api/v1/leads").status_code == 403
    assert portal_user.post("/api/v1/ai/chat", json={"message": "hi"}).status_code == 403
    # Cannot view audit logs.
    assert portal_user.get("/api/v1/audit-logs").status_code == 403


def test_owner_can_change_roles_but_not_owner(make_user, make_member):
    owner = make_user()
    employee = make_member(owner, "employee")
    members = owner.get("/api/v1/organization/members").json()
    employee_member = next(m for m in members if m["email"] == employee.email)
    owner_member = next(m for m in members if m["email"] == owner.email)

    assert (
        owner.patch(
            f"/api/v1/organization/members/{employee_member['id']}/role",
            json={"role": "manager"},
        ).status_code
        == 200
    )
    assert (
        owner.patch(
            f"/api/v1/organization/members/{owner_member['id']}/role",
            json={"role": "admin"},
        ).status_code
        == 403
    )


def test_role_change_is_audited(make_user, make_member):
    owner = make_user()
    employee = make_member(owner, "employee")
    members = owner.get("/api/v1/organization/members").json()
    member = next(m for m in members if m["email"] == employee.email)
    owner.patch(f"/api/v1/organization/members/{member['id']}/role", json={"role": "manager"})
    logs = owner.get("/api/v1/audit-logs", params={"action": "member.role_changed"}).json()
    assert logs["total"] >= 1
    assert logs["items"][0]["meta"]["to"] == "manager"
