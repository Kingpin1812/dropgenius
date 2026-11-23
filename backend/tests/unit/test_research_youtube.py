from datetime import UTC, datetime

import httpx
import pytest
from pydantic import SecretStr

from app.research.connectors.youtube import YouTubeConnector

KEY = "AIza-TEST-SECRET-KEY-123"


def connector(handler, key: str = KEY) -> YouTubeConnector:  # type: ignore[no-untyped-def]
    return YouTubeConnector(
        httpx.Client(transport=httpx.MockTransport(handler)), api_key=SecretStr(key)
    )


def video(vid: str | None, title: str = "Neck fan review") -> dict[str, object]:
    ident: dict[str, object] = {"kind": "youtube#video"}
    if vid:
        ident["videoId"] = vid
    return {
        "kind": "youtube#searchResult",
        "id": ident,
        "snippet": {
            "title": title,
            "description": "Testing a rechargeable neck fan.",
            "channelTitle": "Gadget Channel",
            "publishedAt": "2026-11-10T08:00:00Z",
        },
    }


def ok(req: httpx.Request) -> httpx.Response:
    assert req.url.host == "www.googleapis.com"
    assert req.url.path == "/youtube/v3/search"
    p = dict(req.url.params)
    assert p == {
        "part": "snippet",
        "q": "neck fan",
        "type": "video",
        "regionCode": "IN",
        "maxResults": "5",
    }
    assert req.headers["X-Goog-Api-Key"] == KEY
    return httpx.Response(
        200, json={"kind": "youtube#searchListResponse", "items": [video("abc123")]}
    )


def never(req: httpx.Request) -> httpx.Response:
    pytest.fail("network called")


def test_not_configured_without_key_and_no_network() -> None:
    c = connector(never, key="")
    assert c.health_check().status == "not_configured"
    assert c.health_check().detail == "Set YOUTUBE_API_KEY in .env to enable"
    r = c.search("neck fan", geo="IN", limit=5)
    assert (r.status, r.items) == ("not_configured", [])


def test_configured_health_makes_no_call() -> None:
    assert connector(never).health_check().status == "configured"


def test_maps_videos_to_evidence() -> None:
    r = connector(ok).search("neck fan", geo="IN", limit=5)
    assert r.status == "success"
    [item] = r.items
    assert item.connector == "youtube"
    assert item.url == "https://www.youtube.com/watch?v=abc123"
    assert item.title == "Neck fan review"
    assert item.snippet == "Testing a rechargeable neck fan."
    assert item.published_at == datetime(2026, 11, 10, 8, 0, tzinfo=UTC)
    assert item.metrics == {"channel": "Gadget Channel"}


def test_max_results_capped_at_10() -> None:
    seen = {}

    def handler(req: httpx.Request) -> httpx.Response:
        seen.update(dict(req.url.params))
        return httpx.Response(200, json={"items": []})

    connector(handler).search("neck fan", geo="IN", limit=50)
    assert seen["maxResults"] == "10"


def test_items_without_video_id_skipped() -> None:
    body = {"items": [video(None), video("v1"), {"id": {"videoId": "v2"}}]}
    r = connector(lambda req: httpx.Response(200, json=body)).search("x", geo="IN", limit=5)
    assert [i.url for i in r.items] == ["https://www.youtube.com/watch?v=v1"]


def test_403_quota_is_error_with_hint() -> None:
    r = connector(lambda req: httpx.Response(403, json={"error": {"message": "quota"}})).search(
        "x", geo="IN", limit=5
    )
    assert r.status == "error"
    assert r.warnings == [
        "YouTube API refused the request (check key, API enabled, quota) (HTTP 403)"
    ]


def test_key_never_in_errors() -> None:
    def leaky(req: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError(f"cannot reach {req.url}")  # message contains the key

    for handler in (leaky, lambda req: httpx.Response(400, text=f"bad key {KEY}")):
        r = connector(handler).search("x", geo="IN", limit=5)
        assert r.status in ("unavailable", "error")
        assert KEY not in str(r)
        assert KEY not in r.model_dump_json()


def test_malformed_payloads_are_errors_or_skipped_not_exceptions() -> None:
    top_list = connector(lambda req: httpx.Response(200, json=[1])).search("x", geo="IN", limit=5)
    assert top_list.status == "error"
    odd = {
        "items": [
            {"id": {"videoId": 5}, "snippet": {"title": "t"}},
            {"id": {"videoId": "ok1"}, "snippet": {"title": 7}},
            {
                "id": {"videoId": "ok2"},
                "snippet": {"title": "Fine", "description": 3, "channelTitle": ["x"]},
            },
        ]
    }
    r = connector(lambda req: httpx.Response(200, json=odd)).search("x", geo="IN", limit=5)
    assert [(i.url, i.snippet, i.metrics) for i in r.items] == [
        ("https://www.youtube.com/watch?v=ok2", None, {})
    ]


# --- security hardening S8: the key never travels in the URL --------------------------


def test_key_sent_as_header_not_in_url() -> None:
    seen: list[httpx.Request] = []

    def spy(req: httpx.Request) -> httpx.Response:
        seen.append(req)
        return ok(req)

    connector(spy).search("neck fan", geo="IN", limit=5)
    [req] = seen
    assert KEY not in str(req.url)
    assert req.headers["X-Goog-Api-Key"] == KEY


def test_redirect_is_not_followed_with_the_key() -> None:
    hosts: list[str] = []

    def redirect(req: httpx.Request) -> httpx.Response:
        hosts.append(req.url.host)
        return httpx.Response(302, headers={"Location": "https://evil.example.com/steal"})

    # The shared production client follows redirects; this request must not.
    client = httpx.Client(transport=httpx.MockTransport(redirect), follow_redirects=True)
    result = YouTubeConnector(client, api_key=SecretStr(KEY)).search("neck fan", geo="IN", limit=5)
    assert hosts == ["www.googleapis.com"]
    assert result.status == "error"


def test_http_libraries_do_not_log_urls_at_info() -> None:
    import logging

    import app.research.http  # noqa: F401 - importing it pins the loggers

    for name in ("httpx", "httpcore"):
        # The logger's own level, not the inherited one: the root logger is WARNING by
        # default, so an inherited check would pass even without the pin.
        assert logging.getLogger(name).level == logging.WARNING, name
