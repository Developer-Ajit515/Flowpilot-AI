import os
import tempfile
import uuid

import pytest
from fastapi.testclient import TestClient

# Environment must be configured before the app modules read Settings.
_TMP = tempfile.mkdtemp(prefix="flowpilot-test-")
os.environ.update(
    {
        "ENVIRONMENT": "test",
        "DATABASE_URL": f"sqlite:///{_TMP}/test.db",
        "TASK_QUEUE_MODE": "eager",
        "RATE_LIMIT_ENABLED": "false",
        "JWT_SECRET": "test-secret-not-for-production",
        "STORAGE_BACKEND": "local",
        "STORAGE_LOCAL_PATH": f"{_TMP}/storage",
        "ML_MODEL_DIR": f"{_TMP}/ml_models",
        "LLM_PROVIDER": "test",
        "LLM_API_KEY": "",
    }
)

from app.core.config import get_settings  # noqa: E402

get_settings.cache_clear()

from app.ai.embeddings import set_embedder_override  # noqa: E402
from app.ai.provider import set_provider_override  # noqa: E402
from app.db.base import Base  # noqa: E402
from app.db.session import get_engine, reset_engine  # noqa: E402
from app.workers.queue import set_test_sync  # noqa: E402
from tests.fakes import HashingEmbedder, ScriptedLLM  # noqa: E402


@pytest.fixture(scope="session")
def app_instance():
    reset_engine()
    import app.models  # noqa: F401

    Base.metadata.create_all(get_engine())
    set_test_sync(True)
    from app.main import create_app

    return create_app()


@pytest.fixture()
def fake_llm():
    llm = ScriptedLLM()
    set_provider_override(llm)
    yield llm
    set_provider_override(None)


@pytest.fixture(autouse=True)
def fake_embedder():
    embedder = HashingEmbedder()
    set_embedder_override(embedder)
    yield embedder
    set_embedder_override(None)


@pytest.fixture()
def client(app_instance):
    with TestClient(app_instance) as test_client:
        yield test_client


@pytest.fixture()
def db_session(app_instance):
    from app.db.session import get_session_factory

    session = get_session_factory()()
    yield session
    session.close()


class UserContext:
    """A registered user with helpers for authenticated requests."""

    def __init__(self, client: TestClient, email: str, password: str):
        self.client = client
        self.email = email
        self.password = password
        self.access_token: str = ""
        self.refresh_token: str = ""
        self.org_id: str = ""
        self.user_id: str = ""

    @property
    def headers(self) -> dict:
        return {
            "Authorization": f"Bearer {self.access_token}",
            "X-Organization-Id": self.org_id,
        }

    def get(self, path: str, **kwargs):
        return self.client.get(path, headers=self.headers, **kwargs)

    def post(self, path: str, **kwargs):
        return self.client.post(path, headers=self.headers, **kwargs)

    def patch(self, path: str, **kwargs):
        return self.client.patch(path, headers=self.headers, **kwargs)

    def delete(self, path: str, **kwargs):
        return self.client.delete(path, headers=self.headers, **kwargs)


@pytest.fixture()
def make_user(client):
    def _make(org_name: str | None = None) -> UserContext:
        email = f"user-{uuid.uuid4().hex[:10]}@example.com"
        password = "Sup3rSecret!x"
        response = client.post(
            "/api/v1/auth/register",
            json={
                "email": email,
                "password": password,
                "full_name": "Test User",
                "organization_name": org_name or f"Org {uuid.uuid4().hex[:6]}",
            },
        )
        assert response.status_code == 201, response.text
        tokens = response.json()
        ctx = UserContext(client, email, password)
        ctx.access_token = tokens["access_token"]
        ctx.refresh_token = tokens["refresh_token"]
        me = client.get(
            "/api/v1/auth/me", headers={"Authorization": f"Bearer {ctx.access_token}"}
        ).json()
        ctx.org_id = me["memberships"][0]["organization_id"]
        ctx.user_id = me["user"]["id"]
        return ctx

    return _make


@pytest.fixture()
def make_member(client):
    """Invite an extra member with a given role into an owner's org."""

    def _make(owner: UserContext, role: str, client_id: str | None = None) -> UserContext:
        email = f"member-{uuid.uuid4().hex[:10]}@example.com"
        password = "Sup3rSecret!x"
        response = owner.post(
            "/api/v1/organization/members",
            json={
                "email": email,
                "full_name": f"{role.title()} Member",
                "role": role,
                "password": password,
                "client_id": client_id,
            },
        )
        assert response.status_code == 201, response.text
        login = client.post("/api/v1/auth/login", json={"email": email, "password": password})
        assert login.status_code == 200, login.text
        ctx = UserContext(client, email, password)
        ctx.access_token = login.json()["access_token"]
        ctx.refresh_token = login.json()["refresh_token"]
        ctx.org_id = owner.org_id
        me = client.get(
            "/api/v1/auth/me", headers={"Authorization": f"Bearer {ctx.access_token}"}
        ).json()
        ctx.user_id = me["user"]["id"]
        return ctx

    return _make
