"""HTTP client and sanitising helpers for research connectors."""

import logging
from urllib.parse import urlsplit

import httpx

from app.core.config import Settings
from app.guardrails.untrusted import sanitize_untrusted
from app.observability.providers import ObservedTransport, host_map
from app.observability.telemetry import instrument_http_client

USER_AGENT = "DropGeniusResearch/0.1"
MAX_URL_CHARS = 1000

# At INFO, httpx logs every request URL. Keep it quiet even if app logging is turned up.
for _name in ("httpx", "httpcore"):
    logging.getLogger(_name).setLevel(logging.WARNING)


def make_http_client(settings: Settings) -> httpx.Client:
    """One shared client: bounded timeout, generic User-Agent, limited redirects.
    Every call is counted per provider (Prometheus) and traced (OpenTelemetry)."""
    hosts = host_map(searxng_base_url=settings.searxng_base_url)
    client = httpx.Client(
        timeout=settings.research_http_timeout_seconds,
        headers={"User-Agent": USER_AGENT},
        follow_redirects=True,
        max_redirects=5,
        transport=ObservedTransport(httpx.HTTPTransport(), hosts),
    )
    instrument_http_client(client)
    return client


def safe_url(url: object) -> str | None:
    """Keep only absolute http(s) URLs with a host; anything else (incl. non-text) is None."""
    if not isinstance(url, str) or not url or len(url) > MAX_URL_CHARS:
        return None
    parts = urlsplit(url.strip())
    if parts.scheme not in ("http", "https") or not parts.netloc or not parts.hostname:
        return None
    return url.strip()


def clip(text: object, limit: int) -> str | None:
    """Sanitise untrusted text and cap its length; empty or non-text values become None."""
    if not isinstance(text, str):
        return None
    return sanitize_untrusted(text, limit) or None
