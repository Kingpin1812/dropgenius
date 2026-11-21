"""Live research connector checks. Each skips when its service or key is unavailable."""

import pytest

from app.core.config import Settings
from app.research.connectors.searxng import SearxngConnector
from app.research.http import make_http_client

pytestmark = pytest.mark.integration


def test_searxng_live_search() -> None:
    settings = Settings()
    with make_http_client(settings) as client:
        connector = SearxngConnector(client, base_url=settings.searxng_base_url)
        if connector.health_check().status != "available":
            pytest.skip("SearXNG not running (docker compose --profile research up -d)")
        result = connector.search("portable neck fan", geo="IN", limit=5)
    assert result.status == "success", result.warnings
    if not result.items:
        # SearXNG answered correctly but its upstream engines returned nothing (rate limits).
        pytest.skip("SearXNG engines returned no results right now (external rate limits)")
    assert all(i.url.startswith(("http://", "https://")) for i in result.items)
