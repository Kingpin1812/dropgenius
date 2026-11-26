import uuid
from decimal import Decimal
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from dropshop.models import Order, Product
from dropshop.schemas import OrderIn, OrderOut

pytestmark = pytest.mark.integration

ORDERS = "/api/v1/store/orders"
CUSTOMER = {
    "name": "Asha Rao",
    "email": "asha@example.com",
    "address_line": "12 MG Road",
    "city": "Bengaluru",
    "postal_code": "560001",
    "country": "IN",
}


def make_product(
    db: Session,
    *,
    sku: str = "FAN-001",
    price: str = "999.00",
    stock: int = 5,
    status: str = "published",
) -> Product:
    product = Product(
        sku=sku, name=f"Neck fan {sku}", price=Decimal(price), stock=stock, status=status
    )
    db.add(product)
    db.flush()
    return product


def order(client: TestClient, items: list[dict[str, Any]], **extra: Any) -> Any:
    return client.post(ORDERS, json={"items": items, "customer": CUSTOMER, **extra})


def item(product: Product, quantity: int) -> dict[str, Any]:
    return {"product_id": str(product.id), "quantity": quantity}


def test_catalog_shows_published_only(client: TestClient, db_session: Session) -> None:
    shown = make_product(db_session, sku="A-1")
    hidden = make_product(db_session, sku="A-2", status="draft")
    listed = client.get("/api/v1/store/products").json()
    assert [p["id"] for p in listed] == [str(shown.id)]
    assert set(listed[0]) == {
        "id",
        "name",
        "description",
        "price",
        "currency",
        "stock",
        "image_url",
    }
    assert client.get(f"/api/v1/store/products/{shown.id}").json()["price"] == "999.00"
    assert client.get(f"/api/v1/store/products/{hidden.id}").status_code == 404


def test_place_order_snapshots_prices_and_decrements_stock(
    client: TestClient, db_session: Session
) -> None:
    fan = make_product(db_session)
    r = order(client, [item(fan, 2)])
    assert r.status_code == 201, r.text
    body = r.json()
    assert set(body) == {"order", "token"} and len(body["token"]) >= 40
    placed = body["order"]
    assert (placed["status"], placed["total"], placed["currency"]) == ("pending", "1998.00", "INR")
    assert placed["items"] == [
        {
            "sku": "FAN-001",
            "name": "Neck fan FAN-001",
            "unit_price": "999.00",
            "quantity": 2,
            "line_total": "1998.00",
        }
    ]
    db_session.refresh(fan)
    assert fan.stock == 3
    fan.price = Decimal("1299.00")  # a later price change does not alter the order
    db_session.flush()
    again = client.get(f"{ORDERS}/{placed['id']}", headers={"X-Order-Token": body["token"]})
    assert again.json()["total"] == "1998.00"


def test_duplicate_lines_are_merged(client: TestClient, db_session: Session) -> None:
    fan = make_product(db_session)
    placed = order(client, [item(fan, 1), item(fan, 2)]).json()["order"]
    assert [(i["quantity"], i["line_total"]) for i in placed["items"]] == [(3, "2997.00")]
    too_many = order(client, [item(fan, 6), item(fan, 6)])
    assert too_many.status_code == 422  # merged quantity above 10


def test_client_cannot_send_prices(client: TestClient, db_session: Session) -> None:
    fan = make_product(db_session)
    r = client.post(
        ORDERS, json={"items": [{**item(fan, 1), "price": "1.00"}], "customer": CUSTOMER}
    )
    assert r.status_code == 422
    assert order(client, [item(fan, 1)], total="1.00").status_code == 422


def test_out_of_stock_409_and_nothing_reserved(client: TestClient, db_session: Session) -> None:
    fan = make_product(db_session, stock=1)
    r = order(client, [item(fan, 2)])
    assert r.status_code == 409
    assert r.json() == {
        "detail": {"code": "out_of_stock", "message": "Only 1 left of Neck fan FAN-001"}
    }
    db_session.refresh(fan)
    assert fan.stock == 1
    assert db_session.scalar(select(func.count()).select_from(Order)) == 0


def test_order_refuses_unpublished_or_missing_product(
    client: TestClient, db_session: Session
) -> None:
    draft = make_product(db_session, status="draft")
    r = order(client, [item(draft, 1)])
    assert (r.status_code, r.json()["detail"]) == (
        409,
        {"code": "not_available", "message": "Neck fan FAN-001 is no longer available"},
    )
    missing = order(client, [{"product_id": str(uuid.uuid4()), "quantity": 1}])
    assert (missing.status_code, missing.json()["detail"]) == (
        409,
        {"code": "not_available", "message": "A product in your cart is no longer available"},
    )


def test_order_needs_its_token(client: TestClient, db_session: Session) -> None:
    fan = make_product(db_session)
    placed = order(client, [item(fan, 1)]).json()
    url = f"{ORDERS}/{placed['order']['id']}"
    for headers in ({}, {"X-Order-Token": "wrong"}):
        got = client.get(url, headers=headers)
        assert (got.status_code, got.json()) == (404, {"detail": "Order not found"})
        assert client.post(f"{url}/pay", headers=headers).status_code == 404
    assert client.get(url, headers={"X-Order-Token": placed["token"]}).status_code == 200


def test_pay_test_mode(client: TestClient, db_session: Session) -> None:
    fan = make_product(db_session)
    placed = order(client, [item(fan, 1)]).json()
    url = f"{ORDERS}/{placed['order']['id']}/pay"
    headers = {"X-Order-Token": placed["token"]}
    paid = client.post(url, headers=headers)
    assert paid.status_code == 200, paid.text
    assert paid.json()["status"] == "paid" and paid.json()["paid_at"] is not None
    again = client.post(url, headers=headers)
    assert (again.status_code, again.json()["paid_at"]) == (200, paid.json()["paid_at"])


def test_cancelled_order_cannot_be_paid(client: TestClient, db_session: Session) -> None:
    fan = make_product(db_session)
    placed = order(client, [item(fan, 1)]).json()
    db_session.get(Order, uuid.UUID(placed["order"]["id"])).status = "cancelled"  # type: ignore[union-attr]
    db_session.flush()
    r = client.post(
        f"{ORDERS}/{placed['order']['id']}/pay", headers={"X-Order-Token": placed["token"]}
    )
    assert (r.status_code, r.json()) == (409, {"detail": "This order can no longer be paid"})


@pytest.mark.parametrize(
    "customer",
    [
        {**CUSTOMER, "email": "not-an-email"},
        {**CUSTOMER, "country": "India"},
        {**CUSTOMER, "postal_code": "<script>"},
        {**CUSTOMER, "name": ""},
        {**CUSTOMER, "card_number": "4242424242424242"},
    ],
)
def test_customer_validation(
    client: TestClient, db_session: Session, customer: dict[str, Any]
) -> None:
    fan = make_product(db_session)
    r = client.post(ORDERS, json={"items": [item(fan, 1)], "customer": customer})
    assert r.status_code == 422


def test_no_payment_fields_exist() -> None:
    names = set(OrderIn.model_fields) | set(OrderOut.model_fields)
    names |= set(OrderIn.model_fields["customer"].annotation.model_fields)  # type: ignore[union-attr]
    assert not [n for n in names if any(w in n for w in ("card", "cvv", "iban", "account"))]


def test_order_creation_is_rate_limited(client: TestClient, db_session: Session) -> None:
    fan = make_product(db_session, stock=100)
    for _ in range(10):
        assert order(client, [item(fan, 1)]).status_code == 201
    r = order(client, [item(fan, 1)])
    assert (r.status_code, r.json()) == (429, {"detail": "Too many orders. Try again in a minute."})
