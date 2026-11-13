import pytest
from sqlalchemy import text
from sqlalchemy.orm import Session

pytestmark = pytest.mark.integration


def test_db_session_executes(db_session: Session) -> None:
    assert db_session.execute(text("SELECT 1")).scalar_one() == 1


def test_db_session_is_test_database(db_session: Session) -> None:
    name = db_session.execute(text("SELECT current_database()")).scalar_one()
    assert name.endswith("_test")


def test_alembic_version_table_exists(db_session: Session) -> None:
    result = db_session.execute(text("SELECT to_regclass('alembic_version')")).scalar_one()
    assert result == "alembic_version"
