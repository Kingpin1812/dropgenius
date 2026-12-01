"""Cache wrappers for research sources (Google Trends, SearXNG, YouTube).

- Only non-empty `success` answers are stored, so an outage is never "remembered".
- A cached answer keeps each item's original `retrieved_at` and gets the warning
  FROM_CACHE, so nobody mistakes it for a fresh fetch.
- Any cache problem means: ask the source (counted as result="error").
- Keys are a SHA-256 of the normalised parameters: no raw user text, no API keys.
"""

import hashlib
import json
import logging
from collections.abc import Callable

from opentelemetry import trace
from pydantic import ValidationError

from app.cache.store import Cache, CacheError
from app.observability.metrics import CACHE_REQUESTS
from app.research.service import TrendsSource
from app.research.types import ConnectorHealth, ConnectorResult, ResearchConnector

logger = logging.getLogger(__name__)

FROM_CACHE = "From cache: fetched earlier (each item shows when)."
KEY_PREFIX = "research:"
# Bump when the meaning of a cached field changes but old values would still validate.
_KEY_VERSION = "v1"


def cache_key(source: str, **params: str | int) -> str:
    normal = {k: v.strip().lower() if isinstance(v, str) else v for k, v in params.items()}
    digest = hashlib.sha256(json.dumps(normal, sort_keys=True).encode()).hexdigest()
    return f"{KEY_PREFIX}{source}:{_KEY_VERSION}:{digest}"


def _mark_span(hit: bool) -> None:
    """Show on the current trace whether this answer came from the cache."""
    span = trace.get_current_span()
    if span.is_recording():
        span.set_attribute("cache.hit", hit)


class _Cached:
    def __init__(self, cache: Cache, *, source: str, ttl_seconds: int, scope: str) -> None:
        self._cache = cache
        self._source = source
        self._ttl = ttl_seconds
        self._scope = scope  # e.g. the SearXNG address: another instance, other answers

    def _count(self, result: str) -> None:
        CACHE_REQUESTS.labels(self._source, result).inc()

    def _read(self, key: str) -> tuple[ConnectorResult | None, bool]:
        """(cached answer or None, whether the cache could be reached)."""
        try:
            raw = self._cache.get(key)
        except CacheError as exc:
            self._count("error")
            logger.warning("Cache read failed for %s (%s)", self._source, exc)
            return None, False
        if raw is None:
            self._count("miss")
            return None, True
        try:
            result = ConnectorResult.model_validate_json(raw)
        except ValidationError:
            self._count("error")
            return None, True
        self._count("hit")
        if FROM_CACHE not in result.warnings:
            result.warnings.append(FROM_CACHE)
        return result, True

    def _write(self, key: str, result: ConnectorResult) -> None:
        # Empty "success" answers are not kept: SearXNG answers that way when its engines are
        # blocked, and remembering it would hide the outage for the whole TTL.
        if result.status != "success" or not (result.items or result.topics):
            self._count("skip")
            return
        try:
            self._cache.set(key, result.model_dump_json(), self._ttl)
        except CacheError as exc:
            self._count("error")
            logger.warning("Cache write failed for %s (%s)", self._source, exc)
            return
        self._count("store")

    def _through(self, key: str, fetch: Callable[[], ConnectorResult]) -> ConnectorResult:
        hit, reachable = self._read(key)
        _mark_span(hit is not None)
        if hit is not None:
            return hit
        result = fetch()
        if reachable:  # a failed read already cost a timeout: don't pay a second one
            self._write(key, result)
        return result


class CachedSearch(_Cached):
    """A search connector (SearXNG, YouTube) with a cache in front."""

    def __init__(
        self,
        inner: ResearchConnector,
        cache: Cache,
        *,
        source: str,
        ttl_seconds: int,
        scope: str = "",
    ) -> None:
        super().__init__(cache, source=source, ttl_seconds=ttl_seconds, scope=scope)
        self.inner = inner
        self.name = inner.name

    def health_check(self) -> ConnectorHealth:
        return self.inner.health_check()  # never cached: it is the live signal

    def search(self, query: str, *, geo: str, limit: int) -> ConnectorResult:
        key = cache_key(self._source, scope=self._scope, query=query, geo=geo, limit=limit)
        return self._through(key, lambda: self.inner.search(query, geo=geo, limit=limit))


class CachedTrends(_Cached):
    """Google Trends with a cache in front."""

    def __init__(self, inner: TrendsSource, cache: Cache, *, ttl_seconds: int) -> None:
        super().__init__(cache, source="trends", ttl_seconds=ttl_seconds, scope="")
        self.inner = inner
        self.name = inner.name

    def health_check(self) -> ConnectorHealth:
        return self.inner.health_check()

    def fetch_topics(self, *, geo: str, limit: int) -> ConnectorResult:
        key = cache_key("trends", geo=geo, limit=limit)
        return self._through(key, lambda: self.inner.fetch_topics(geo=geo, limit=limit))
