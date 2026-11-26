"""Regression tests for the Phase 7a final review findings."""

import threading
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine, delete, select
from sqlalchemy.orm import Session

from dropshop.models import Order, Product
from dropshop.schemas import ProductIn
from dropshop.services import products
from tests.helpers import admin_headers
from tests.test_store import CUSTOMER, item, make_product

pytestmark = pytest.mark.integration

FAN = {"sku": "FAN-001", "name": "Neck fan", "price": "999.00", "stock": 5}


@pytest.fixture
def admin(client: TestClient, db_session: Session) -> dict[str, str]:
    return admin_headers(client, db_session)


def key(client: TestClient, admin: dict[str, str], scope: str = "read_write") -> dict[str, str]:
    made = client.post("/api/v1/admin/api-keys", headers=admin, json={"name": "DG", "scope": scope})
    return {"Authorization": f"Bearer {made.json()['key']}"}


# 1. An integration key never publishes, and never changes products it did not add.


def test_integration_cannot_publish(client: TestClient, admin: dict[str, str]) -> None:
    k = key(client, admin)
    r = client.post("/api/v1/integration/products", headers=k, json={**FAN, "status": "published"})
    assert r.status_code == 422
    made = client.post("/api/v1/integration/products", headers=k, json=FAN)
    assert made.status_code == 201 and made.json()["status"] == "draft"


def test_integration_cannot_change_admin_products(
    client: TestClient, admin: dict[str, str]
) -> None:
    own = client.post("/api/v1/admin/products", headers=admin, json={**FAN, "status": "published"})
    k = key(client, admin)
    r = client.put(
        f"/api/v1/integration/products/{own.json()['id']}",
        headers=k,
        json={**FAN, "price": "1.00", "version": own.json()["version"]},
    )
    assert (r.status_code, r.json()) == (
        409,
        {"detail": "Only drafts added through the API can be changed"},
    )


def test_integration_cannot_change_a_published_product(
    client: TestClient, admin: dict[str, str]
) -> None:
    k = key(client, admin)
    made = client.post("/api/v1/integration/products", headers=k, json=FAN).json()
    published = client.put(
        f"/api/v1/admin/products/{made['id']}",
        headers=admin,
        json={**FAN, "status": "published", "version": made["version"]},
    ).json()
    r = client.put(
        f"/api/v1/integration/products/{made['id']}",
        headers=k,
        json={**FAN, "price": "1.00", "version": published["version"]},
    )
    assert r.status_code == 409


# 2. Saving a product with an old copy never overwrites newer stock.


def test_stale_save_is_refused(
    client: TestClient, admin: dict[str, str], db_session: Session
) -> None:
    made = client.post("/api/v1/admin/products", headers=admin, json={**FAN, "status": "published"})
    opened = made.json()  # the admin opens the edit page: stock 5
    sale = client.post(
        "/api/v1/store/orders",
        json={"items": [{"product_id": opened["id"], "quantity": 2}], "customer": CUSTOMER},
    )
    assert sale.status_code == 201
    stale = client.put(
        f"/api/v1/admin/products/{opened['id']}",
        headers=admin,
        json={**FAN, "name": "Neck fan (typo fixed)", "version": opened["version"]},
    )
    assert (stale.status_code, stale.json()) == (
        409,
        {"detail": "This product changed since you opened it. Reload and try again."},
    )
    current = client.get(f"/api/v1/admin/products/{opened['id']}", headers=admin).json()
    assert current["stock"] == 3 and current["version"] > opened["version"]
    ok = client.put(
        f"/api/v1/admin/products/{opened['id']}",
        headers=admin,
        json={**FAN, "stock": 3, "version": current["version"]},
    )
    assert ok.status_code == 200


# 5. Unpaid orders expire and give their stock back.


def age(db: Session, order_id: str, minutes: int) -> None:
    order = db.get(Order, order_id)
    assert order is not None
    order.created_at = datetime.now(UTC) - timedelta(minutes=minutes)
    db.flush()


def test_unpaid_orders_expire_and_release_stock(client: TestClient, db_session: Session) -> None:
    fan = make_product(db_session, stock=2)
    first = client.post(
        "/api/v1/store/orders", json={"items": [item(fan, 2)], "customer": CUSTOMER}
    )
    assert first.status_code == 201
    age(db_session, first.json()["order"]["id"], 31)
    second = client.post(
        "/api/v1/store/orders", json={"items": [item(fan, 1)], "customer": CUSTOMER}
    )
    assert second.status_code == 201, second.text  # the expired order gave its 2 back
    old = db_session.get(Order, first.json()["order"]["id"])
    db_session.refresh(old)
    db_session.refresh(fan)
    assert (old.status, fan.stock) == ("cancelled", 1)  # type: ignore[union-attr]


def test_paying_an_expired_order_is_refused(client: TestClient, db_session: Session) -> None:
    fan = make_product(db_session, stock=2)
    placed = client.post(
        "/api/v1/store/orders", json={"items": [item(fan, 2)], "customer": CUSTOMER}
    ).json()
    age(db_session, placed["order"]["id"], 31)
    r = client.post(
        f"/api/v1/store/orders/{placed['order']['id']}/pay",
        headers={"X-Order-Token": placed["token"]},
    )
    assert (r.status_code, r.json()) == (409, {"detail": "This order expired. Please order again."})
    db_session.refresh(fan)
    assert fan.stock == 2


def test_admin_order_list_shows_expired_orders_as_cancelled(
    client: TestClient, admin: dict[str, str], db_session: Session
) -> None:
    fan = make_product(db_session, stock=2)
    placed = client.post(
        "/api/v1/store/orders", json={"items": [item(fan, 1)], "customer": CUSTOMER}
    ).json()
    age(db_session, placed["order"]["id"], 31)
    listed = client.get("/api/v1/admin/orders", headers=admin).json()
    assert [o["status"] for o in listed] == ["cancelled"]


def test_fresh_unpaid_orders_are_kept(client: TestClient, db_session: Session) -> None:
    fan = make_product(db_session, stock=3)
    first = client.post(
        "/api/v1/store/orders", json={"items": [item(fan, 1)], "customer": CUSTOMER}
    ).json()
    age(db_session, first["order"]["id"], 29)
    client.post("/api/v1/store/orders", json={"items": [item(fan, 1)], "customer": CUSTOMER})
    assert db_session.get(Order, first["order"]["id"]).status == "pending"  # type: ignore[union-attr]


# Validation errors never echo what was sent.


def test_validation_errors_never_echo_input(client: TestClient) -> None:
    secret = "hunter2-" + "x" * 300
    r = client.post("/api/v1/admin/login", json={"email": "a@example.com", "password": secret})
    assert r.status_code == 422
    assert "hunter2" not in r.text


# 3. A truly concurrent duplicate SKU is a 409-style DuplicateSku, never a 500.


@pytest.fixture
def cleanup_sku(test_engine: Engine) -> Iterator[str]:
    sku = "RACE-SKU"
    yield sku
    with Session(test_engine) as s:
        s.execute(delete(Product).where(Product.sku == sku))
        s.commit()


def test_concurrent_duplicate_sku_is_reported_not_crashed(
    cleanup_sku: str, test_engine: Engine
) -> None:
    data = ProductIn.model_validate({**FAN, "sku": cleanup_sku})
    first, second = Session(test_engine), Session(test_engine)
    out: dict[str, Any] = {}
    try:
        winner = products.create_product(first, data, source="integration")  # not committed

        def retry() -> None:
            try:
                products.create_product(second, data, source="integration")
                out["result"] = "created"
            except products.DuplicateSku as exc:
                out["result"] = exc.existing_id
            except Exception as exc:  # reported by the assertion below
                out["result"] = type(exc).__name__

        t = threading.Thread(target=retry, daemon=True)
        t.start()
        t.join(1.0)
        assert t.is_alive()  # waiting on the first insert
        first.commit()
        t.join(10)
        assert out["result"] == winner.id
        assert second.scalars(select(Product.id).where(Product.sku == cleanup_sku)).all() == [
            winner.id
        ]
    finally:
        first.close()
        second.close()


def test_price_and_currency_still_decimal() -> None:
    assert ProductIn.model_validate(FAN).price == Decimal("999.00")
