"""The research cache against a real Redis, under a test-only prefix."""

import socket
import uuid
from collections.abc import Iterator
from urllib.parse import urlsplit

import pytest
import redis

from app.cache.store import RedisCache
from app.core.config import Settings
from tests.db_fixtures import services_unavailable

pytestmark = pytest.mark.integration


@pytest.fixture
def prefix() -> Iterator[str]:
    settings = Settings()
    parts = urlsplit(settings.redis_url)
    try:
        socket.create_connection((parts.hostname or "127.0.0.1", parts.port or 6379), 1).close()
    except OSError:
        services_unavailable("redis not reachable (docker compose services not running)")
    test_prefix = f"dg:test:{uuid.uuid4().hex}:"
    yield test_prefix
    client = redis.Redis.from_url(settings.redis_url)
    for key in client.scan_iter(match=f"{test_prefix}*"):
        client.unlink(key)


def test_redis_cache_round_trip_and_ttl(prefix: str) -> None:
    cache = RedisCache(Settings().redis_url, prefix=prefix)
    cache.set("research:searxng:v1:abc", '{"x": 1}', 60)
    assert cache.get("research:searxng:v1:abc") == '{"x": 1}'
    assert cache.get("research:searxng:v1:missing") is None
    ttl = redis.Redis.from_url(Settings().redis_url).ttl(f"{prefix}research:searxng:v1:abc")
    assert 0 < ttl <= 60


def test_clear_only_removes_cache_keys(prefix: str) -> None:
    settings = Settings()
    client = redis.Redis.from_url(settings.redis_url)
    outside = f"{prefix}ratelimit:someone"  # same Redis, not a research cache key
    client.set(outside, "3", ex=60)
    cache = RedisCache(settings.redis_url, prefix=prefix)
    for i in range(3):
        cache.set(f"research:trends:v1:{i}", "{}", 60)
    assert cache.clear("research:") == 3
    assert cache.get("research:trends:v1:0") is None
    assert client.get(outside) == b"3"


def test_unreachable_redis_raises_cache_error() -> None:
    from app.cache.store import CacheError

    cache = RedisCache("redis://127.0.0.1:1/0", timeout_s=0.2)
    with pytest.raises(CacheError):
        cache.get("research:x")
    assert cache.ping() is False
