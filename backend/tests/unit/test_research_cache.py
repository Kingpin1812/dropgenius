"""The research cache: only successful source answers, original retrieval times, never fatal."""

from datetime import UTC, datetime
from typing import Any

import pytest
from prometheus_client import REGISTRY

from app.cache.research import FROM_CACHE, CachedSearch, CachedTrends, cache_key
from app.cache.store import CacheError, MemoryCache
from app.research.types import ConnectorHealth, ConnectorResult, EvidenceItem, TrendTopic

FETCHED = datetime(2026, 11, 30, 9, 0, tzinfo=UTC)


def counter(cache: str, result: str) -> float:
    labels = {"cache": cache, "result": result}
    return REGISTRY.get_sample_value("dropgenius_cache_requests_total", labels) or 0.0


def item(title: str = "Neck fan review") -> EvidenceItem:
    return EvidenceItem(
        connector="searxng", title=title, url="https://example.org/a", retrieved_at=FETCHED
    )


class FakeSearch:
    name = "searxng"

    def __init__(self, status: str = "success") -> None:
        self.status = status
        self.calls: list[tuple[str, str, int]] = []
        self.health_calls = 0

    def health_check(self) -> ConnectorHealth:
        self.health_calls += 1
        return ConnectorHealth(name=self.name, status="available", detail="ok")

    def search(self, query: str, *, geo: str, limit: int) -> ConnectorResult:
        self.calls.append((query, geo, limit))
        items = [item()] if self.status == "success" else []
        return ConnectorResult(connector=self.name, status=self.status, items=items)  # type: ignore[arg-type]


class FakeTrends:
    name = "google_trends"

    def __init__(self) -> None:
        self.calls = 0

    def health_check(self) -> ConnectorHealth:
        return ConnectorHealth(name=self.name, status="configured", detail="ok")

    def fetch_topics(self, *, geo: str, limit: int) -> ConnectorResult:
        self.calls += 1
        return ConnectorResult(
            connector=self.name, status="success", topics=[TrendTopic(title="air fryer")]
        )


class BrokenCache:
    def get(self, key: str) -> str | None:
        raise CacheError("down")

    def set(self, key: str, value: str, ttl_seconds: int) -> None:
        raise CacheError("down")

    def clear(self, prefix: str) -> int:
        raise CacheError("down")


def cached(inner: Any, cache: Any = None, ttl: int = 60) -> CachedSearch:
    return CachedSearch(inner, cache or MemoryCache(), source="searxng", ttl_seconds=ttl)


def test_second_identical_search_is_a_hit() -> None:
    inner = FakeSearch()
    search = cached(inner)
    before = {r: counter("searxng", r) for r in ("miss", "store", "hit")}
    first = search.search("Neck fan", geo="IN", limit=5)
    second = search.search("Neck fan", geo="IN", limit=5)
    assert len(inner.calls) == 1
    assert FROM_CACHE not in first.warnings and FROM_CACHE in second.warnings
    assert second.items == first.items
    assert {r: counter("searxng", r) - before[r] for r in before} == {
        "miss": 1,
        "store": 1,
        "hit": 1,
    }


def test_key_ignores_case_and_spaces_but_not_geo_or_limit() -> None:
    base = cache_key("searxng", query="neck fan", geo="IN", limit=5)
    assert cache_key("searxng", query="  Neck Fan ", geo="IN", limit=5) == base
    assert cache_key("searxng", query="neck fan", geo="US", limit=5) != base
    assert cache_key("searxng", query="neck fan", geo="IN", limit=6) != base
    assert cache_key("youtube", query="neck fan", geo="IN", limit=5) != base
    assert "neck" not in base  # never raw user text in a key


@pytest.mark.parametrize("status", ["partial", "unavailable", "error", "not_configured"])
def test_only_success_is_cached(status: str) -> None:
    inner = FakeSearch(status)
    search = cached(inner)
    search.search("neck fan", geo="IN", limit=5)
    search.search("neck fan", geo="IN", limit=5)
    assert len(inner.calls) == 2


def test_cached_result_keeps_original_retrieval_time() -> None:
    search = cached(FakeSearch())
    search.search("neck fan", geo="IN", limit=5)
    again = search.search("neck fan", geo="IN", limit=5)
    assert again.items[0].retrieved_at == FETCHED


def test_cache_errors_fall_through() -> None:
    inner = FakeSearch()
    search = cached(inner, BrokenCache())
    before = counter("searxng", "error")
    result = search.search("neck fan", geo="IN", limit=5)
    assert result.status == "success" and len(inner.calls) == 1
    assert counter("searxng", "error") - before == 1  # the read; the write is then skipped


def test_corrupt_cached_value_is_ignored() -> None:
    store = MemoryCache()
    inner = FakeSearch()
    search = cached(inner, store)
    store.set(cache_key("searxng", query="neck fan", geo="IN", limit=5), "{not json", 60)
    result = search.search("neck fan", geo="IN", limit=5)
    assert result.status == "success" and len(inner.calls) == 1


def test_ttl_is_passed_to_the_store() -> None:
    class Recording(MemoryCache):
        ttls: list[int] = []

        def set(self, key: str, value: str, ttl_seconds: int) -> None:
            self.ttls.append(ttl_seconds)
            super().set(key, value, ttl_seconds)

    store = Recording()
    cached(FakeSearch(), store, ttl=1234).search("neck fan", geo="IN", limit=5)
    assert store.ttls == [1234]


def test_expired_entries_are_misses() -> None:
    now = [1000.0]
    store = MemoryCache(clock=lambda: now[0])
    inner = FakeSearch()
    search = cached(inner, store, ttl=60)
    search.search("neck fan", geo="IN", limit=5)
    now[0] += 61
    search.search("neck fan", geo="IN", limit=5)
    assert len(inner.calls) == 2


def test_health_checks_are_not_cached() -> None:
    inner = FakeSearch()
    search = cached(inner)
    search.health_check()
    search.health_check()
    assert inner.health_calls == 2 and search.name == "searxng"


def test_trends_are_cached_per_geo_and_limit() -> None:
    inner = FakeTrends()
    trends = CachedTrends(inner, MemoryCache(), ttl_seconds=60)
    trends.fetch_topics(geo="IN", limit=10)
    hit = trends.fetch_topics(geo="IN", limit=10)
    trends.fetch_topics(geo="US", limit=10)
    assert inner.calls == 2
    assert hit.topics[0].title == "air fryer" and FROM_CACHE in hit.warnings


def test_memory_cache_clear_only_removes_prefix() -> None:
    store = MemoryCache()
    store.set("research:a", "1", 60)
    store.set("other:b", "2", 60)
    assert store.clear("research:") == 1
    assert store.get("other:b") == "2"


# --- final review fixes ------------------------------------------------------------------


class EmptySearch(FakeSearch):
    def search(self, query: str, *, geo: str, limit: int) -> ConnectorResult:
        self.calls.append((query, geo, limit))
        return ConnectorResult(
            connector=self.name, status="success", warnings=["SearXNG found no results"]
        )


def test_empty_answers_are_not_cached() -> None:
    # Review finding: SearXNG answers "success, no results" when its engines are blocked;
    # caching that remembered an outage for 6 hours.
    inner = EmptySearch()
    search = cached(inner)
    search.search("neck fan", geo="IN", limit=5)
    search.search("neck fan", geo="IN", limit=5)
    assert len(inner.calls) == 2


def test_a_failed_read_skips_the_write() -> None:
    class CountingBroken(BrokenCache):
        sets = 0

        def set(self, key: str, value: str, ttl_seconds: int) -> None:
            CountingBroken.sets += 1
            raise CacheError("down")

    search = cached(FakeSearch(), CountingBroken())
    search.search("neck fan", geo="IN", limit=5)
    assert CountingBroken.sets == 0  # one slow failure per call at most


def test_unreachable_redis_is_skipped_for_a_while() -> None:
    # Review finding: a stopped Redis added ~1 s to every research call.
    import time

    from app.cache.store import RedisCache

    cache = RedisCache("redis://127.0.0.1:6399/0", timeout_s=0.2)
    with pytest.raises(CacheError):
        cache.get("research:x")
    started = time.perf_counter()
    for _ in range(5):
        with pytest.raises(CacheError):
            cache.get("research:x")
    assert time.perf_counter() - started < 0.1  # no network attempts while marked down


def test_source_scope_is_part_of_the_key() -> None:
    a = cache_key("searxng", scope="http://127.0.0.1:8080", query="fan", geo="IN", limit=5)
    b = cache_key("searxng", scope="http://other:8080", query="fan", geo="IN", limit=5)
    assert a != b
