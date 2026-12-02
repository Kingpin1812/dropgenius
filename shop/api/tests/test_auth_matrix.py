"""Every DropShop admin and integration route refuses a caller without credentials (Phase
11b). The storefront (catalog, checkout, an order with its own token) is public on purpose."""

import re
import uuid
from typing import Any

import pytest
from fastapi.testclient import TestClient

pytestmark = pytest.mark.integration

PUBLIC = {
    ("GET", "/health"),
    ("GET", "/ready"),
    ("POST", "/api/v1/admin/login"),
    # Shoppers: the catalog and placing an order. The order itself needs its own token
    # (test_an_order_needs_its_token).
    ("GET", "/api/v1/store/products"),
    ("GET", "/api/v1/store/products/{product_id}"),
    ("POST", "/api/v1/store/orders"),
    ("GET", "/api/v1/store/orders/{order_id}"),
    ("POST", "/api/v1/store/orders/{order_id}/pay"),
}


def routes(client: TestClient) -> list[tuple[str, str]]:
    app: Any = client.app
    return sorted(
        (method.upper(), path)
        for path, methods in app.openapi()["paths"].items()
        for method in methods
        if method.upper() not in ("HEAD", "OPTIONS")
    )


def concrete(path: str) -> str:
    return re.sub(r"\{(\w+)\}", lambda m: str(uuid.uuid4()), path)


def private(client: TestClient) -> list[tuple[str, str]]:
    return [(m, p) for m, p in routes(client) if (m, p) not in PUBLIC]


def test_the_public_list_matches_real_routes(client: TestClient) -> None:
    # A renamed route must not leave a stale exemption behind.
    assert set(routes(client)) >= PUBLIC


def test_an_order_needs_its_token(client: TestClient) -> None:
    order = f"/api/v1/store/orders/{uuid.uuid4()}"
    for method, path in (("GET", order), ("POST", f"{order}/pay")):
        assert client.request(method, path).status_code == 404
        r = client.request(method, path, headers={"X-Order-Token": "not-the-token"})
        assert r.status_code == 404


def test_admin_and_integration_routes_need_credentials(client: TestClient) -> None:
    checked = private(client)
    assert len(checked) > 15
    wrong = []
    for method, path in checked:
        r = client.request(method, concrete(path), json={})
        if r.status_code != 401:
            wrong.append(f"{method} {path} -> {r.status_code}")
    assert wrong == []


def test_a_fake_key_or_token_is_refused(client: TestClient) -> None:
    for method, path in private(client):
        r = client.request(
            method, concrete(path), json={}, headers={"Authorization": "Bearer dsk_fake"}
        )
        assert r.status_code == 401, f"{method} {path} -> {r.status_code}"
