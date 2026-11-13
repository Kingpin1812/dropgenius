"""Pytest plugin: an isolated, migrated test database and per-test rollback sessions.

The test database is `<POSTGRES_DB>_test` — the dev database is never touched.
Unreachable Postgres -> tests skip locally, or fail when REQUIRE_SERVICES=1 (CI).
"""

import os
from collections.abc import Iterator
from pathlib import Path
from urllib.parse import urlsplit, urlunsplit

import psycopg
import pytest
from alembic import command
from alembic.config import Config
from psycopg import sql
from sqlalchemy import Engine, create_engine
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.services.readiness import to_libpq_url

BACKEND_DIR = Path(__file__).resolve().parents[1]


def services_unavailable(reason: str) -> None:
    """Skip locally; fail in CI (REQUIRE_SERVICES=1) so a broken service is never green."""
    if os.environ.get("REQUIRE_SERVICES") == "1":
        pytest.fail(f"{reason} (REQUIRE_SERVICES=1)")
    pytest.skip(reason)


def alembic_config(url: str) -> Config:
    cfg = Config(str(BACKEND_DIR / "alembic.ini"))
    cfg.set_main_option("script_location", str(BACKEND_DIR / "migrations"))
    cfg.set_main_option("sqlalchemy.url", url.replace("%", "%%"))  # ini interpolation
    return cfg


def _with_database(url: str, name: str) -> str:
    return urlunsplit(urlsplit(url)._replace(path=f"/{name}"))


@pytest.fixture(scope="session")
def test_database_url() -> str:
    base_url = Settings().database_url.get_secret_value()
    base_name = urlsplit(base_url).path.lstrip("/")
    test_name = f"{base_name}_test"
    maintenance = _with_database(to_libpq_url(base_url), "postgres")
    try:
        with psycopg.connect(maintenance, autocommit=True, connect_timeout=3) as conn:
            exists = conn.execute(
                "SELECT 1 FROM pg_database WHERE datname = %s", (test_name,)
            ).fetchone()
            if not exists:
                conn.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(test_name)))
    except psycopg.OperationalError:
        services_unavailable("postgres not reachable (docker compose services not running)")
    url = _with_database(base_url, test_name)
    # Rebuild the schema every run: tests must never depend on leftovers from an
    # earlier run or a manual session against the test database.
    cfg = alembic_config(url)
    command.downgrade(cfg, "base")
    command.upgrade(cfg, "head")
    return url


@pytest.fixture(scope="session")
def test_engine(test_database_url: str) -> Iterator[Engine]:
    engine = create_engine(test_database_url)
    yield engine
    engine.dispose()


@pytest.fixture
def db_session(test_engine: Engine) -> Iterator[Session]:
    """A session inside an outer transaction that is always rolled back.

    `create_savepoint` lets code under test call commit() freely: commits release
    savepoints, the outer transaction still discards everything after the test.
    """
    with test_engine.connect() as connection:
        transaction = connection.begin()
        session = Session(bind=connection, join_transaction_mode="create_savepoint")
        try:
            yield session
        finally:
            session.close()
            transaction.rollback()
