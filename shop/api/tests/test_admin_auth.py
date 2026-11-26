from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from dropshop.cli import run_create_admin
from dropshop.models import Admin, AdminSession
from dropshop.security import hash_token
from dropshop.services.auth import create_admin

pytestmark = pytest.mark.integration

EMAIL, PASSWORD = "owner@example.com", "correct horse battery"


@pytest.fixture
def admin(db_session: Session) -> Admin:
    return create_admin(db_session, EMAIL, PASSWORD)


def login(client: TestClient, email: str = EMAIL, password: str = PASSWORD) -> object:
    return client.post("/api/v1/admin/login", json={"email": email, "password": password})


def bearer(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def test_login_me_logout(client: TestClient, admin: Admin) -> None:
    r = login(client)
    assert r.status_code == 200, r.text  # type: ignore[attr-defined]
    token = r.json()["token"]  # type: ignore[attr-defined]
    assert client.get("/api/v1/admin/me", headers=bearer(token)).json() == {"email": EMAIL}
    assert client.post("/api/v1/admin/logout", headers=bearer(token)).status_code == 204
    assert client.get("/api/v1/admin/me", headers=bearer(token)).status_code == 401


def test_email_is_case_insensitive(client: TestClient, admin: Admin) -> None:
    assert login(client, email="Owner@Example.COM").status_code == 200  # type: ignore[attr-defined]


def test_wrong_password_and_unknown_email_look_the_same(client: TestClient, admin: Admin) -> None:
    wrong = login(client, password="not the password")
    unknown = login(client, email="nobody@example.com")
    for r in (wrong, unknown):
        assert r.status_code == 401  # type: ignore[attr-defined]
        assert r.json() == {"detail": "Wrong email or password"}  # type: ignore[attr-defined]


def test_session_expires(client: TestClient, admin: Admin, db_session: Session) -> None:
    token = login(client).json()["token"]  # type: ignore[attr-defined]
    session = db_session.scalars(select(AdminSession)).one()
    session.expires_at = datetime.now(UTC) - timedelta(seconds=1)
    db_session.flush()
    assert client.get("/api/v1/admin/me", headers=bearer(token)).status_code == 401


def test_missing_or_bad_token_is_401(client: TestClient) -> None:
    r = client.get("/api/v1/admin/me")
    assert (r.status_code, r.headers.get("www-authenticate")) == (401, "Bearer")
    assert client.get("/api/v1/admin/me", headers=bearer("nonsense")).status_code == 401


def test_login_rate_limited_after_10(client: TestClient, admin: Admin) -> None:
    for _ in range(10):
        assert login(client, password="wrong password").status_code == 401  # type: ignore[attr-defined]
    r = login(client)  # even the right password waits now
    assert r.status_code == 429  # type: ignore[attr-defined]
    assert r.json() == {"detail": "Too many attempts. Wait 15 minutes."}  # type: ignore[attr-defined]


def test_only_hash_is_stored(client: TestClient, admin: Admin, db_session: Session) -> None:
    token = login(client).json()["token"]  # type: ignore[attr-defined]
    stored = db_session.scalars(select(AdminSession.token_hash)).one()
    assert stored != token and stored == hash_token(token)
    assert db_session.scalars(select(Admin.password_hash)).one() != PASSWORD


def test_create_admin_command(db_session: Session) -> None:
    assert run_create_admin(db_session, "new@example.com", "short", "short") == 1
    assert run_create_admin(db_session, "new@example.com", "long enough 123", "different 1234") == 1
    assert (
        run_create_admin(db_session, "new@example.com", "long enough 123", "long enough 123") == 0
    )
    assert (
        run_create_admin(db_session, "NEW@example.com", "long enough 123", "long enough 123") == 1
    )
    assert db_session.scalars(select(Admin.email)).all() == ["new@example.com"]
