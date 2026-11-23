"""YouTube Data API v3 search (optional; needs YOUTUBE_API_KEY).

Without a key it reports "not_configured" and makes no request. The key travels in the
`X-Goog-Api-Key` header, never in the URL (URLs end up in logs and error strings), and
redirects are not followed so the header cannot be carried to another host. Messages
here are still fixed text only, never `str(exc)`.
"""

from datetime import UTC, datetime

import httpx
from pydantic import SecretStr

from app.research.http import clip
from app.research.types import ConnectorHealth, ConnectorResult, ConnectorStatus, EvidenceItem

SEARCH_URL = "https://www.googleapis.com/youtube/v3/search"
MAX_RESULTS = 10  # 1 quota unit per call regardless; keep responses small


def _date(value: object) -> datetime | None:
    if not isinstance(value, str):
        return None
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00")).astimezone(UTC)
    except ValueError:
        return None


class YouTubeConnector:
    name = "youtube"

    def __init__(self, client: httpx.Client, *, api_key: SecretStr) -> None:
        self._client = client
        self._key = api_key

    @property
    def configured(self) -> bool:
        return bool(self._key.get_secret_value())

    def health_check(self) -> ConnectorHealth:
        if not self.configured:
            return ConnectorHealth(
                name=self.name,
                status="not_configured",
                detail="Set YOUTUBE_API_KEY in .env to enable",
            )
        return ConnectorHealth(name=self.name, status="configured", detail="API key set")

    def search(self, query: str, *, geo: str, limit: int) -> ConnectorResult:
        if not self.configured:
            return self._fail("not_configured", "YouTube not configured (YOUTUBE_API_KEY)")
        try:
            response = self._client.get(
                SEARCH_URL,
                params={
                    "part": "snippet",
                    "q": query,
                    "type": "video",
                    "regionCode": geo,
                    "maxResults": str(min(limit, MAX_RESULTS)),
                },
                headers={"X-Goog-Api-Key": self._key.get_secret_value()},
                follow_redirects=False,
            )
        except httpx.TimeoutException:
            return self._fail("unavailable", "YouTube API did not answer in time")
        except httpx.HTTPError:
            return self._fail("unavailable", "YouTube API is not reachable")
        if response.status_code in (400, 401, 403):
            return self._fail(
                "error",
                "YouTube API refused the request (check key, API enabled, quota) "
                f"(HTTP {response.status_code})",
            )
        if response.status_code != 200:
            return self._fail("error", f"YouTube API returned HTTP {response.status_code}")
        try:
            payload = response.json()
        except ValueError:
            payload = None
        if not isinstance(payload, dict):
            return self._fail("error", "YouTube API returned an unreadable response")
        raw_items = payload.get("items", [])

        now = datetime.now(UTC)
        items: list[EvidenceItem] = []
        for it in raw_items if isinstance(raw_items, list) else []:
            ident = it.get("id") if isinstance(it, dict) else None
            snippet = it.get("snippet") if isinstance(it, dict) else None
            video_id = ident.get("videoId") if isinstance(ident, dict) else None
            if not isinstance(video_id, str) or not isinstance(snippet, dict):
                continue
            title = clip(snippet.get("title"), 500)
            if not title or not video_id.replace("-", "").replace("_", "").isalnum():
                continue
            channel = clip(snippet.get("channelTitle"), 100)
            items.append(
                EvidenceItem(
                    connector=self.name,
                    title=title,
                    url=f"https://www.youtube.com/watch?v={video_id}",
                    snippet=clip(snippet.get("description"), 1000),
                    published_at=_date(snippet.get("publishedAt")),
                    retrieved_at=now,
                    metrics={"channel": channel} if channel else {},
                )
            )
            if len(items) == limit:
                break
        return ConnectorResult(connector=self.name, status="success", items=items)

    def _fail(self, status: ConnectorStatus, warning: str) -> ConnectorResult:
        return ConnectorResult(connector=self.name, status=status, warnings=[warning])
