"""Every DropShop admin and integration route refuses a caller without credentials (Phase
11b). The storefront (catalog, checkout, an order with its own token) is public on purpose."""

import re
import uuid
from typing import Any

import pytest
from fastapi.testclient import TestClient

pytestmark = pytest.mark.integration

PUBLIC_PREFIXES = ("/api/v1/store/",)  # shoppers: catalog, place and pay an order
PUBLIC = {("GET", "/health"), ("GET", "/ready"), ("POST", "/api/v1/admin/login")}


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
    return [
        (m, p)
        for m, p in routes(client)
        if (m, p) not in PUBLIC and not p.startswith(PUBLIC_PREFIXES)
    ]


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
