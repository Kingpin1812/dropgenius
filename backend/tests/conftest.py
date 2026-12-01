import os

# Tests never send traces: real environment variables override `.env`, so blank keys
# here switch Langfuse off even when the developer's `.env` holds real keys.
# This must run before any `app` import (app.main builds an app at import time).
os.environ["LANGFUSE_PUBLIC_KEY"] = ""
os.environ["LANGFUSE_SECRET_KEY"] = ""
os.environ["OTEL_EXPORT_ENABLED"] = "false"  # spans stay in memory (Phase 8)
os.environ["TELEGRAM_BOT_TOKEN"] = ""  # the Observer never notifies from tests
os.environ["TELEGRAM_CHAT_ID"] = ""
os.environ["CACHE_ENABLED"] = "false"  # tests never share cached answers (Phase 10)

import uuid  # noqa: E402
from collections.abc import Callable  # noqa: E402

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy.orm import Session  # noqa: E402

from app.api.deps import get_db  # noqa: E402
from app.core.config import Settings  # noqa: E402
from app.core.security import Role, hash_password  # noqa: E402
from app.main import create_app  # noqa: E402
from app.models import User  # noqa: E402

pytest_plugins = ["tests.db_fixtures"]

DEFAULT_PASSWORD = "correct horse battery"  # noqa: S105 - test fixture value


@pytest.fixture
def test_settings() -> Settings:
    return Settings(_env_file=None, app_env="test")


@pytest.fixture
def client(test_settings: Settings) -> TestClient:
    return TestClient(create_app(test_settings))


@pytest.fixture
def api_client(db_session: Session) -> TestClient:
    """App wired to the per-test rollback session and an in-memory login limiter."""
    app = create_app(Settings(_env_file=None, app_env="test", rate_limit_backend="memory"))
    app.dependency_overrides[get_db] = lambda: db_session
    return TestClient(app)


MakeUser = Callable[..., User]


@pytest.fixture
def make_user(db_session: Session) -> MakeUser:
    def _make(
        role: Role = "admin",
        email: str | None = None,
        password: str = DEFAULT_PASSWORD,
        is_active: bool = True,
    ) -> User:
        user = User(
            email=email or f"user-{uuid.uuid4().hex[:8]}@example.com",
            password_hash=hash_password(password),
            role=role,
            is_active=is_active,
        )
        db_session.add(user)
        db_session.flush()
        return user

    return _make


Login = Callable[..., dict[str, str]]


@pytest.fixture
def login(api_client: TestClient) -> Login:
    def _login(email: str, password: str = DEFAULT_PASSWORD) -> dict[str, str]:
        r = api_client.post("/api/v1/auth/login", json={"email": email, "password": password})
        assert r.status_code == 200, r.text
        return {"Authorization": f"Bearer {r.json()['access_token']}"}

    return _login
