"""Count and time every call to an external provider made through an httpx client.

The provider label comes from a fixed host map (unknown hosts are "other"), and the status
is a bounded class (2xx, 401, 403, 429, 5xx, timeout...), so labels never carry URLs.
"""

import time
from urllib.parse import urlsplit

import httpx

from app.observability.metrics import record_provider_call, status_class

KNOWN_HOSTS = {
    "trends.google.com": "google_trends",
    "www.googleapis.com": "youtube",
    "youtube.googleapis.com": "youtube",
    "api.telegram.org": "telegram",
}


def host_map(*, searxng_base_url: str) -> dict[str, str]:
    hosts = dict(KNOWN_HOSTS)
    searxng = (urlsplit(searxng_base_url).hostname or "").lower()
    port = urlsplit(searxng_base_url).port
    if searxng:
        hosts[f"{searxng}:{port}" if port else searxng] = "searxng"
    return hosts


def provider_for(url: httpx.URL, hosts: dict[str, str]) -> str:
    host = (url.host or "").lower()
    with_port = f"{host}:{url.port}" if url.port else host
    return hosts.get(with_port) or hosts.get(host) or "other"


class ObservedTransport(httpx.BaseTransport):
    """Wraps a transport; records provider metrics and the Observer's event log."""

    def __init__(self, inner: httpx.BaseTransport, hosts: dict[str, str]) -> None:
        self._inner = inner
        self._hosts = hosts

    def handle_request(self, request: httpx.Request) -> httpx.Response:
        provider = provider_for(request.url, self._hosts)
        started = time.perf_counter()
        try:
            response = self._inner.handle_request(request)
        except httpx.TimeoutException:
            record_provider_call(provider, "timeout", time.perf_counter() - started)
            raise
        except httpx.TransportError:
            record_provider_call(provider, "connection_error", time.perf_counter() - started)
            raise
        record_provider_call(
            provider, status_class(response.status_code), time.perf_counter() - started
        )
        return response

    def close(self) -> None:
        self._inner.close()
