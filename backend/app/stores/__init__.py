"""Store adapters (DropShop now; others later behind the same interface)."""

from typing import Literal

import httpx

from app.core.config import Settings
from app.observability.providers import ObservedTransport
from app.observability.telemetry import instrument_http_client
from app.stores.base import StoreAdapter
from app.stores.dropshop import DropShopAdapter


def writes_mode(settings: Settings) -> Literal["live", "dry_run"]:
    """Live only when external writes are enabled AND dry run is off."""
    return "live" if settings.external_writes_enabled and not settings.dry_run else "dry_run"


def make_store(settings: Settings, client: httpx.Client) -> StoreAdapter | None:
    """The configured store, or None when no DropShop key is set (not connected)."""
    key = settings.dropshop_api_key.get_secret_value()
    if not key:
        return None
    return DropShopAdapter(settings.dropshop_api_url, key, client)


def make_store_client(settings: Settings) -> httpx.Client:
    """The HTTP client for the store: no redirects, every call counted as provider
    "dropshop" (Prometheus, Observer) and traced (OpenTelemetry)."""
    url = httpx.URL(settings.dropshop_api_url)
    host = (url.host or "").lower()
    hosts = {f"{host}:{url.port}" if url.port else host: "dropshop"}
    client = httpx.Client(
        follow_redirects=False, transport=ObservedTransport(httpx.HTTPTransport(), hosts)
    )
    instrument_http_client(client)
    return client
