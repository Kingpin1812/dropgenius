"""Google Trends "Trending Now" RSS — public feed, no key (FREE_APIS §2).

A trending topic shows what people search for; it is NOT proof that a product sells.
"""

from datetime import UTC, datetime
from email.utils import parsedate_to_datetime
from xml.etree.ElementTree import Element  # noqa: S405 - type only; parsing uses defusedxml

import httpx
from defusedxml import ElementTree as SafeET
from defusedxml.common import DefusedXmlException

from app.research.http import clip, safe_url
from app.research.types import (
    ConnectorHealth,
    ConnectorResult,
    ConnectorStatus,
    EvidenceItem,
    TrendTopic,
)

FEED_URL = "https://trends.google.com/trending/rss"
HT = "{https://trends.google.com/trending/rss}"
MAX_NEWS_PER_TOPIC = 3


def _text(node: Element, tag: str) -> str | None:
    child = node.find(tag)
    return child.text.strip() if child is not None and child.text else None


def _date(value: str | None) -> datetime | None:
    if not value:
        return None
    try:
        return parsedate_to_datetime(value).astimezone(UTC)
    except (TypeError, ValueError):
        return None


class GoogleTrendsConnector:
    name = "google_trends"

    def __init__(self, client: httpx.Client) -> None:
        self._client = client

    def health_check(self) -> ConnectorHealth:
        return ConnectorHealth(name=self.name, status="configured", detail="Public feed, no key")

    def fetch_topics(self, *, geo: str, limit: int) -> ConnectorResult:
        try:
            response = self._client.get(FEED_URL, params={"geo": geo})
        except httpx.TimeoutException:
            return self._fail("unavailable", "Google Trends did not answer in time")
        except httpx.HTTPError:
            return self._fail("unavailable", "Google Trends is not reachable")
        if response.status_code != 200:
            return self._fail("error", f"Google Trends returned HTTP {response.status_code}")
        try:
            root = SafeET.fromstring(response.content)
        except (DefusedXmlException, SafeET.ParseError):
            return self._fail("error", "Google Trends returned an unreadable feed")

        now = datetime.now(UTC)
        topics: list[TrendTopic] = []
        for item in root.iter("item"):
            title = clip(_text(item, "title"), 500)
            if not title:
                continue
            news: list[EvidenceItem] = []
            for n in item.findall(f"{HT}news_item"):
                url = safe_url(_text(n, f"{HT}news_item_url"))
                news_title = clip(_text(n, f"{HT}news_item_title"), 500)
                if not url or not news_title:
                    continue
                source = clip(_text(n, f"{HT}news_item_source"), 100)
                news.append(
                    EvidenceItem(
                        connector=self.name,
                        title=news_title,
                        url=url,
                        snippet=clip(_text(n, f"{HT}news_item_snippet"), 1000),
                        retrieved_at=now,
                        metrics={"source": source} if source else {},
                    )
                )
                if len(news) == MAX_NEWS_PER_TOPIC:
                    break
            topics.append(
                TrendTopic(
                    title=title,
                    approx_traffic=clip(_text(item, f"{HT}approx_traffic"), 20),
                    published_at=_date(_text(item, "pubDate")),
                    news=news,
                    url=safe_url(_text(item, "link")),
                )
            )
            if len(topics) == limit:
                break
        return ConnectorResult(connector=self.name, status="success", topics=topics)

    def _fail(self, status: ConnectorStatus, warning: str) -> ConnectorResult:
        return ConnectorResult(connector=self.name, status=status, warnings=[warning])
