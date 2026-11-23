import json
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import timedelta
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from app.api.deps import get_rate_limiter
from app.core.security import DUMMY_PASSWORD_HASH
from app.models import AuditEvent, AuthSession
from app.services import auth as auth_service
from app.services.rate_limit import RateLimiterUnavailable
from tests.conftest import Login, MakeUser

pytestmark = pytest.mark.integration

LOGIN = "/api/v1/auth/login"
GOOD = "correct horse battery"
BAD = "wrong password!!"


def test_login_me_logout_flow(api_client: TestClient, make_user: MakeUser, login: Login) -> None:
    u = make_user(role="operator", email="op@example.com")
    h = login("op@example.com")
    me = api_client.get("/api/v1/auth/me", headers=h)
    assert me.status_code == 200
    assert me.json() == {
        "id": str(u.id),
        "email": "op@example.com",
        "role": "operator",
        "is_active": True,
    }


def test_login_response_has_no_secrets(api_client: TestClient, make_user: MakeUser) -> None:
    make_user(email="a@example.com")
    r = api_client.post(LOGIN, json={"email": "a@example.com", "password": GOOD})
    assert r.status_code == 200
    assert "password" not in r.text
    assert "argon2" not in r.text
    assert r.json()["token_type"] == "bearer"


def test_unknown_email_and_wrong_password_look_identical(
    api_client: TestClient, make_user: MakeUser
) -> None:
    make_user(email="real@example.com")
    a = api_client.post(LOGIN, json={"email": "real@example.com", "password": BAD})
    b = api_client.post(LOGIN, json={"email": "ghost@example.com", "password": BAD})
    assert a.status_code == b.status_code == 401
    assert a.json() == b.json() == {"detail": "Invalid email or password"}


def test_unknown_email_still_runs_password_hash(
    api_client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    calls: list[str] = []
    real = auth_service.verify_password

    def spy(password: str, password_hash: str) -> bool:
        calls.append(password_hash)
        return real(password, password_hash)

    monkeypatch.setattr(auth_service, "verify_password", spy)
    api_client.post(LOGIN, json={"email": "ghost@example.com", "password": "whatever123456"})
    assert calls == [DUMMY_PASSWORD_HASH]


def test_login_email_is_case_insensitive(make_user: MakeUser, login: Login) -> None:
    make_user(email="admin@example.com")
    assert login(" Admin@Example.COM ")["Authorization"].startswith("Bearer ")


def test_me_requires_auth(api_client: TestClient) -> None:
    r = api_client.get("/api/v1/auth/me")
    assert r.status_code == 401
    assert r.headers["WWW-Authenticate"] == "Bearer"


def test_garbage_token_rejected(api_client: TestClient) -> None:
    r = api_client.get("/api/v1/auth/me", headers={"Authorization": "Bearer not-a-real-token"})
    assert r.status_code == 401


def test_logout_revokes_token(api_client: TestClient, make_user: MakeUser, login: Login) -> None:
    make_user(email="a@example.com")
    h = login("a@example.com")
    assert api_client.post("/api/v1/auth/logout", headers=h).status_code == 204
    assert api_client.get("/api/v1/auth/me", headers=h).status_code == 401


def test_expired_token_rejected(
    api_client: TestClient, make_user: MakeUser, login: Login, db_session: Session
) -> None:
    make_user(email="a@example.com")
    h = login("a@example.com")
    db_session.execute(update(AuthSession).values(expires_at=func.now() - timedelta(seconds=1)))
    assert api_client.get("/api/v1/auth/me", headers=h).status_code == 401


def test_inactive_user_token_rejected(
    api_client: TestClient, make_user: MakeUser, login: Login, db_session: Session
) -> None:
    u = make_user(email="a@example.com")
    h = login("a@example.com")
    u.is_active = False
    db_session.flush()
    assert api_client.get("/api/v1/auth/me", headers=h).status_code == 401


def test_inactive_user_cannot_login(api_client: TestClient, make_user: MakeUser) -> None:
    make_user(email="a@example.com", is_active=False)
    r = api_client.post(LOGIN, json={"email": "a@example.com", "password": GOOD})
    assert r.status_code == 401


def test_login_rate_limited_after_five_failures(
    api_client: TestClient, make_user: MakeUser
) -> None:
    make_user(email="a@example.com")
    for _ in range(5):
        r = api_client.post(LOGIN, json={"email": "a@example.com", "password": BAD})
        assert r.status_code == 401
    r = api_client.post(LOGIN, json={"email": "A@example.com", "password": GOOD})
    assert r.status_code == 429
    assert r.headers["Retry-After"] == "900"


def test_login_fails_closed_when_limiter_unavailable(
    api_client: TestClient, make_user: MakeUser
) -> None:
    class Down:
        def hit(self, key: str) -> int:
            raise RateLimiterUnavailable()

        def reset(self, key: str) -> None:
            raise RateLimiterUnavailable()

    api_client.app.dependency_overrides[get_rate_limiter] = lambda: Down()  # type: ignore[attr-defined]
    make_user(email="a@example.com")
    r = api_client.post(LOGIN, json={"email": "a@example.com", "password": GOOD})
    assert r.status_code == 503
    assert "access_token" not in r.text


def test_login_audit_events_recorded(
    api_client: TestClient, make_user: MakeUser, db_session: Session
) -> None:
    make_user(email="a@example.com")
    api_client.post(
        LOGIN, json={"email": "a@example.com", "password": BAD}, headers={"X-Request-ID": "req-1"}
    )
    api_client.post(LOGIN, json={"email": "a@example.com", "password": GOOD})
    # now() is fixed inside the test transaction, so break created_at ties by action.
    events = db_session.scalars(
        select(AuditEvent).order_by(AuditEvent.created_at, AuditEvent.action)
    ).all()
    assert [e.action for e in events] == ["auth.login_failed", "auth.login_succeeded"]
    assert events[0].request_id == "req-1"
    assert all("password" not in json.dumps(e.details) for e in events)


def test_login_rejects_oversized_password(api_client: TestClient) -> None:
    r = api_client.post(LOGIN, json={"email": "a@example.com", "password": "x" * 129})
    assert r.status_code == 422


def test_validation_errors_do_not_echo_input(api_client: TestClient) -> None:
    # A password typed into the email field must not come back in the 422 body.
    r = api_client.post(LOGIN, json={"email": "MySecretPass123", "password": "x" * 129})
    assert r.status_code == 422
    assert "MySecretPass123" not in r.text
    assert "x" * 129 not in r.text
    errors = r.json()["detail"]
    assert {tuple(e["loc"]) for e in errors} == {("body", "email"), ("body", "password")}
    assert all(set(e) <= {"type", "loc", "msg"} for e in errors)


def test_rate_limited_attempts_audited_once_per_window(
    api_client: TestClient, make_user: MakeUser, db_session: Session
) -> None:
    make_user(email="a@example.com")
    for _ in range(9):  # 5 failures, then 4 blocked attempts
        api_client.post(LOGIN, json={"email": "a@example.com", "password": BAD})
    actions = db_session.scalars(select(AuditEvent.action)).all()
    assert actions.count("auth.login_rate_limited") == 1


# --- security hardening S2/S3 -------------------------------------------------------


def test_login_per_ip_limit_across_emails(api_client: TestClient, make_user: MakeUser) -> None:
    # Rotating made-up emails must not get unlimited password checks from one address.
    make_user(email="real@example.com")
    for i in range(20):
        r = api_client.post(LOGIN, json={"email": f"ghost{i}@example.com", "password": BAD})
        assert r.status_code == 401
    r = api_client.post(LOGIN, json={"email": "real@example.com", "password": GOOD})
    assert r.status_code == 429


def test_failed_login_for_unknown_email_does_not_store_email(
    api_client: TestClient, make_user: MakeUser, db_session: Session
) -> None:
    make_user(email="real@example.com")
    api_client.post(LOGIN, json={"email": "attacker-text@example.com", "password": BAD})
    api_client.post(LOGIN, json={"email": "real@example.com", "password": BAD})
    events = db_session.scalars(
        select(AuditEvent).where(AuditEvent.action == "auth.login_failed")
    ).all()
    dumped = json.dumps([e.details for e in events])
    assert "attacker-text" not in dumped
    assert {"account": "unknown"} in [e.details for e in events]
    assert "real@example.com" in dumped  # a real account's failures stay traceable


def test_login_busy_returns_503(
    api_client: TestClient, make_user: MakeUser, monkeypatch: pytest.MonkeyPatch
) -> None:
    @contextmanager
    def busy_slot() -> Iterator[None]:
        raise auth_service.LoginBusy
        yield

    monkeypatch.setattr(auth_service, "password_slot", busy_slot)
    make_user(email="a@example.com")
    r = api_client.post(LOGIN, json={"email": "a@example.com", "password": GOOD})
    assert r.status_code == 503
    assert r.json() == {"detail": "Login temporarily busy. Try again shortly."}


def test_rate_limited_unknown_email_is_not_stored(
    api_client: TestClient, db_session: Session
) -> None:
    # Review finding: the "rate limited" audit row still stored attacker-chosen text.
    for _ in range(6):
        api_client.post(LOGIN, json={"email": "made-up-text@example.com", "password": BAD})
    events = db_session.scalars(select(AuditEvent)).all()
    assert "auth.login_rate_limited" in [e.action for e in events]
    assert "made-up-text" not in json.dumps([e.details for e in events])


def test_waiting_login_holds_no_database_query(
    api_client: TestClient, db_session: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    # Review finding: a login waiting for a password-check slot held a pooled DB
    # connection. The slot must be taken before the user lookup.
    from sqlalchemy import event

    statements: list[str] = []

    def record(state: Any) -> None:
        statements.append(str(state.statement))

    @contextmanager
    def busy_slot() -> Iterator[None]:
        raise auth_service.LoginBusy
        yield

    monkeypatch.setattr(auth_service, "password_slot", busy_slot)
    event.listen(db_session, "do_orm_execute", record)
    try:
        r = api_client.post(LOGIN, json={"email": "a@example.com", "password": GOOD})
    finally:
        event.remove(db_session, "do_orm_execute", record)
    assert r.status_code == 503
    assert statements == []
