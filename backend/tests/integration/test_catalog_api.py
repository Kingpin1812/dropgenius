import uuid

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import AuditEvent
from tests.conftest import Login, MakeUser

pytestmark = pytest.mark.integration

PRODUCTS = "/api/v1/products"
SUPPLIERS = "/api/v1/suppliers"


def test_admin_creates_and_retrieves_product(
    api_client: TestClient, make_user: MakeUser, login: Login
) -> None:
    # PRD Phase 1 exit criterion: an authenticated admin can create and retrieve core records.
    make_user(email="admin@example.com")
    h = login("admin@example.com")
    r = api_client.post(PRODUCTS, headers=h, json={"name": "  Neck Fan ", "category": "Gadgets"})
    assert r.status_code == 201
    p = r.json()
    assert p["name"] == "Neck Fan"
    assert p["status"] == "candidate"
    assert api_client.get(f"{PRODUCTS}/{p['id']}", headers=h).json() == p
    assert p["id"] in [x["id"] for x in api_client.get(PRODUCTS, headers=h).json()]


def test_admin_creates_and_retrieves_supplier(
    api_client: TestClient, make_user: MakeUser, login: Login
) -> None:
    make_user(email="admin@example.com")
    h = login("admin@example.com")
    r = api_client.post(
        SUPPLIERS,
        headers=h,
        json={"name": "Acme", "website": "https://acme.example", "country": "in"},
    )
    assert r.status_code == 201
    s = r.json()
    assert s["country"] == "IN"
    assert s["verification_status"] == "unverified"
    assert api_client.get(f"{SUPPLIERS}/{s['id']}", headers=h).json() == s
    assert s["id"] in [x["id"] for x in api_client.get(SUPPLIERS, headers=h).json()]


def test_viewer_can_read_but_cannot_create(
    api_client: TestClient, make_user: MakeUser, login: Login
) -> None:
    make_user(role="viewer", email="v@example.com")
    h = login("v@example.com")
    assert api_client.get(PRODUCTS, headers=h).status_code == 200
    assert api_client.get(SUPPLIERS, headers=h).status_code == 200
    assert api_client.post(PRODUCTS, headers=h, json={"name": "X"}).status_code == 403
    assert api_client.post(SUPPLIERS, headers=h, json={"name": "X"}).status_code == 403


def test_operator_can_create(api_client: TestClient, make_user: MakeUser, login: Login) -> None:
    make_user(role="operator", email="o@example.com")
    h = login("o@example.com")
    assert api_client.post(PRODUCTS, headers=h, json={"name": "X"}).status_code == 201
    assert api_client.post(SUPPLIERS, headers=h, json={"name": "X"}).status_code == 201


def test_supplier_create_rejects_verification_status(
    api_client: TestClient, make_user: MakeUser, login: Login
) -> None:
    make_user(email="admin@example.com")
    h = login("admin@example.com")
    r = api_client.post(
        SUPPLIERS, headers=h, json={"name": "Acme", "verification_status": "verified"}
    )
    assert r.status_code == 422


def test_product_create_rejects_status(
    api_client: TestClient, make_user: MakeUser, login: Login
) -> None:
    make_user(email="admin@example.com")
    h = login("admin@example.com")
    r = api_client.post(PRODUCTS, headers=h, json={"name": "X", "status": "approved"})
    assert r.status_code == 422


def test_catalog_requires_auth(api_client: TestClient) -> None:
    assert api_client.get(PRODUCTS).status_code == 401
    assert api_client.post(SUPPLIERS, json={"name": "A"}).status_code == 401


def test_unknown_and_malformed_ids(
    api_client: TestClient, make_user: MakeUser, login: Login
) -> None:
    make_user(email="admin@example.com")
    h = login("admin@example.com")
    r = api_client.get(f"{PRODUCTS}/{uuid.uuid4()}", headers=h)
    assert r.status_code == 404
    assert r.json() == {"detail": "Product not found"}
    r = api_client.get(f"{SUPPLIERS}/{uuid.uuid4()}", headers=h)
    assert r.status_code == 404
    assert r.json() == {"detail": "Supplier not found"}
    assert api_client.get(f"{PRODUCTS}/not-a-uuid", headers=h).status_code == 422


def test_catalog_input_validation(
    api_client: TestClient, make_user: MakeUser, login: Login
) -> None:
    make_user(email="admin@example.com")
    h = login("admin@example.com")
    cases = [
        (PRODUCTS, {"name": "   "}),
        (PRODUCTS, {"name": "x" * 201}),
        (PRODUCTS, {"name": "X", "description": "x" * 5001}),
        (SUPPLIERS, {"name": "A", "website": "javascript:alert(1)"}),
        (SUPPLIERS, {"name": "A", "country": "IND"}),
        (SUPPLIERS, {"name": "A", "country": "1N"}),
    ]
    assert [api_client.post(url, headers=h, json=body).status_code for url, body in cases] == [
        422
    ] * len(cases)
    assert api_client.get(f"{PRODUCTS}?limit=101", headers=h).status_code == 422
    assert api_client.get(f"{SUPPLIERS}?offset=-1", headers=h).status_code == 422


def test_product_created_is_audited(
    api_client: TestClient, make_user: MakeUser, login: Login, db_session: Session
) -> None:
    admin = make_user(email="admin@example.com")
    h = login("admin@example.com")
    pid = api_client.post(PRODUCTS, headers=h, json={"name": "X"}).json()["id"]
    ev = db_session.scalars(select(AuditEvent).where(AuditEvent.action == "product.created")).one()
    assert (ev.actor_user_id, ev.entity_type, ev.entity_id) == (admin.id, "product", pid)


def test_supplier_created_is_audited(
    api_client: TestClient, make_user: MakeUser, login: Login, db_session: Session
) -> None:
    admin = make_user(email="admin@example.com")
    h = login("admin@example.com")
    sid = api_client.post(SUPPLIERS, headers=h, json={"name": "X"}).json()["id"]
    ev = db_session.scalars(select(AuditEvent).where(AuditEvent.action == "supplier.created")).one()
    assert (ev.actor_user_id, ev.entity_type, ev.entity_id) == (admin.id, "supplier", sid)
