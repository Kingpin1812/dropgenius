import asyncio
import time
from collections.abc import Callable

import pytest
from fastapi.testclient import TestClient

from app.services.readiness import (
    DependencyCheck,
    get_readiness_checks,
    run_checks,
    to_libpq_url,
)


async def ok() -> None:
    return None


async def boom() -> None:
    raise ConnectionError("postgresql://dropgenius:SECRETPW@db")


async def slow() -> None:
    await asyncio.sleep(10)


ClientWith = Callable[[dict[str, DependencyCheck]], TestClient]


@pytest.fixture
def client_with(client: TestClient) -> ClientWith:
    def _make(checks: dict[str, DependencyCheck]) -> TestClient:
        client.app.dependency_overrides[get_readiness_checks] = lambda: checks  # type: ignore[attr-defined]
        return client

    return _make


def test_to_libpq_url_strips_driver() -> None:
    assert to_libpq_url("postgresql+psycopg://u:p@h:5432/d") == "postgresql://u:p@h:5432/d"
    assert to_libpq_url("postgresql://u:p@h/d") == "postgresql://u:p@h/d"


def test_ready_all_ok(client_with: ClientWith) -> None:
    r = client_with({"postgres": ok, "redis": ok}).get("/ready")
    assert r.status_code == 200
    assert r.json() == {"status": "ready", "checks": {"postgres": "ok", "redis": "ok"}}


def test_ready_reports_exception_as_error(client_with: ClientWith) -> None:
    r = client_with({"postgres": boom, "redis": ok}).get("/ready")
    assert r.status_code == 503
    assert r.json()["status"] == "not_ready"
    assert r.json()["checks"] == {"postgres": "error: ConnectionError", "redis": "ok"}


def test_ready_does_not_leak_exception_message(client_with: ClientWith) -> None:
    r = client_with({"postgres": boom}).get("/ready")
    assert "SECRETPW" not in r.text


async def test_ready_times_out_slow_check() -> None:
    start = time.monotonic()
    result = await run_checks({"redis": slow}, timeout_s=0.1)
    assert result == {"redis": "timeout"}
    assert time.monotonic() - start < 1.0
