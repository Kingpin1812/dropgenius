"""Live readiness check against the docker compose services.

Run with: python -m pytest -m integration
Skipped (not failed) when the services are not running, unless REQUIRE_SERVICES=1
is set (CI sets it), in which case unreachable services are a test failure.
"""

import os
import socket
from urllib.parse import urlsplit

import pytest

from app.core.config import Settings
from app.services.readiness import (
    make_postgres_check,
    make_redis_check,
    run_checks,
    to_libpq_url,
)

pytestmark = pytest.mark.integration


def _port_open(url: str, default_port: int) -> bool:
    parts = urlsplit(url)
    try:
        with socket.create_connection(
            (parts.hostname or "localhost", parts.port or default_port), timeout=1
        ):
            return True
    except OSError:
        return False


async def test_ready_against_live_services() -> None:
    settings = Settings()  # reads the real repo-root .env
    db_url = settings.database_url.get_secret_value()
    if not (_port_open(to_libpq_url(db_url), 5432) and _port_open(settings.redis_url, 6379)):
        reason = "docker compose services not running"
        if os.environ.get("REQUIRE_SERVICES") == "1":
            pytest.fail(f"{reason} (REQUIRE_SERVICES=1)")
        pytest.skip(reason)

    result = await run_checks(
        {"postgres": make_postgres_check(db_url), "redis": make_redis_check(settings.redis_url)}
    )
    assert result == {"postgres": "ok", "redis": "ok"}
