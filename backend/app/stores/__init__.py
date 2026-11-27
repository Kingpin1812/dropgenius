"""Store adapters (DropShop now; others later behind the same interface)."""

from typing import Literal

import httpx

from app.core.config import Settings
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
