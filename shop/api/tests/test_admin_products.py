from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from tests.helpers import admin_headers

pytestmark = pytest.mark.integration

URL = "/api/v1/admin/products"
FAN = {"sku": "FAN-001", "name": "Neck fan", "price": "999.00", "stock": 5}


@pytest.fixture
def headers(client: TestClient, db_session: Session) -> dict[str, str]:
    return admin_headers(client, db_session)


def create(client: TestClient, headers: dict[str, str], **fields: Any) -> Any:
    return client.post(URL, headers=headers, json={**FAN, **fields})


def test_crud_round_trip(client: TestClient, headers: dict[str, str]) -> None:
    r = create(client, headers)
    assert r.status_code == 201, r.text
    product = r.json()
    assert (product["status"], product["price"], product["currency"]) == ("draft", "999.00", "INR")
    assert (product["description"], product["image_url"], product["source"]) == ("", None, "admin")
    pid = product["id"]
    assert client.get(f"{URL}/{pid}", headers=headers).json()["name"] == "Neck fan"
    updated = client.put(
        f"{URL}/{pid}",
        headers=headers,
        json={**FAN, "price": "899.50", "status": "published", "version": product["version"]},
    )
    assert updated.status_code == 200, updated.text
    assert (updated.json()["price"], updated.json()["status"]) == ("899.50", "published")
    assert [p["id"] for p in client.get(URL, headers=headers).json()] == [pid]
    assert client.delete(f"{URL}/{pid}", headers=headers).status_code == 204
    gone = client.get(f"{URL}/{pid}", headers=headers)
    assert (gone.status_code, gone.json()) == (404, {"detail": "Product not found"})


def test_duplicate_sku_409_with_existing_id(client: TestClient, headers: dict[str, str]) -> None:
    first = create(client, headers).json()
    r = create(client, headers, name="Another fan")
    assert r.status_code == 409
    assert r.json() == {
        "detail": {
            "code": "duplicate_sku",
            "message": "A product with this SKU already exists",
            "product_id": first["id"],
        }
    }
    other = create(client, headers, sku="FAN-002").json()
    clash = client.put(
        f"{URL}/{other['id']}", headers=headers, json={**FAN, "version": other["version"]}
    )  # onto FAN-001
    assert clash.status_code == 409
    assert clash.json()["detail"]["product_id"] == first["id"]


@pytest.mark.parametrize(
    "fields",
    [
        {"price": "0"},
        {"price": "1.234"},
        {"price": "-1"},
        {"price": "10000000000.00"},
        {"sku": "bad sku!"},
        {"name": "   "},
        {"stock": -1},
        {"image_url": "javascript:alert(1)"},
        {"status": "live"},
        {"colour": "red"},
    ],
)
def test_validation(client: TestClient, headers: dict[str, str], fields: dict[str, Any]) -> None:
    assert create(client, headers, **fields).status_code == 422


def test_requires_admin(client: TestClient) -> None:
    assert client.get(URL).status_code == 401
    assert client.post(URL, json=FAN).status_code == 401


def test_search_escapes_wildcards(client: TestClient, headers: dict[str, str]) -> None:
    create(client, headers, sku="A-1", name="Plain fan")
    create(client, headers, sku="A-2", name="100% cotton bag")
    names = [p["name"] for p in client.get(URL, headers=headers, params={"q": "%"}).json()]
    assert names == ["100% cotton bag"]
    by_sku = client.get(URL, headers=headers, params={"q": "a-1"}).json()
    assert [p["sku"] for p in by_sku] == ["A-1"]


def test_status_filter_and_newest_first(client: TestClient, headers: dict[str, str]) -> None:
    create(client, headers, sku="A-1")
    create(client, headers, sku="A-2", status="published")
    create(client, headers, sku="A-3")
    skus = [p["sku"] for p in client.get(URL, headers=headers).json()]
    assert skus == ["A-3", "A-2", "A-1"]
    published = client.get(URL, headers=headers, params={"status": "published"}).json()
    assert [p["sku"] for p in published] == ["A-2"]
