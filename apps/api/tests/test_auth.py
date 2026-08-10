"""Authentication: registration, login, token refresh rotation, reuse detection."""


def test_register_and_me(client, make_user):
    user = make_user()
    me = client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {user.access_token}"})
    assert me.status_code == 200
    body = me.json()
    assert body["user"]["email"] == user.email
    assert body["memberships"][0]["role"] == "owner"
    assert "org:manage" in body["memberships"][0]["permissions"]


def test_duplicate_email_rejected(client, make_user):
    user = make_user()
    response = client.post(
        "/api/v1/auth/register",
        json={
            "email": user.email,
            "password": "Sup3rSecret!x",
            "full_name": "Dup",
            "organization_name": "Dup Org",
        },
    )
    assert response.status_code == 409
    assert response.json()["error"]["code"] == "CONFLICT"


def test_weak_password_rejected(client):
    response = client.post(
        "/api/v1/auth/register",
        json={
            "email": "weak@example.com",
            "password": "alllowercase",
            "full_name": "Weak",
            "organization_name": "Weak Org",
        },
    )
    assert response.status_code == 422


def test_login_wrong_password(client, make_user):
    user = make_user()
    response = client.post(
        "/api/v1/auth/login", json={"email": user.email, "password": "WrongPass1x"}
    )
    assert response.status_code == 401
    assert response.json()["error"]["code"] == "UNAUTHORIZED"


def test_protected_route_requires_token(client):
    response = client.get("/api/v1/auth/me")
    assert response.status_code == 401


def test_refresh_rotation_and_reuse_detection(client, make_user):
    user = make_user()
    first = client.post("/api/v1/auth/refresh", json={"refresh_token": user.refresh_token})
    assert first.status_code == 200
    new_refresh = first.json()["refresh_token"]
    assert new_refresh != user.refresh_token

    # Reusing the rotated token must fail and revoke the family.
    reuse = client.post("/api/v1/auth/refresh", json={"refresh_token": user.refresh_token})
    assert reuse.status_code == 401

    # The newly issued token was part of the same family -> also revoked.
    family = client.post("/api/v1/auth/refresh", json={"refresh_token": new_refresh})
    assert family.status_code == 401


def test_logout_revokes_refresh(client, make_user):
    user = make_user()
    client.post("/api/v1/auth/logout", json={"refresh_token": user.refresh_token})
    response = client.post("/api/v1/auth/refresh", json={"refresh_token": user.refresh_token})
    assert response.status_code == 401


def test_password_reset_flow(client, make_user, db_session):
    user = make_user()
    response = client.post("/api/v1/auth/forgot-password", json={"email": user.email})
    assert response.status_code == 200
    # The endpoint never leaks the token; fetch it via the service layer as
    # the email provider would.
    from app.services.auth_service import request_password_reset

    token = request_password_reset(db_session, email=user.email)
    db_session.commit()
    assert token is not None
    reset = client.post(
        "/api/v1/auth/reset-password",
        json={"token": token, "new_password": "N3wSecret!pass"},
    )
    assert reset.status_code == 200
    login = client.post(
        "/api/v1/auth/login", json={"email": user.email, "password": "N3wSecret!pass"}
    )
    assert login.status_code == 200
