from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from dropshop.models import Product
from tests.helpers import admin_headers
from tests.test_store import CUSTOMER, item, make_product

pytestmark = pytest.mark.integration

ADMIN = "/api/v1/admin/orders"


@pytest.fixture
def admin(client: TestClient, db_session: Session) -> dict[str, str]:
    return admin_headers(client, db_session)


def place(client: TestClient, product: Product, quantity: int = 2) -> Any:
    r = client.post(
        "/api/v1/store/orders", json={"items": [item(product, quantity)], "customer": CUSTOMER}
    )
    assert r.status_code == 201, r.text
    return r.json()


def pay(client: TestClient, placed: Any) -> None:
    r = client.post(
        f"/api/v1/store/orders/{placed['order']['id']}/pay",
        headers={"X-Order-Token": placed["token"]},
    )
    assert r.status_code == 200, r.text


def test_list_and_detail(client: TestClient, admin: dict[str, str], db_session: Session) -> None:
    fan = make_product(db_session)
    first, second = place(client, fan, 1), place(client, fan, 1)
    pay(client, second)
    listed = client.get(ADMIN, headers=admin).json()
    assert [o["id"] for o in listed] == [second["order"]["id"], first["order"]["id"]]
    paid = client.get(ADMIN, headers=admin, params={"status": "paid"}).json()
    assert [o["id"] for o in paid] == [second["order"]["id"]]
    detail = client.get(f"{ADMIN}/{first['order']['id']}", headers=admin).json()
    assert (detail["customer_name"], detail["city"]) == ("Asha Rao", "Bengaluru")


def test_ship_only_paid(client: TestClient, admin: dict[str, str], db_session: Session) -> None:
    fan = make_product(db_session)
    placed = place(client, fan)
    url = f"{ADMIN}/{placed['order']['id']}/ship"
    refused = client.post(url, headers=admin)
    assert (refused.status_code, refused.json()) == (
        409,
        {"detail": "Cannot ship an order that is not paid"},
    )
    pay(client, placed)
    shipped = client.post(url, headers=admin).json()
    assert shipped["status"] == "shipped" and shipped["shipped_at"] is not None


def test_cancel_restocks(client: TestClient, admin: dict[str, str], db_session: Session) -> None:
    fan = make_product(db_session, stock=5)
    placed = place(client, fan, 2)
    db_session.refresh(fan)
    assert fan.stock == 3
    cancelled = client.post(f"{ADMIN}/{placed['order']['id']}/cancel", headers=admin).json()
    assert cancelled["status"] == "cancelled" and cancelled["cancelled_at"] is not None
    db_session.refresh(fan)
    assert fan.stock == 5


def test_cannot_cancel_shipped(
    client: TestClient, admin: dict[str, str], db_session: Session
) -> None:
    fan = make_product(db_session)
    placed = place(client, fan)
    pay(client, placed)
    client.post(f"{ADMIN}/{placed['order']['id']}/ship", headers=admin)
    r = client.post(f"{ADMIN}/{placed['order']['id']}/cancel", headers=admin)
    assert (r.status_code, r.json()) == (
        409,
        {"detail": "Cannot cancel a shipped or cancelled order"},
    )
    again = client.post(f"{ADMIN}/{placed['order']['id']}/cancel", headers=admin)
    assert again.status_code == 409


def test_delete_product_keeps_order_history(
    client: TestClient, admin: dict[str, str], db_session: Session
) -> None:
    fan = make_product(db_session)
    placed = place(client, fan, 2)
    assert client.delete(f"/api/v1/admin/products/{fan.id}", headers=admin).status_code == 204
    detail = client.get(f"{ADMIN}/{placed['order']['id']}", headers=admin).json()
    assert detail["items"] == [
        {
            "sku": "FAN-001",
            "name": "Neck fan FAN-001",
            "unit_price": "999.00",
            "quantity": 2,
            "line_total": "1998.00",
        }
    ]
    cancelled = client.post(f"{ADMIN}/{placed['order']['id']}/cancel", headers=admin)
    assert cancelled.status_code == 200  # nothing to restock: the product is gone


def test_unknown_order_404(client: TestClient, admin: dict[str, str]) -> None:
    r = client.get(f"{ADMIN}/00000000-0000-4000-8000-000000000000", headers=admin)
    assert (r.status_code, r.json()) == (404, {"detail": "Order not found"})


def test_requires_admin(client: TestClient) -> None:
    assert client.get(ADMIN).status_code == 401
