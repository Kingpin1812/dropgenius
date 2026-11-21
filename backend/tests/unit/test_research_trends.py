from datetime import UTC, datetime
from pathlib import Path

import httpx
import pytest

from app.research.connectors.google_trends import GoogleTrendsConnector

SAMPLE = (Path(__file__).parents[1] / "fixtures" / "google_trends_sample.xml").read_bytes()


def connector(handler) -> GoogleTrendsConnector:  # type: ignore[no-untyped-def]
    return GoogleTrendsConnector(httpx.Client(transport=httpx.MockTransport(handler)))


def ok(req: httpx.Request) -> httpx.Response:
    assert req.url.host == "trends.google.com"
    assert req.url.params["geo"] == "IN"
    return httpx.Response(200, content=SAMPLE, headers={"content-type": "text/xml"})


def test_parses_topics_traffic_dates_and_news() -> None:
    r = connector(ok).fetch_topics(geo="IN", limit=10)
    assert r.status == "success"
    assert [t.title for t in r.topics] == [
        "portable neck fan",
        "city cricket final",
        "monsoon forecast",
    ]
    first = r.topics[0]
    assert first.approx_traffic == "20K+"
    assert first.published_at == datetime(2026, 11, 14, 8, 10, tzinfo=UTC)
    assert [n.url for n in first.news] == ["https://news.example.com/neck-fans-heatwave"]
    assert first.news[0].title == "Portable neck fans sell out as heatwave continues"
    assert first.news[0].connector == "google_trends"
    assert first.news[0].metrics == {"source": "Example News"}
    assert r.topics[2].approx_traffic is None and r.topics[2].published_at is None


def test_unsafe_urls_and_long_text_sanitized() -> None:
    long_title = "x" * 5000
    xml = SAMPLE.replace(b"portable neck fan</title>", long_title.encode() + b"</title>")
    r = connector(lambda req: httpx.Response(200, content=xml)).fetch_topics(geo="IN", limit=10)
    assert len(r.topics[0].title) == 500
    assert all(n.url.startswith("https://") for t in r.topics for n in t.news)


def test_limit_respected() -> None:
    assert len(connector(ok).fetch_topics(geo="IN", limit=2).topics) == 2


def test_http_500_is_error_status_not_exception() -> None:
    r = connector(lambda req: httpx.Response(500, text="boom")).fetch_topics(geo="IN", limit=5)
    assert r.status == "error"
    assert r.topics == []
    assert r.warnings == ["Google Trends returned HTTP 500"]


def test_timeout_is_unavailable() -> None:
    def handler(req: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("slow")

    r = connector(handler).fetch_topics(geo="IN", limit=5)
    assert r.status == "unavailable"


def test_malformed_xml_is_error() -> None:
    r = connector(lambda req: httpx.Response(200, content=b"<rss><channel>")).fetch_topics(
        geo="IN", limit=5
    )
    assert r.status == "error"
    assert r.warnings == ["Google Trends returned an unreadable feed"]


def test_xml_entity_attack_rejected() -> None:
    bomb = (
        b'<?xml version="1.0"?><!DOCTYPE lolz [<!ENTITY lol "lol">'
        b'<!ENTITY lol2 "&lol;&lol;&lol;&lol;&lol;&lol;&lol;&lol;&lol;&lol;">'
        b'<!ENTITY lol3 "&lol2;&lol2;&lol2;&lol2;&lol2;&lol2;&lol2;&lol2;&lol2;&lol2;">]>'
        b"<rss><channel><item><title>&lol3;</title></item></channel></rss>"
    )
    r = connector(lambda req: httpx.Response(200, content=bomb)).fetch_topics(geo="IN", limit=5)
    assert r.status == "error"


def test_health_check_needs_no_key_and_no_network() -> None:
    def never(req: httpx.Request) -> httpx.Response:
        pytest.fail("network called")

    h = connector(never).health_check()
    assert (h.name, h.status) == ("google_trends", "configured")
