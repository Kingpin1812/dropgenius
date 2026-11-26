from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from dropshop.models import ApiKey, Product
from dropshop.security import hash_token
from tests.helpers import admin_headers

pytestmark = pytest.mark.integration

KEYS = "/api/v1/admin/api-keys"
PRODUCTS = "/api/v1/integration/products"
FAN = {"sku": "FAN-001", "name": "Neck fan", "price": "999.00", "stock": 5}


@pytest.fixture
def admin(client: TestClient, db_session: Session) -> dict[str, str]:
    return admin_headers(client, db_session)


def new_key(client: TestClient, admin: dict[str, str], scope: str) -> Any:
    r = client.post(KEYS, headers=admin, json={"name": f"DropGenius {scope}", "scope": scope})
    assert r.status_code == 201, r.text
    return r.json()


def key_headers(key: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {key}"}


def test_key_shown_once_and_hashed(
    client: TestClient, admin: dict[str, str], db_session: Session
) -> None:
    created = new_key(client, admin, "read")
    assert created["key"].startswith("dsk_") and created["prefix"] == created["key"][:12]
    listed = client.get(KEYS, headers=admin).json()
    assert [k["id"] for k in listed] == [created["id"]] and "key" not in listed[0]
    stored = db_session.scalars(select(ApiKey.key_hash)).one()
    assert stored == hash_token(created["key"]) and stored != created["key"]


def test_read_key_can_read_not_write(client: TestClient, admin: dict[str, str]) -> None:
    key = key_headers(new_key(client, admin, "read")["key"])
    assert client.get(PRODUCTS, headers=key).status_code == 200
    r = client.post(PRODUCTS, headers=key, json=FAN)
    assert (r.status_code, r.json()) == (403, {"detail": "This API key is read-only"})


def test_revoked_key_refused(client: TestClient, admin: dict[str, str]) -> None:
    created = new_key(client, admin, "read_write")
    assert client.delete(f"{KEYS}/{created['id']}", headers=admin).status_code == 204
    r = client.get(PRODUCTS, headers=key_headers(created["key"]))
    assert (r.status_code, r.json()) == (401, {"detail": "Invalid API key"})
    assert client.get(KEYS, headers=admin).json()[0]["revoked_at"] is not None


def test_create_duplicate_sku_returns_existing_id(
    client: TestClient, admin: dict[str, str], db_session: Session
) -> None:
    key = key_headers(new_key(client, admin, "read_write")["key"])
    first = client.post(PRODUCTS, headers=key, json=FAN)
    assert first.status_code == 201, first.text
    again = client.post(PRODUCTS, headers=key, json=FAN)  # a retry
    assert again.status_code == 409
    assert again.json()["detail"]["code"] == "duplicate_sku"
    assert again.json()["detail"]["product_id"] == first.json()["id"]
    assert db_session.scalar(select(func.count()).select_from(Product)) == 1


def test_integration_create_defaults_to_draft_and_marks_source(
    client: TestClient, admin: dict[str, str]
) -> None:
    key = key_headers(new_key(client, admin, "read_write")["key"])
    product = client.post(PRODUCTS, headers=key, json=FAN).json()
    assert (product["status"], product["source"]) == ("draft", "integration")
    updated = client.put(
        f"{PRODUCTS}/{product['id']}",
        headers=key,
        json={**FAN, "price": "899.00", "version": product["version"]},
    ).json()
    assert updated["price"] == "899.00"


def test_lookup_by_sku_and_any_status(client: TestClient, admin: dict[str, str]) -> None:
    key = key_headers(new_key(client, admin, "read_write")["key"])
    made = client.post(PRODUCTS, headers=key, json=FAN).json()
    client.post(PRODUCTS, headers=key, json={**FAN, "sku": "FAN-002"})
    found = client.get(PRODUCTS, headers=key, params={"sku": "FAN-001"}).json()
    assert [p["id"] for p in found] == [made["id"]]
    assert client.get(f"{PRODUCTS}/{made['id']}", headers=key).json()["status"] == "draft"


def test_integration_cannot_delete(client: TestClient, admin: dict[str, str]) -> None:
    key = key_headers(new_key(client, admin, "read_write")["key"])
    made = client.post(PRODUCTS, headers=key, json=FAN).json()
    assert client.delete(f"{PRODUCTS}/{made['id']}", headers=key).status_code == 405


def test_me_reports_scope_and_currency(client: TestClient, admin: dict[str, str]) -> None:
    key = key_headers(new_key(client, admin, "read")["key"])
    r = client.get("/api/v1/integration/me", headers=key)
    assert r.json() == {"name": "DropGenius read", "scope": "read", "currency": "INR"}


def test_admin_token_is_not_an_api_key(client: TestClient, admin: dict[str, str]) -> None:
    assert client.get(PRODUCTS, headers=admin).status_code == 401


def test_api_key_is_not_an_admin_token(client: TestClient, admin: dict[str, str]) -> None:
    key = key_headers(new_key(client, admin, "read_write")["key"])
    assert client.get("/api/v1/admin/products", headers=key).status_code == 401


def test_missing_key_is_401(client: TestClient) -> None:
    assert client.get(PRODUCTS).status_code == 401
