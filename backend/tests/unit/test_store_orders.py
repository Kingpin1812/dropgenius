"""Reading DropShop orders for analytics (Phase 11a): typed, Decimal money, safe errors."""

from datetime import UTC, datetime
from decimal import Decimal
from typing import Any

import httpx
import pytest

from app.stores.base import StoreAuthError, StoreRejected, StoreUnavailable
from tests.unit.test_store_adapter import KEY, adapter

ORDER = {
    "id": "5a1e4c1a-1111-4222-8333-444455556666",
    "status": "paid",
    "currency": "INR",
    "total": "2497.50",
    "country": "IN",
    "created_at": "2026-12-01T10:00:00+00:00",
    "paid_at": "2026-12-01T10:05:00+00:00",
    "shipped_at": None,
    "cancelled_at": None,
    "updated_at": "2026-12-01T10:05:00+00:00",
    "items": [
        {
            "product_id": "7d1e4c1a-1111-4222-8333-444455556666",
            "sku": "DG-FAN",
            "name": "Neck fan",
            "unit_price": "999.00",
            "quantity": 2,
            "line_total": "1998.00",
        },
        {
            "product_id": None,
            "sku": "LAMP-1",
            "name": "Lamp",
            "unit_price": "499.50",
            "quantity": 1,
            "line_total": "499.50",
        },
    ],
}


def test_orders_are_read_and_typed() -> None:
    seen: dict[str, Any] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["path"], seen["params"] = request.url.path, dict(request.url.params)
        assert request.headers["authorization"] == f"Bearer {KEY}"
        return httpx.Response(200, json={"orders": [ORDER], "next_cursor": "abc"})

    since = datetime(2026, 12, 1, tzinfo=UTC)
    page = adapter(handler).list_orders(updated_since=since, cursor="xyz", limit=50)
    assert seen["path"] == "/api/v1/integration/orders"
    assert seen["params"] == {"updated_since": since.isoformat(), "cursor": "xyz", "limit": "50"}
    assert page.next_cursor == "abc"
    order = page.orders[0]
    assert (order.status, order.total, order.currency) == ("paid", Decimal("2497.50"), "INR")
    assert order.items[0].line_total == Decimal("1998.00") and order.items[1].product_id is None
    assert order.paid_at == datetime(2026, 12, 1, 10, 5, tzinfo=UTC)


def test_malformed_orders_are_a_rejection() -> None:
    bad = {**ORDER, "total": "lots"}
    with pytest.raises(StoreRejected):
        adapter(
            lambda r: httpx.Response(200, json={"orders": [bad], "next_cursor": None})
        ).list_orders()


def test_bad_key_and_unreachable() -> None:
    with pytest.raises(StoreAuthError):
        adapter(lambda r: httpx.Response(401, json={})).list_orders()

    def down(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("refused", request=request)

    with pytest.raises(StoreUnavailable) as exc:
        adapter(down).list_orders()
    assert "listing" not in exc.value.message and KEY not in exc.value.message


def test_a_read_timeout_is_just_unavailable() -> None:
    def slow(request: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("slow", request=request)

    with pytest.raises(StoreUnavailable) as exc:
        adapter(slow).list_orders()
    assert exc.value.message == "Can't read orders from DropShop right now"


def test_naive_times_and_odd_values_are_rejected() -> None:
    naive = {**ORDER, "updated_at": "2026-12-01T10:05:00"}
    bad_currency = {**ORDER, "currency": "RUPEE"}
    for bad in (naive, bad_currency):
        page = {"orders": [bad], "next_cursor": None}
        with pytest.raises(StoreRejected):
            adapter(lambda r, page=page: httpx.Response(200, json=page)).list_orders()


def test_an_old_dropshop_without_the_endpoint_says_so() -> None:
    # Review finding: a 404 said "DropShop refused the listing".
    with pytest.raises(StoreRejected) as exc:
        adapter(lambda r: httpx.Response(404, json={"detail": "Not Found"})).list_orders()
    assert exc.value.message == "DropShop did not list its orders: is DropShop up to date?"
