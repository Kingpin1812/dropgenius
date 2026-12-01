"""Orders for DropGenius analytics: read-only, with an API key, and no personal data."""

from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from tests.helpers import admin_headers
from tests.test_integration_api import key_headers, new_key
from tests.test_store import ORDERS, item, make_product, order

pytestmark = pytest.mark.integration

INTEGRATION_ORDERS = "/api/v1/integration/orders"
ADMIN_ORDERS = "/api/v1/admin/orders"
PERSONAL = ("Asha", "asha@example.com", "12 MG Road", "560001", "Bengaluru")


@pytest.fixture
def admin(client: TestClient, db_session: Session) -> dict[str, str]:
    return admin_headers(client, db_session)


@pytest.fixture
def shop(client: TestClient, db_session: Session, admin: dict[str, str]) -> dict[str, Any]:
    fan = make_product(db_session, sku="FAN-001", price="999.00", stock=20)
    lamp = make_product(db_session, sku="LAMP-1", price="499.50", stock=20)
    placed = [order(client, [item(fan, 2), item(lamp, 1)]).json() for _ in range(4)]
    for p in placed[:3]:
        r = client.post(f"{ORDERS}/{p['order']['id']}/pay", headers={"X-Order-Token": p["token"]})
        assert r.status_code == 200, r.text
    client.post(f"{ADMIN_ORDERS}/{placed[1]['order']['id']}/ship", headers=admin)
    client.post(f"{ADMIN_ORDERS}/{placed[2]['order']['id']}/cancel", headers=admin)
    return {"placed": placed, "key": key_headers(new_key(client, admin, "read")["key"])}


def test_orders_have_no_personal_data(client: TestClient, shop: dict[str, Any]) -> None:
    r = client.get(INTEGRATION_ORDERS, headers=shop["key"])
    assert r.status_code == 200, r.text
    text = r.text
    for value in PERSONAL:
        assert value not in text
    order_out = r.json()["orders"][0]
    assert set(order_out) == {
        "id",
        "status",
        "currency",
        "total",
        "country",
        "created_at",
        "paid_at",
        "shipped_at",
        "cancelled_at",
        "updated_at",
        "items",
    }
    assert set(order_out["items"][0]) == {
        "product_id",
        "sku",
        "name",
        "unit_price",
        "quantity",
        "line_total",
    }


def test_statuses_totals_and_items(client: TestClient, shop: dict[str, Any]) -> None:
    orders = client.get(INTEGRATION_ORDERS, headers=shop["key"]).json()["orders"]
    assert sorted(o["status"] for o in orders) == ["cancelled", "paid", "pending", "shipped"]
    assert {o["total"] for o in orders} == {"2497.50"}
    lines = {
        (i["sku"], i["unit_price"], i["quantity"], i["line_total"]) for i in orders[0]["items"]
    }
    assert lines == {("FAN-001", "999.00", 2, "1998.00"), ("LAMP-1", "499.50", 1, "499.50")}
    assert all(o["country"] == "IN" and o["currency"] == "INR" for o in orders)


def test_pages_with_a_cursor(client: TestClient, shop: dict[str, Any]) -> None:
    first = client.get(INTEGRATION_ORDERS, headers=shop["key"], params={"limit": 3}).json()
    assert len(first["orders"]) == 3 and first["next_cursor"]
    rest = client.get(
        INTEGRATION_ORDERS,
        headers=shop["key"],
        params={"limit": 3, "cursor": first["next_cursor"]},
    ).json()
    assert len(rest["orders"]) == 1 and rest["next_cursor"] is None
    ids = [o["id"] for o in first["orders"] + rest["orders"]]
    assert len(set(ids)) == 4


def test_updated_since_filters(client: TestClient, shop: dict[str, Any]) -> None:
    later = (datetime.now(UTC) + timedelta(minutes=5)).isoformat()
    r = client.get(INTEGRATION_ORDERS, headers=shop["key"], params={"updated_since": later})
    assert r.json() == {"orders": [], "next_cursor": None}


def test_bad_cursor_is_422(client: TestClient, shop: dict[str, Any]) -> None:
    r = client.get(INTEGRATION_ORDERS, headers=shop["key"], params={"cursor": "not-a-cursor"})
    assert r.status_code == 422


def test_needs_a_key(client: TestClient, shop: dict[str, Any]) -> None:
    assert client.get(INTEGRATION_ORDERS).status_code == 401
