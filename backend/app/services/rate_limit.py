"""Fixed-window counters used to limit login attempts.

Redis in normal runs; an in-memory version for tests and single-process dev.
"""

import threading
import time
from typing import Protocol

import redis

KEY_PREFIX = "ratelimit:"


class RateLimiterUnavailable(Exception):
    """The counter store cannot be reached. Callers must fail closed."""


class RateLimiter(Protocol):
    def hit(self, key: str) -> int:
        """Record one attempt; return the number of attempts in the current window."""
        ...

    def reset(self, key: str) -> None: ...


class InMemoryRateLimiter:
    def __init__(self, window_seconds: int) -> None:
        self._window = window_seconds
        self._counts: dict[str, tuple[int, float]] = {}
        self._lock = threading.Lock()

    def hit(self, key: str) -> int:
        now = time.monotonic()
        with self._lock:
            count, start = self._counts.get(key, (0, now))
            if now - start >= self._window:
                count, start = 0, now
            count += 1
            self._counts[key] = (count, start)
            return count

    def reset(self, key: str) -> None:
        with self._lock:
            self._counts.pop(key, None)


class RedisRateLimiter:
    def __init__(self, redis_url: str, window_seconds: int, timeout_s: float = 1.0) -> None:
        self._window = window_seconds
        self._client = redis.Redis.from_url(
            redis_url, socket_connect_timeout=timeout_s, socket_timeout=timeout_s
        )

    def hit(self, key: str) -> int:
        full_key = KEY_PREFIX + key
        try:
            pipe = self._client.pipeline()
            pipe.incr(full_key)
            pipe.expire(full_key, self._window, nx=True)  # window starts at first attempt
            count, _ = pipe.execute()
        except redis.RedisError as exc:
            raise RateLimiterUnavailable(type(exc).__name__) from exc
        return int(count)

    def reset(self, key: str) -> None:
        try:
            self._client.delete(KEY_PREFIX + key)
        except redis.RedisError as exc:
            raise RateLimiterUnavailable(type(exc).__name__) from exc
