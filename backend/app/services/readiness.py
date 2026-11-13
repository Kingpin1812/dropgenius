"""Dependency readiness checks for the /ready endpoint.

Each check is an async callable that raises on failure. `run_checks` turns
results into short status strings. Exception *messages* are never returned:
they can contain connection strings with passwords.
"""

import asyncio
from collections.abc import Awaitable, Callable

import psycopg
import redis.asyncio as aioredis
from fastapi import Request

DependencyCheck = Callable[[], Awaitable[None]]

DEFAULT_TIMEOUT_S = 2.0


def to_libpq_url(url: str) -> str:
    """Convert a SQLAlchemy-style URL (postgresql+psycopg://) to a libpq URL."""
    scheme, sep, rest = url.partition("://")
    if sep and scheme.startswith("postgresql+"):
        return f"postgresql://{rest}"
    return url


def make_postgres_check(database_url: str, timeout_s: float = DEFAULT_TIMEOUT_S) -> DependencyCheck:
    timeout_ms = int(timeout_s * 1000)

    def _check_sync() -> None:
        # connect_timeout bounds connection setup; statement_timeout makes the server abort
        # a hung query, so the worker thread is freed even after our await has given up.
        with psycopg.connect(
            to_libpq_url(database_url),
            connect_timeout=max(1, int(timeout_s)),
            options=f"-c statement_timeout={timeout_ms}",
        ) as conn:
            conn.execute("SELECT 1")

    async def check() -> None:
        # Sync driver in a thread: psycopg's async mode refuses Windows' default ProactorEventLoop.
        await asyncio.to_thread(_check_sync)

    return check


def make_redis_check(redis_url: str, timeout_s: float = DEFAULT_TIMEOUT_S) -> DependencyCheck:
    async def check() -> None:
        client = aioredis.from_url(
            redis_url, socket_connect_timeout=timeout_s, socket_timeout=timeout_s
        )
        try:
            await client.ping()
        finally:
            await client.aclose()

    return check


async def _run_one(check: DependencyCheck, timeout_s: float) -> str:
    try:
        await asyncio.wait_for(check(), timeout=timeout_s)
    except TimeoutError:
        return "timeout"
    except Exception as exc:  # noqa: BLE001 - every failure must become a status, never a 500
        return f"error: {type(exc).__name__}"
    return "ok"


async def run_checks(
    checks: dict[str, DependencyCheck], timeout_s: float = DEFAULT_TIMEOUT_S
) -> dict[str, str]:
    """Run all checks concurrently; each is bounded by `timeout_s`."""
    names = list(checks)
    results = await asyncio.gather(*(_run_one(checks[n], timeout_s) for n in names))
    return dict(zip(names, results, strict=True))


def get_readiness_checks(request: Request) -> dict[str, DependencyCheck]:
    """FastAPI dependency: real checks built from app settings (overridden in tests)."""
    settings = request.app.state.settings
    return {
        "postgres": make_postgres_check(settings.database_url.get_secret_value()),
        "redis": make_redis_check(settings.redis_url),
    }
