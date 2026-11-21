from datetime import UTC, datetime

import httpx

from app.research.connectors.searxng import SearxngConnector

BASE = "http://127.0.0.1:8080"
RESULTS = {
    "query": "portable neck fan",
    "results": [
        {
            "url": "https://shop.example.in/neck-fan",
            "title": "Portable Neck Fan - Shop",
            "content": "Rechargeable hands-free neck fan, 3 speeds.",
            "engine": "duckduckgo",
            "engines": ["duckduckgo", "google cse"],
            "publishedDate": "2026-11-12T10:00:00",
        },
        {
            "url": "https://shop.example.in/neck-fan",
            "title": "duplicate url",
            "content": "",
            "engine": "brave",
            "engines": ["brave"],
            "publishedDate": None,
        },
        {
            "url": "javascript:alert(1)",
            "title": "bad",
            "content": "x",
            "engine": "e",
            "engines": ["e"],
        },
        {
            "url": "https://blog.example.com/best-fans",
            "title": "Best fans",
            "content": "x" * 5000,
            "engine": "duckduckgo",
            "engines": ["duckduckgo"],
            "publishedDate": "not a date",
        },
    ],
    "unresponsive_engines": [["brave", "too many requests"]],
}


def connector(handler) -> SearxngConnector:  # type: ignore[no-untyped-def]
    return SearxngConnector(httpx.Client(transport=httpx.MockTransport(handler)), base_url=BASE)


def ok(req: httpx.Request) -> httpx.Response:
    assert req.url.path == "/search"
    assert dict(req.url.params) == {
        "q": "portable neck fan",
        "format": "json",
        "language": "en-IN",
        "safesearch": "1",
    }
    return httpx.Response(200, json=RESULTS)


def test_maps_results_to_evidence() -> None:
    r = connector(ok).search("portable neck fan", geo="IN", limit=10)
    assert r.status == "success"
    first = r.items[0]
    assert (first.connector, first.url, first.title) == (
        "searxng",
        "https://shop.example.in/neck-fan",
        "Portable Neck Fan - Shop",
    )
    assert first.snippet == "Rechargeable hands-free neck fan, 3 speeds."
    assert first.published_at == datetime(2026, 11, 12, 10, 0, tzinfo=UTC)
    assert first.metrics == {"engines": "duckduckgo, google cse"}


def test_drops_unsafe_urls_and_duplicates_and_clips() -> None:
    r = connector(ok).search("portable neck fan", geo="IN", limit=10)
    assert [i.url for i in r.items] == [
        "https://shop.example.in/neck-fan",
        "https://blog.example.com/best-fans",
    ]
    assert len(r.items[1].snippet or "") == 1000
    assert r.items[1].published_at is None


def test_limit_respected() -> None:
    assert len(connector(ok).search("portable neck fan", geo="IN", limit=1).items) == 1


def test_no_results_is_success_with_warning() -> None:
    r = connector(lambda req: httpx.Response(200, json={"results": []})).search(
        "zzz", geo="IN", limit=5
    )
    assert r.status == "success"
    assert r.items == []
    assert r.warnings == ["SearXNG found no results"]


def test_connection_refused_is_unavailable_with_start_hint() -> None:
    def handler(req: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("refused")

    r = connector(handler).search("x", geo="IN", limit=5)
    assert r.status == "unavailable"
    assert r.warnings == [
        "SearXNG not reachable at the configured URL "
        "(start it: docker compose --profile research up -d)"
    ]


def test_403_reports_json_format_disabled() -> None:
    r = connector(lambda req: httpx.Response(403)).search("x", geo="IN", limit=5)
    assert r.status == "error"
    assert r.warnings == ["SearXNG JSON format disabled (search.formats in settings.yml)"]


def test_health_check_available_and_unavailable() -> None:
    up = connector(lambda req: httpx.Response(200, text="OK")).health_check()
    assert (up.name, up.status) == ("searxng", "available")

    def down(req: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("refused")

    assert connector(down).health_check().status == "unavailable"


def test_malformed_payloads_are_errors_or_skipped_not_exceptions() -> None:
    top_list = connector(lambda req: httpx.Response(200, json=[1, 2])).search(
        "x", geo="IN", limit=5
    )
    assert top_list.status == "error"
    odd = {
        "results": [
            {"url": 123, "title": "t"},
            {"url": "https://ok.example/a", "title": ["x"]},
            {"url": "https://ok.example/b", "title": "Good", "content": 5},
        ]
    }
    r = connector(lambda req: httpx.Response(200, json=odd)).search("x", geo="IN", limit=5)
    assert r.status == "success"
    assert [(i.url, i.snippet) for i in r.items] == [("https://ok.example/b", None)]
