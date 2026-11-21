"""Self-hosted SearXNG web search (no key; runs in Docker, profile "research")."""

from datetime import UTC, datetime

import httpx

from app.research.http import clip, safe_url
from app.research.types import ConnectorHealth, ConnectorResult, ConnectorStatus, EvidenceItem

START_HINT = (
    "SearXNG not reachable at the configured URL "
    "(start it: docker compose --profile research up -d)"
)


def _date(value: object) -> datetime | None:
    if not isinstance(value, str) or not value:
        return None
    try:
        parsed = datetime.fromisoformat(value)
    except ValueError:
        return None
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=UTC)


class SearxngConnector:
    name = "searxng"

    def __init__(self, client: httpx.Client, *, base_url: str) -> None:
        self._client = client
        self._base = base_url.rstrip("/")

    def health_check(self) -> ConnectorHealth:
        try:
            ok = self._client.get(f"{self._base}/healthz", timeout=2.0).status_code == 200
        except httpx.HTTPError:
            ok = False
        if ok:
            return ConnectorHealth(name=self.name, status="available", detail="Running")
        return ConnectorHealth(name=self.name, status="unavailable", detail=START_HINT)

    def search(self, query: str, *, geo: str, limit: int) -> ConnectorResult:
        try:
            response = self._client.get(
                f"{self._base}/search",
                params={"q": query, "format": "json", "language": f"en-{geo}", "safesearch": "1"},
            )
        except httpx.TimeoutException:
            return self._fail("unavailable", "SearXNG did not answer in time")
        except httpx.HTTPError:
            return self._fail("unavailable", START_HINT)
        if response.status_code == 403:
            return self._fail(
                "error", "SearXNG JSON format disabled (search.formats in settings.yml)"
            )
        if response.status_code != 200:
            return self._fail("error", f"SearXNG returned HTTP {response.status_code}")
        try:
            payload = response.json()
        except ValueError:
            payload = None
        if not isinstance(payload, dict):
            return self._fail("error", "SearXNG returned an unreadable response")
        results = payload.get("results", [])

        now = datetime.now(UTC)
        items: list[EvidenceItem] = []
        seen: set[str] = set()
        for r in results if isinstance(results, list) else []:
            if not isinstance(r, dict):
                continue
            url = safe_url(r.get("url"))
            title = clip(r.get("title"), 500)
            if not url or not title or url in seen:
                continue
            seen.add(url)
            engines = r.get("engines") or [r.get("engine")]
            names = [e for e in engines if isinstance(e, str)]
            items.append(
                EvidenceItem(
                    connector=self.name,
                    title=title,
                    url=url,
                    snippet=clip(r.get("content"), 1000),
                    published_at=_date(r.get("publishedDate")),
                    retrieved_at=now,
                    metrics={"engines": ", ".join(names)} if names else {},
                )
            )
            if len(items) == limit:
                break
        warnings = [] if items else ["SearXNG found no results"]
        return ConnectorResult(
            connector=self.name, status="success", items=items, warnings=warnings
        )

    def _fail(self, status: ConnectorStatus, warning: str) -> ConnectorResult:
        return ConnectorResult(connector=self.name, status=status, warnings=[warning])
