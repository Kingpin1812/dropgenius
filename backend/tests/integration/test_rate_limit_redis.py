import socket
import uuid
from urllib.parse import urlsplit

import pytest

from app.core.config import Settings
from app.services.rate_limit import RedisRateLimiter
from tests.db_fixtures import services_unavailable

pytestmark = pytest.mark.integration


def test_redis_limiter_counts_with_ttl() -> None:
    settings = Settings()
    parts = urlsplit(settings.redis_url)
    try:
        socket.create_connection((parts.hostname or "127.0.0.1", parts.port or 6379), 1).close()
    except OSError:
        services_unavailable("redis not reachable (docker compose services not running)")
    rl = RedisRateLimiter(settings.redis_url, window_seconds=60)
    key = f"test:{uuid.uuid4()}"
    assert [rl.hit(key) for _ in range(3)] == [1, 2, 3]
    rl.reset(key)
    assert rl.hit(key) == 1
    rl.reset(key)
