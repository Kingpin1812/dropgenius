import pytest

from app.services.rate_limit import InMemoryRateLimiter, RateLimiterUnavailable, RedisRateLimiter


def test_memory_limiter_counts_and_resets() -> None:
    rl = InMemoryRateLimiter(window_seconds=60)
    assert [rl.hit("k") for _ in range(3)] == [1, 2, 3]
    rl.reset("k")
    assert rl.hit("k") == 1


def test_memory_limiter_keys_are_independent() -> None:
    rl = InMemoryRateLimiter(window_seconds=60)
    rl.hit("a")
    rl.hit("a")
    assert rl.hit("b") == 1


def test_memory_limiter_window_expires(monkeypatch: pytest.MonkeyPatch) -> None:
    now = [1000.0]
    monkeypatch.setattr("app.services.rate_limit.time.monotonic", lambda: now[0])
    rl = InMemoryRateLimiter(window_seconds=60)
    rl.hit("k")
    rl.hit("k")
    now[0] += 61
    assert rl.hit("k") == 1


def test_redis_limiter_unreachable_raises_unavailable() -> None:
    rl = RedisRateLimiter("redis://127.0.0.1:1/0", window_seconds=60, timeout_s=0.2)
    with pytest.raises(RateLimiterUnavailable):
        rl.hit("k")
