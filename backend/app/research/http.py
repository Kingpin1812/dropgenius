"""HTTP client and sanitising helpers for research connectors."""

from urllib.parse import urlsplit

import httpx

from app.core.config import Settings
from app.guardrails.untrusted import sanitize_untrusted

USER_AGENT = "DropGeniusResearch/0.1"
MAX_URL_CHARS = 1000


def make_http_client(settings: Settings) -> httpx.Client:
    """One shared client: bounded timeout, generic User-Agent, limited redirects."""
    return httpx.Client(
        timeout=settings.research_http_timeout_seconds,
        headers={"User-Agent": USER_AGENT},
        follow_redirects=True,
        max_redirects=5,
    )


def safe_url(url: str | None) -> str | None:
    """Keep only absolute http(s) URLs with a host; anything else becomes None."""
    if not url or len(url) > MAX_URL_CHARS:
        return None
    parts = urlsplit(url.strip())
    if parts.scheme not in ("http", "https") or not parts.netloc or not parts.hostname:
        return None
    return url.strip()


def clip(text: str | None, limit: int) -> str | None:
    """Sanitise untrusted text and cap its length; empty results become None."""
    if text is None:
        return None
    return sanitize_untrusted(text, limit) or None
