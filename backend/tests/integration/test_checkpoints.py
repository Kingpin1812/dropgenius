"""Regression: LangGraph's one-time checkpoint setup used to run inside the first workflow
request. Its CREATE INDEX CONCURRENTLY waits for every open transaction, including that
request's own (the session that loaded the user), so on a fresh database the request hung
forever. Found by the Phase 6 live check."""

import threading
import uuid
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from typing import Any

import psycopg
import pytest

from app.workflows.runner import Checkpoints, CheckpointsUnavailable, _conninfo

pytestmark = pytest.mark.integration

LANGGRAPH_TABLES = ("checkpoint_writes", "checkpoint_blobs", "checkpoints", "checkpoint_migrations")
WAIT = 15  # seconds; the bug waited forever


@pytest.fixture
def fresh_db(test_database_url: str) -> Iterator[str]:
    """The test database as it is before LangGraph's tables exist."""
    with psycopg.connect(_conninfo(test_database_url), autocommit=True) as conn:
        for table in LANGGRAPH_TABLES:
            conn.execute(f"DROP TABLE IF EXISTS {table}")
    yield test_database_url
    restore = Checkpoints(test_database_url)  # leave the tables for the other tests
    restore.setup()
    restore.close()


@contextmanager
def request_transaction(database_url: str) -> Iterator[None]:
    """What a request holds once it has loaded the user: a transaction left open after a
    parameterized read (as SQLAlchemy sends it). That keeps a snapshot (`backend_xmin`)
    until the transaction ends (a plain `SELECT 1` does not), and CREATE INDEX
    CONCURRENTLY waits for every such snapshot."""
    with psycopg.connect(_conninfo(database_url)) as conn:
        conn.execute("SELECT count(*) FROM users WHERE id <> %s", (uuid.uuid4(),))
        try:
            yield
        finally:
            conn.rollback()


def finishes(fn: Callable[[], Any]) -> Any:
    """Run fn, failing (not hanging) if it is still waiting after WAIT seconds."""
    outcome: dict[str, Any] = {}

    def target() -> None:
        try:
            outcome["value"] = fn()
        except BaseException as exc:  # re-raised below, in the test's thread
            outcome["error"] = exc

    worker = threading.Thread(target=target, daemon=True)
    worker.start()
    worker.join(WAIT)
    assert not worker.is_alive(), f"still waiting after {WAIT}s: blocked by the open transaction"
    if "error" in outcome:
        raise outcome["error"]
    return outcome.get("value")


def table_exists(database_url: str, table: str) -> bool:
    with psycopg.connect(_conninfo(database_url), autocommit=True) as conn:
        row = conn.execute("SELECT to_regclass(%s) IS NOT NULL", (table,)).fetchone()
    return bool(row and row[0])


def test_first_use_inside_a_request_refuses_instead_of_hanging(fresh_db: str) -> None:
    checkpoints = Checkpoints(fresh_db)
    try:
        with request_transaction(fresh_db), pytest.raises(CheckpointsUnavailable):
            finishes(checkpoints.saver)
        assert not table_exists(fresh_db, "checkpoints")  # a request never changes the schema
    finally:
        checkpoints.close()


def test_setup_at_startup_then_use_inside_a_request(fresh_db: str) -> None:
    checkpoints = Checkpoints(fresh_db)
    try:
        checkpoints.setup()  # what the backend does at startup, before serving requests
        assert table_exists(fresh_db, "checkpoints")
        with request_transaction(fresh_db):
            assert finishes(checkpoints.saver) is not None
    finally:
        checkpoints.close()


def test_a_database_set_up_earlier_is_used_without_setup(test_database_url: str) -> None:
    """Another process (an earlier start) already created the tables."""
    earlier = Checkpoints(test_database_url)
    earlier.setup()
    earlier.close()
    checkpoints = Checkpoints(test_database_url)
    try:
        with request_transaction(test_database_url):
            assert finishes(checkpoints.saver) is not None
    finally:
        checkpoints.close()


def test_unreachable_database_at_startup_fails_fast() -> None:
    checkpoints = Checkpoints("postgresql+psycopg://nobody:x@127.0.0.1:1/none")
    with pytest.raises(psycopg.OperationalError):
        finishes(checkpoints.setup)
    with pytest.raises(CheckpointsUnavailable):
        finishes(checkpoints.saver)


def test_the_api_answers_503_instead_of_hanging() -> None:
    from types import SimpleNamespace

    from fastapi import HTTPException

    from app.api.deps import get_checkpointer

    class NotSetUp:
        def saver(self) -> Any:
            raise CheckpointsUnavailable("Workflows are unavailable: restart the backend.")

    request: Any = SimpleNamespace(
        app=SimpleNamespace(state=SimpleNamespace(checkpoints=NotSetUp()))
    )
    with pytest.raises(HTTPException) as refused:
        get_checkpointer(request)
    assert refused.value.status_code == 503
    assert "restart the backend" in str(refused.value.detail)
