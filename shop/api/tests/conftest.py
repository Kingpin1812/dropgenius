"""Test database `<db_name>_test` (never the dev database): created and rebuilt each run;
each test runs in a transaction that is rolled back. Postgres down -> integration tests skip
locally, or fail when REQUIRE_SERVICES=1."""

import os
from collections.abc import Iterator
from pathlib import Path
from urllib.parse import urlsplit, urlunsplit

import psycopg
import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from psycopg import sql
from sqlalchemy import Engine, create_engine
from sqlalchemy.orm import Session

from dropshop.config import Settings
from dropshop.deps import get_db
from dropshop.main import create_app

API_DIR = Path(__file__).resolve().parents[1]


def services_unavailable(reason: str) -> None:
    if os.environ.get("REQUIRE_SERVICES") == "1":
        pytest.fail(f"{reason} (REQUIRE_SERVICES=1)")
    pytest.skip(reason)


def libpq(url: str) -> str:
    return url.replace("postgresql+psycopg://", "postgresql://", 1)


def with_database(url: str, name: str) -> str:
    return urlunsplit(urlsplit(url)._replace(path=f"/{name}"))


@pytest.fixture(scope="session")
def test_settings() -> Settings:
    base = Settings()
    return base.model_copy(update={"db_name": f"{base.db_name}_test", "env": "test"})


@pytest.fixture(scope="session")
def test_database_url(test_settings: Settings) -> str:
    url = test_settings.database_url
    assert url.endswith("_test"), "tests must never touch the dev database"
    try:
        maintenance = with_database(libpq(url), "postgres")
        with psycopg.connect(maintenance, autocommit=True, connect_timeout=3) as conn:
            exists = conn.execute(
                "SELECT 1 FROM pg_database WHERE datname = %s", (test_settings.db_name,)
            ).fetchone()
            if not exists:
                conn.execute(
                    sql.SQL("CREATE DATABASE {}").format(sql.Identifier(test_settings.db_name))
                )
    except psycopg.OperationalError:
        services_unavailable("postgres not reachable (docker compose services not running)")
    cfg = Config(str(API_DIR / "alembic.ini"))
    cfg.set_main_option("script_location", str(API_DIR / "migrations"))
    cfg.set_main_option("sqlalchemy.url", url.replace("%", "%%"))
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
    with test_engine.connect() as connection:
        transaction = connection.begin()
        session = Session(bind=connection, join_transaction_mode="create_savepoint")
        try:
            yield session
        finally:
            session.close()
            transaction.rollback()


@pytest.fixture
def client(test_settings: Settings, db_session: Session) -> TestClient:
    app = create_app(test_settings)
    app.dependency_overrides[get_db] = lambda: db_session
    return TestClient(app)
