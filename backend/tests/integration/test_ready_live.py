"""Live readiness check against the docker compose services.

Run with: python -m pytest -m integration
Skipped (not failed) when the services are not running.
"""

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
        pytest.skip("docker compose services not running")

    result = await run_checks(
        {"postgres": make_postgres_check(db_url), "redis": make_redis_check(settings.redis_url)}
    )
    assert result == {"postgres": "ok", "redis": "ok"}
