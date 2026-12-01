"""DropShop store adapter against a fake HTTP transport (no network)."""

import json
from decimal import Decimal
from typing import Any

import httpx
import pytest

from app.stores.base import ListingPayload, StoreAuthError, StoreRejected, StoreUnavailable
from app.stores.dropshop import DropShopAdapter

BASE = "http://127.0.0.1:8020"
KEY = "dsk_secret-key-value"
LISTING = ListingPayload(
    sku="DG-0F1E2D3C",
    name="Neck fan",
    description="Quiet USB fan",
    price=Decimal("1299.00"),
    stock=10,
    image_url=None,
)
PRODUCT = {
    "id": "7d1e4c1a-1111-4222-8333-444455556666",
    "sku": "DG-0F1E2D3C",
    "name": "Neck fan",
    "price": "1299.00",
    "status": "draft",
}


def adapter(handler: Any) -> DropShopAdapter:
    return DropShopAdapter(BASE, KEY, httpx.Client(transport=httpx.MockTransport(handler)))


def test_health_reports_scope_and_currency() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.path == "/api/v1/integration/me"
        assert request.headers["authorization"] == f"Bearer {KEY}"
        return httpx.Response(
            200, json={"name": "DropGenius", "scope": "read_write", "currency": "INR"}
        )

    health = adapter(handler).health_check()
    assert (health.configured, health.reachable, health.scope, health.currency) == (
        True,
        True,
        "read_write",
        "INR",
    )


def test_health_unreachable_is_not_an_exception() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("refused", request=request)

    health = adapter(handler).health_check()
    assert (health.reachable, health.message) == (False, "Can't reach DropShop")


def test_health_with_a_bad_key() -> None:
    health = adapter(
        lambda r: httpx.Response(401, json={"detail": "Invalid API key"})
    ).health_check()
    assert (health.reachable, health.message) == (True, "The DropShop key is not valid")


def test_bad_key_is_auth_error() -> None:
    with pytest.raises(StoreAuthError, match="not valid"):
        adapter(lambda r: httpx.Response(401, json={})).create_draft(LISTING)


def test_read_only_key_cannot_create() -> None:
    with pytest.raises(StoreAuthError, match="read-only"):
        adapter(lambda r: httpx.Response(403, json={})).create_draft(LISTING)


def test_create_sends_bearer_key_and_never_a_status() -> None:
    # DropShop makes every integration product a draft and refuses a status field.
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(201, json=PRODUCT)

    product, existed = adapter(handler).create_draft(LISTING)
    assert (product.id, product.sku, product.price, existed) == (
        PRODUCT["id"],
        "DG-0F1E2D3C",
        Decimal("1299.00"),
        False,
    )
    (request,) = seen
    assert (request.method, request.url.path) == ("POST", "/api/v1/integration/products")
    assert json.loads(request.content) == {
        "sku": "DG-0F1E2D3C",
        "name": "Neck fan",
        "description": "Quiet USB fan",
        "price": "1299.00",
        "stock": 10,
        "image_url": None,
    }


def test_duplicate_sku_links_existing_product() -> None:
    calls: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(f"{request.method} {request.url.path}?{request.url.query.decode()}")
        if request.method == "POST":
            return httpx.Response(
                409, json={"detail": {"code": "duplicate_sku", "product_id": PRODUCT["id"]}}
            )
        return httpx.Response(200, json=[OURS])  # exactly our own draft

    product, existed = adapter(handler).create_draft(LISTING)
    assert (product.id, existed) == (PRODUCT["id"], True)
    assert calls == [
        "POST /api/v1/integration/products?",
        "GET /api/v1/integration/products?sku=DG-0F1E2D3C",
    ]


def test_find_by_sku_none_when_absent() -> None:
    assert adapter(lambda r: httpx.Response(200, json=[])).find_by_sku("DG-NONE") is None


@pytest.mark.parametrize("status", [400, 404, 422, 500])
def test_other_errors_are_rejections(status: int) -> None:
    with pytest.raises(StoreRejected, match="DropShop refused the listing"):
        adapter(lambda r: httpx.Response(status, json={"detail": "x"})).create_draft(LISTING)


def test_timeout_is_unavailable() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("slow", request=request)

    # A request that went out without an answer may have arrived: never "not sent".
    with pytest.raises(StoreUnavailable, match="may have been created"):
        adapter(handler).create_draft(LISTING)


def test_unexpected_body_is_a_rejection() -> None:
    with pytest.raises(StoreRejected):
        adapter(lambda r: httpx.Response(201, json={"id": 5})).create_draft(LISTING)


def test_errors_never_contain_the_key() -> None:
    for handler in (
        lambda r: httpx.Response(401, json={"detail": KEY}),
        lambda r: httpx.Response(500, text=KEY),
    ):
        with pytest.raises(Exception) as caught:
            adapter(handler).create_draft(LISTING)
        assert KEY not in str(caught.value)
    assert KEY not in repr(adapter(lambda r: httpx.Response(200, json=[])))


# --- Final review fixes ------------------------------------------------------------------

OURS = {
    **PRODUCT,
    "description": "Quiet USB fan",
    "stock": 10,
    "image_url": None,
    "source": "integration",
}


def conflict_then(found: list[dict[str, Any]]) -> Any:
    def handler(request: httpx.Request) -> httpx.Response:
        if request.method == "POST":
            return httpx.Response(
                409, json={"detail": {"code": "duplicate_sku", "product_id": PRODUCT["id"]}}
            )
        return httpx.Response(200, json=found)

    return handler


@pytest.mark.parametrize(
    "other",
    [
        {"source": "admin"},  # the shop admin made it by hand
        {"status": "published"},  # already visible to shoppers
        {"price": "5.00"},  # a different product
        {"name": "Desk lamp"},
        {"stock": 3},
    ],
)
def test_duplicate_sku_never_links_a_different_product(other: dict[str, Any]) -> None:
    with pytest.raises(StoreRejected, match="Another DropShop product already uses this SKU"):
        adapter(conflict_then([{**OURS, **other}])).create_draft(LISTING)


def test_duplicate_sku_links_only_the_same_draft() -> None:
    product, existed = adapter(conflict_then([OURS])).create_draft(LISTING)
    assert (product.id, product.source, existed) == (PRODUCT["id"], "integration", True)


def test_timeout_after_sending_checks_whether_it_was_created() -> None:
    calls: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(request.method)
        if request.method == "POST":
            raise httpx.ReadTimeout("slow", request=request)  # DropShop may have saved it
        return httpx.Response(200, json=[OURS])

    product, existed = adapter(handler).create_draft(LISTING)
    assert (product.id, existed, calls) == (PRODUCT["id"], True, ["POST", "GET"])


def test_timeout_and_not_created_is_not_sent() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if request.method == "POST":
            raise httpx.ReadTimeout("slow", request=request)
        return httpx.Response(200, json=[])

    with pytest.raises(StoreUnavailable, match="Can't reach DropShop"):
        adapter(handler).create_draft(LISTING)


def test_timeout_and_no_answer_at_all_is_uncertain() -> None:
    from app.stores.base import StoreUncertain

    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("slow", request=request)

    with pytest.raises(StoreUncertain, match="may have been created"):
        adapter(handler).create_draft(LISTING)


def test_connect_error_is_certainly_not_sent() -> None:
    calls: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(request.method)
        raise httpx.ConnectError("refused", request=request)

    with pytest.raises(StoreUnavailable, match="Can't reach DropShop") as caught:
        adapter(handler).create_draft(LISTING)
    from app.stores.base import StoreUncertain

    assert not isinstance(caught.value, StoreUncertain) and calls == ["POST"]


@pytest.mark.parametrize(
    "response",
    [
        httpx.Response(201, text="<html>proxy page</html>"),
        httpx.Response(302, headers={"location": "http://elsewhere/"}),
        httpx.Response(204),
    ],
)
def test_unexpected_answers_are_rejections(response: httpx.Response) -> None:
    with pytest.raises(StoreRejected):
        adapter(lambda r: response).create_draft(LISTING)


def test_health_with_an_unexpected_answer_is_not_a_crash() -> None:
    health = adapter(lambda r: httpx.Response(200, text="<html>")).health_check()
    assert (health.reachable, health.message) == (True, "DropShop sent an unexpected answer")
