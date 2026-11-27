"""Listing drafts: suggestion from the product, save and edit, validation, locking."""

from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.models import Listing, Product, WorkflowRun
from tests.conftest import Login, MakeUser

pytestmark = pytest.mark.integration

DRAFT = {
    "sku": "DG-FAN-001",
    "title": "Portable neck fan",
    "description": "Quiet, rechargeable",
    "price": "999.00",
    "stock": 25,
    "image_url": None,
}


@pytest.fixture
def op(make_user: MakeUser, login: Login) -> dict[str, str]:
    make_user(role="operator", email="op@example.com")
    return login("op@example.com")


@pytest.fixture
def viewer(make_user: MakeUser, login: Login) -> dict[str, str]:
    make_user(role="viewer", email="viewer@example.com")
    return login("viewer@example.com")


def url(p: Product) -> str:
    return f"/api/v1/products/{p.id}/listing"


def save(client: TestClient, headers: dict[str, str], p: Product, **fields: Any) -> Any:
    return client.put(url(p), headers=headers, json={**DRAFT, **fields})


def test_suggestion_from_product_and_validation(
    api_client: TestClient,
    op: dict[str, str],
    product: Product,
) -> None:
    empty = api_client.get(url(product), headers=op).json()
    assert empty["listing"] is None
    assert empty["suggestion"]["sku"] == "DG-" + product.id.hex[:8].upper()
    assert (empty["suggestion"]["title"], empty["suggestion"]["price"]) == (
        "Portable neck fan",
        None,
    )
    api_client.post(
        f"/api/v1/products/{product.id}/validations", headers=op, json={"selling_price": "999.00"}
    )
    priced = api_client.get(url(product), headers=op).json()["suggestion"]
    assert (priced["price"], priced["stock"], priced["image_url"]) == ("999.00", 0, None)


def test_save_and_edit_draft(
    api_client: TestClient,
    op: dict[str, str],
    product: Product,
) -> None:
    first = save(api_client, op, product)
    assert first.status_code == 200, first.text
    body = first.json()
    assert (body["status"], body["price"], body["store_product_id"], body["store_url"]) == (
        "draft",
        "999.00",
        None,
        None,
    )
    edited = save(api_client, op, product, price="899.50", stock=5).json()
    assert (edited["id"], edited["price"], edited["stock"]) == (body["id"], "899.50", 5)
    got = api_client.get(url(product), headers=op).json()
    assert got["listing"]["price"] == "899.50" and got["suggestion"] is None


@pytest.mark.parametrize(
    "fields",
    [
        {"price": "0"},
        {"price": "1.234"},
        {"sku": "bad sku!"},
        {"title": "  "},
        {"stock": -1},
        {"image_url": "javascript:alert(1)"},
        {"colour": "red"},
    ],
)
def test_validation_rules(
    api_client: TestClient,
    op: dict[str, str],
    product: Product,
    fields: dict[str, Any],
) -> None:
    assert save(api_client, op, product, **fields).status_code == 422


@pytest.mark.parametrize("status", ["pending_approval", "published"])
def test_locked_while_pending_or_published(
    api_client: TestClient,
    op: dict[str, str],
    product: Product,
    db_session: Session,
    status: str,
) -> None:
    listing_id = save(api_client, op, product).json()["id"]
    row = db_session.get(Listing, listing_id)
    assert row is not None
    row.status = status
    if status == "pending_approval":  # a publish run is really waiting for an admin
        db_session.add(
            WorkflowRun(kind="publish_listing", product_id=product.id, status="waiting_approval")
        )
    db_session.flush()
    r = save(api_client, op, product, price="1.00")
    assert (r.status_code, r.json()["detail"]) == (
        409,
        "This listing is waiting for approval or already in the shop",
    )


def test_listing_stuck_waiting_without_a_run_is_released(
    api_client: TestClient, op: dict[str, str], product: Product, db_session: Session
) -> None:
    """Its run failed or the server restarted: the listing must not stay locked forever."""
    listing_id = save(api_client, op, product).json()["id"]
    row = db_session.get(Listing, listing_id)
    assert row is not None
    row.status = "pending_approval"
    db_session.flush()
    assert api_client.get(url(product), headers=op).json()["listing"]["status"] == "draft"
    assert save(api_client, op, product, price="1.00").status_code == 200


@pytest.mark.parametrize("status", ["failed", "dry_run"])
def test_editing_after_failure_or_dry_run_returns_to_draft(
    api_client: TestClient,
    op: dict[str, str],
    product: Product,
    db_session: Session,
    status: str,
) -> None:
    listing_id = save(api_client, op, product).json()["id"]
    row = db_session.get(Listing, listing_id)
    assert row is not None
    row.status, row.error = status, "Can't reach DropShop"
    db_session.flush()
    again = save(api_client, op, product).json()
    assert (again["status"], again["error"]) == ("draft", None)


def test_viewer_can_read_but_not_save(
    api_client: TestClient,
    viewer: dict[str, str],
    product: Product,
) -> None:
    assert api_client.get(url(product), headers=viewer).status_code == 200
    assert save(api_client, viewer, product).status_code == 403


def test_duplicate_sku_across_products_409(
    api_client: TestClient,
    op: dict[str, str],
    product: Product,
    db_session: Session,
) -> None:
    other = Product(name="Desk lamp", status="shortlisted")
    db_session.add(other)
    db_session.flush()
    save(api_client, op, product)
    r = save(api_client, op, other)
    assert (r.status_code, r.json()["detail"]) == (409, "Another listing uses this SKU")


def test_unknown_product_404(api_client: TestClient, op: dict[str, str]) -> None:
    r = api_client.get("/api/v1/products/00000000-0000-4000-8000-000000000000/listing", headers=op)
    assert r.status_code == 404


def test_saving_is_audited(
    api_client: TestClient,
    op: dict[str, str],
    product: Product,
    db_session: Session,
) -> None:
    from sqlalchemy import select

    from app.models import AuditEvent

    save(api_client, op, product)
    event = db_session.scalars(select(AuditEvent).where(AuditEvent.action == "listing.saved")).one()
    assert event.entity_id == str(product.id) and event.details["sku"] == "DG-FAN-001"
