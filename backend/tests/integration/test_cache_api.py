"""Cache status and clearing: admins only, audited, never fatal when Redis is down."""

from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.cache.store import CacheError, MemoryCache
from app.models import AuditEvent
from tests.conftest import Login, MakeUser

pytestmark = pytest.mark.integration


class BrokenCache:
    def get(self, key: str) -> str | None:
        raise CacheError("down")

    def set(self, key: str, value: str, ttl_seconds: int) -> None:
        raise CacheError("down")

    def clear(self, prefix: str) -> int:
        raise CacheError("down")


@pytest.fixture
def admin(make_user: MakeUser, login: Login) -> dict[str, str]:
    make_user(role="admin", email="boss@example.com")
    return login("boss@example.com")


@pytest.fixture
def op(make_user: MakeUser, login: Login) -> dict[str, str]:
    make_user(role="operator", email="op@example.com")
    return login("op@example.com")


def use_cache(client: TestClient, cache: Any) -> Any:
    app: Any = client.app
    app.state.cache = cache
    return cache


def test_admin_clears_research_cache_and_it_is_audited(
    api_client: TestClient, admin: dict[str, str], db_session: Session
) -> None:
    cache = use_cache(api_client, MemoryCache())
    cache.set("research:searxng:v1:a", "{}", 60)
    cache.set("research:trends:v1:b", "{}", 60)
    cache.set("other:c", "{}", 60)
    r = api_client.post("/api/v1/cache/research/clear", headers=admin)
    assert r.status_code == 200 and r.json() == {"removed": 2}
    assert cache.get("other:c") == "{}"
    audit = db_session.scalars(select(AuditEvent).where(AuditEvent.action == "cache.cleared")).one()
    assert audit.details == {"removed": 2}


def test_operator_cannot_clear(api_client: TestClient, op: dict[str, str]) -> None:
    use_cache(api_client, MemoryCache())
    assert api_client.post("/api/v1/cache/research/clear", headers=op).status_code == 403


def test_status_shows_ttls(api_client: TestClient, op: dict[str, str]) -> None:
    use_cache(api_client, MemoryCache())
    body = api_client.get("/api/v1/cache/status", headers=op).json()
    assert body["enabled"] is True and body["reachable"] is True
    assert body["ttl_seconds"] == {"trends": 1800, "searxng": 21600, "youtube": 21600}


def test_status_when_cache_is_off(api_client: TestClient, op: dict[str, str]) -> None:
    use_cache(api_client, None)
    body = api_client.get("/api/v1/cache/status", headers=op).json()
    assert (body["enabled"], body["reachable"]) == (False, False)


def test_clear_when_redis_down_is_503_and_audited(
    api_client: TestClient, admin: dict[str, str], db_session: Session
) -> None:
    use_cache(api_client, BrokenCache())
    r = api_client.post("/api/v1/cache/research/clear", headers=admin)
    assert r.status_code == 503 and r.json()["detail"] == "The cache is not reachable"
    failed = db_session.scalars(
        select(AuditEvent).where(AuditEvent.action == "cache.clear_failed")
    ).one()
    assert failed.details == {"error": "The cache is not reachable"}


def test_clear_when_cache_off_is_409(api_client: TestClient, admin: dict[str, str]) -> None:
    use_cache(api_client, None)
    assert api_client.post("/api/v1/cache/research/clear", headers=admin).status_code == 409
