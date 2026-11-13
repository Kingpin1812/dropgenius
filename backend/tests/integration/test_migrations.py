import pytest
from alembic import command
from sqlalchemy import inspect
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models import Supplier, User
from tests.db_fixtures import alembic_config

pytestmark = pytest.mark.integration


def test_core_tables_exist(db_session: Session) -> None:
    names = set(inspect(db_session.connection()).get_table_names())
    assert {"users", "auth_sessions", "audit_events", "products", "suppliers"} <= names


def test_user_role_check_constraint(db_session: Session) -> None:
    db_session.add(User(email="x@example.com", password_hash="h", role="superuser"))
    with pytest.raises(IntegrityError):
        db_session.flush()


def test_user_email_unique(db_session: Session) -> None:
    db_session.add_all(
        [
            User(email="a@example.com", password_hash="h", role="viewer"),
            User(email="a@example.com", password_hash="h", role="viewer"),
        ]
    )
    with pytest.raises(IntegrityError):
        db_session.flush()


def test_supplier_defaults_unverified(db_session: Session) -> None:
    s = Supplier(name="Acme")
    db_session.add(s)
    db_session.flush()
    db_session.refresh(s)
    assert s.verification_status == "unverified"
    assert s.created_at.tzinfo is not None


def test_migration_downgrade_and_upgrade_roundtrip(test_database_url: str) -> None:
    cfg = alembic_config(test_database_url)
    command.downgrade(cfg, "base")
    command.upgrade(cfg, "head")
