import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.cli import run_create_admin
from app.models import AuditEvent, User
from tests.conftest import Login, MakeUser

pytestmark = pytest.mark.integration

USERS = "/api/v1/users"
PW = "a-long-password"


def test_admin_creates_and_lists_user(
    api_client: TestClient, make_user: MakeUser, login: Login
) -> None:
    make_user(email="admin@example.com")
    h = login("admin@example.com")
    r = api_client.post(
        USERS, headers=h, json={"email": "New@Example.com", "password": PW, "role": "viewer"}
    )
    assert r.status_code == 201
    assert r.json()["email"] == "new@example.com"
    assert r.json()["role"] == "viewer"
    assert "password" not in r.text
    listed = api_client.get(USERS, headers=h).json()
    assert "new@example.com" in [u["email"] for u in listed]


def test_created_user_can_log_in(api_client: TestClient, make_user: MakeUser, login: Login) -> None:
    make_user(email="admin@example.com")
    h = login("admin@example.com")
    api_client.post(
        USERS, headers=h, json={"email": "v@example.com", "password": PW, "role": "viewer"}
    )
    assert login("v@example.com", PW)["Authorization"].startswith("Bearer ")


def test_duplicate_email_conflict_case_insensitive(
    api_client: TestClient, make_user: MakeUser, login: Login
) -> None:
    make_user(email="admin@example.com")
    h = login("admin@example.com")
    r = api_client.post(
        USERS, headers=h, json={"email": " ADMIN@example.com ", "password": PW, "role": "viewer"}
    )
    assert r.status_code == 409
    assert r.json() == {"detail": "A user with this email already exists"}


def test_non_admin_cannot_create_or_list_users(
    api_client: TestClient, make_user: MakeUser, login: Login
) -> None:
    for role in ("operator", "viewer"):
        make_user(role=role, email=f"{role}@example.com")
        h = login(f"{role}@example.com")
        r = api_client.post(
            USERS, headers=h, json={"email": "x@example.com", "password": PW, "role": "admin"}
        )
        assert r.status_code == 403
        assert api_client.get(USERS, headers=h).status_code == 403


def test_users_require_auth(api_client: TestClient) -> None:
    assert api_client.get(USERS).status_code == 401


def test_create_user_rejects_bad_input(
    api_client: TestClient, make_user: MakeUser, login: Login
) -> None:
    make_user(email="admin@example.com")
    h = login("admin@example.com")
    bad = [
        {"email": "nope", "password": PW, "role": "viewer"},
        {"email": "a@example.com", "password": "short", "role": "viewer"},
        {"email": "a@example.com", "password": "x" * 129, "role": "viewer"},
        {"email": "a@example.com", "password": PW, "role": "superuser"},
        {"email": "a@example.com", "password": PW, "role": "viewer", "is_active": False},
    ]
    assert [api_client.post(USERS, headers=h, json=b).status_code for b in bad] == [422] * 5


def test_user_created_is_audited(
    api_client: TestClient, make_user: MakeUser, login: Login, db_session: Session
) -> None:
    admin = make_user(email="admin@example.com")
    h = login("admin@example.com")
    api_client.post(
        USERS, headers=h, json={"email": "n@example.com", "password": PW, "role": "viewer"}
    )
    ev = db_session.scalars(select(AuditEvent).where(AuditEvent.action == "user.created")).one()
    assert ev.actor_user_id == admin.id
    assert ev.details == {"email": "n@example.com", "role": "viewer"}


def test_cli_create_admin(db_session: Session) -> None:
    assert run_create_admin(db_session, "Boss@Example.com", PW, PW) == 0
    assert run_create_admin(db_session, "boss@example.com", PW, PW) == 1
    assert run_create_admin(db_session, "b2@example.com", PW, "different-pass!") == 2
    assert run_create_admin(db_session, "b3@example.com", "short", "short") == 2
    assert run_create_admin(db_session, "not-an-email", PW, PW) == 2
    boss = db_session.scalars(select(User).where(User.email == "boss@example.com")).one()
    assert boss.role == "admin"
