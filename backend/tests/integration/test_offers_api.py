import uuid
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import AuditEvent, Product, Supplier
from tests.conftest import Login, MakeUser

pytestmark = pytest.mark.integration


@pytest.fixture
def op(make_user: MakeUser, login: Login) -> dict[str, str]:
    make_user(role="operator", email="op@example.com")
    return login("op@example.com")


@pytest.fixture
def product(db_session: Session) -> Product:
    p = Product(name="Portable neck fan", status="shortlisted")
    db_session.add(p)
    db_session.flush()
    return p


def offers_url(product: Product) -> str:
    return f"/api/v1/products/{product.id}/offers"


def post_offer(
    client: TestClient, headers: dict[str, str], product: Product, **body: Any
) -> dict[str, Any]:
    payload: dict[str, Any] = {"supplier": {"name": "Fan Factory"}, "product_match": "USB neck fan"}
    payload.update(body)
    r = client.post(offers_url(product), headers=headers, json=payload)
    assert r.status_code == 201, r.text
    return r.json()  # type: ignore[no-any-return]


# --- Task 2: manual entry -------------------------------------------------------------


def test_create_offer_with_new_supplier_creates_unverified_supplier(
    api_client: TestClient, op: dict[str, str], product: Product
) -> None:
    offer = post_offer(api_client, op, product, supplier={"name": "Brand New Supplies"})
    assert offer["supplier"]["name"] == "Brand New Supplies"
    assert offer["supplier"]["verification_status"] == "unverified"
    assert offer["source"] == "manual"


def test_create_offer_reuses_supplier_by_name_case_insensitive(
    api_client: TestClient, op: dict[str, str], product: Product, db_session: Session
) -> None:
    a = post_offer(api_client, op, product, supplier={"name": "Fan Factory"})
    b = post_offer(api_client, op, product, supplier={"name": "  fan FACTORY "})
    assert a["supplier"]["id"] == b["supplier"]["id"]
    assert db_session.scalar(select(func.count()).select_from(Supplier)) == 1


def test_create_offer_with_existing_supplier_id(
    api_client: TestClient, op: dict[str, str], product: Product, db_session: Session
) -> None:
    s = Supplier(name="Known Co")
    db_session.add(s)
    db_session.flush()
    r = api_client.post(
        offers_url(product),
        headers=op,
        json={"supplier_id": str(s.id), "product_match": "Neck fan"},
    )
    assert r.status_code == 201
    assert r.json()["supplier"]["id"] == str(s.id)


def test_unknown_supplier_id_404(
    api_client: TestClient, op: dict[str, str], product: Product
) -> None:
    r = api_client.post(
        offers_url(product),
        headers=op,
        json={"supplier_id": str(uuid.uuid4()), "product_match": "Neck fan"},
    )
    assert r.status_code == 404
    assert r.json()["detail"] == "Supplier not found"


def test_offer_unknown_fields_stay_null(
    api_client: TestClient, op: dict[str, str], product: Product
) -> None:
    offer = post_offer(api_client, op, product)
    for field in (
        "unit_price",
        "currency",
        "moq",
        "shipping_cost",
        "delivery_min_days",
        "delivery_max_days",
        "return_policy",
        "rating",
        "source_url",
        "quoted_at",
    ):
        assert offer[field] is None, field


def test_money_round_trips_exactly(
    api_client: TestClient, op: dict[str, str], product: Product
) -> None:
    offer = post_offer(
        api_client, op, product, unit_price="0.10", shipping_cost="0.20", currency="INR"
    )
    assert (offer["unit_price"], offer["shipping_cost"]) == ("0.10", "0.20")
    listed = api_client.get(offers_url(product), headers=op).json()
    assert [o["unit_price"] for o in listed] == ["0.10"]


def test_offer_created_is_audited(
    api_client: TestClient, op: dict[str, str], product: Product, db_session: Session
) -> None:
    offer = post_offer(api_client, op, product)
    event = db_session.scalars(select(AuditEvent).where(AuditEvent.action == "offer.created")).one()
    assert event.entity_id == offer["id"]
    assert event.details == {
        "product_id": str(product.id),
        "supplier_id": offer["supplier"]["id"],
        "source": "manual",
    }


def test_viewer_can_list_but_not_create(
    api_client: TestClient, make_user: MakeUser, login: Login, product: Product
) -> None:
    make_user(role="viewer", email="v@example.com")
    viewer = login("v@example.com")
    assert api_client.get(offers_url(product), headers=viewer).status_code == 200
    r = api_client.post(
        offers_url(product),
        headers=viewer,
        json={"supplier": {"name": "X Co"}, "product_match": "Neck fan"},
    )
    assert r.status_code == 403


def test_unknown_product_404(api_client: TestClient, op: dict[str, str]) -> None:
    missing = f"/api/v1/products/{uuid.uuid4()}/offers"
    assert api_client.get(missing, headers=op).status_code == 404
    r = api_client.post(
        missing, headers=op, json={"supplier": {"name": "X Co"}, "product_match": "Neck fan"}
    )
    assert r.status_code == 404


# --- Task 3: comparison ---------------------------------------------------------------


def test_comparison_groups_by_currency_with_exact_money(
    api_client: TestClient, op: dict[str, str], product: Product
) -> None:
    cheap = post_offer(
        api_client, op, product, unit_price="100.00", shipping_cost="20.50", currency="INR"
    )
    unknown = post_offer(api_client, op, product, unit_price="90.00", currency="INR")
    usd = post_offer(
        api_client, op, product, unit_price="2.00", shipping_cost="1.00", currency="USD"
    )
    body = api_client.get(f"/api/v1/products/{product.id}/comparison", headers=op).json()
    assert body["version"] == "supplier-compare-v1"
    assert body["currencies"] == ["INR", "USD"]
    rows = {row["offer"]["id"]: row["compared"] for row in body["offers"]}
    assert rows[cheap["id"]]["landed_cost"] == "120.50"
    assert rows[cheap["id"]]["rank"] == 1
    assert rows[usd["id"]]["rank"] == 1
    assert rows[unknown["id"]]["rank"] is None
    assert "shipping_cost" in rows[unknown["id"]]["missing"]
    assert [row["offer"]["id"] for row in body["offers"]][-1] == unknown["id"]


def test_confidence_uses_current_supplier_status(
    api_client: TestClient, op: dict[str, str], product: Product, db_session: Session
) -> None:
    offer = post_offer(
        api_client,
        op,
        product,
        unit_price="100.00",
        shipping_cost="10.00",
        currency="INR",
        moq=10,
        delivery_min_days=3,
        delivery_max_days=7,
        return_policy="30 days",
        rating="4.5",
        source_url="https://supplier.example.com/fan",
    )
    url = f"/api/v1/products/{product.id}/comparison"
    before = api_client.get(url, headers=op).json()["offers"][0]["compared"]
    assert before["confidence"] == "medium"  # unverified, complete, has source

    supplier = db_session.get(Supplier, uuid.UUID(offer["supplier"]["id"]))
    assert supplier is not None
    supplier.verification_status = "verified"
    db_session.flush()
    after = api_client.get(url, headers=op).json()["offers"][0]["compared"]
    assert after["confidence"] == "high"
