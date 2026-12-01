"""Key-value stores for caches: Redis (normal) and in memory (tests, or no Redis).

Every operation either works or raises `CacheError`; callers treat that as "no cache".
"""

import threading
import time
from collections.abc import Callable
from typing import Protocol

import redis

PREFIX = "dg:cache:"


class CacheError(Exception):
    """The cache could not be read or written (it is optional: fall back to the source)."""


class Cache(Protocol):
    def get(self, key: str) -> str | None: ...

    def set(self, key: str, value: str, ttl_seconds: int) -> None: ...

    def clear(self, prefix: str) -> int: ...


class RedisCache:
    """Keys live under `dg:cache:` so clearing never touches rate limits or other data.

    After a failure the cache counts as down for `retry_after_s`: reads and writes fail at
    once instead of waiting for a timeout on every research call."""

    def __init__(
        self,
        redis_url: str,
        *,
        prefix: str = PREFIX,
        timeout_s: float = 0.2,
        retry_after_s: float = 30.0,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self._prefix = prefix
        self._retry_after = retry_after_s
        self._clock = clock
        self._down_until = 0.0
        self._client = redis.Redis.from_url(
            redis_url,
            socket_connect_timeout=timeout_s,
            socket_timeout=timeout_s,
            decode_responses=True,
        )

    def _check_up(self) -> None:
        if self._clock() < self._down_until:
            raise CacheError("cache marked down")

    def _failed(self, exc: Exception) -> CacheError:
        self._down_until = self._clock() + self._retry_after
        return CacheError(type(exc).__name__)

    def get(self, key: str) -> str | None:
        self._check_up()
        try:
            value = self._client.get(self._prefix + key)
        except redis.RedisError as exc:
            raise self._failed(exc) from None
        return value if isinstance(value, str) else None

    def set(self, key: str, value: str, ttl_seconds: int) -> None:
        self._check_up()
        try:
            self._client.set(self._prefix + key, value, ex=ttl_seconds)
        except redis.RedisError as exc:
            raise self._failed(exc) from None

    def clear(self, prefix: str) -> int:
        removed = 0
        try:
            batch: list[str] = []
            for key in self._client.scan_iter(match=f"{self._prefix}{prefix}*", count=500):
                batch.append(str(key))
                if len(batch) >= 500:
                    removed += int(self._client.unlink(*batch))
                    batch = []
            if batch:
                removed += int(self._client.unlink(*batch))
        except redis.RedisError as exc:
            raise CacheError(type(exc).__name__) from None
        return removed

    def ping(self) -> bool:
        try:
            return bool(self._client.ping())
        except redis.RedisError:
            return False


class MemoryCache:
    """In-process cache with the same behaviour (expiry included). For tests: expired
    entries are only dropped when read."""

    def __init__(self, clock: Callable[[], float] = time.monotonic) -> None:
        self._clock = clock
        self._data: dict[str, tuple[float, str]] = {}
        self._lock = threading.Lock()

    def get(self, key: str) -> str | None:
        with self._lock:
            entry = self._data.get(key)
            if entry is None:
                return None
            expires, value = entry
            if self._clock() >= expires:
                del self._data[key]
                return None
            return value

    def set(self, key: str, value: str, ttl_seconds: int) -> None:
        with self._lock:
            self._data[key] = (self._clock() + ttl_seconds, value)

    def clear(self, prefix: str) -> int:
        with self._lock:
            keys = [k for k in self._data if k.startswith(prefix)]
            for k in keys:
                del self._data[k]
            return len(keys)
