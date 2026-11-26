"""Store adapters (DropShop now; others later behind the same interface)."""

import httpx

from app.core.config import Settings
from app.stores.base import StoreAdapter
from app.stores.dropshop import DropShopAdapter


def make_store(settings: Settings, client: httpx.Client) -> StoreAdapter | None:
    """The configured store, or None when no DropShop key is set (not connected)."""
    key = settings.dropshop_api_key.get_secret_value()
    if not key:
        return None
    return DropShopAdapter(settings.dropshop_api_url, key, client)
