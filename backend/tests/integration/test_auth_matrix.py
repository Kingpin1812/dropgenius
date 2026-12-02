"""Every API route refuses a caller who is not signed in (Phase 11b), except a short,
explicit list of public routes. A new route that forgets its auth dependency fails here."""

import re
import uuid
from typing import Any

import pytest
from fastapi.testclient import TestClient

pytestmark = pytest.mark.integration

# Public on purpose: health checks, the token-protected metrics scrape, and logging in.
PUBLIC = {
    ("GET", "/health"),
    ("GET", "/ready"),
    ("GET", "/metrics"),
    ("POST", "/api/v1/auth/login"),
}
SAMPLE = {"channel": "product_copy", "kind": "product_pipeline"}


def concrete(path: str) -> str:
    return re.sub(r"\{(\w+)\}", lambda m: SAMPLE.get(m.group(1), str(uuid.uuid4())), path)


def routes(client: TestClient) -> list[tuple[str, str]]:
    """Every documented route (from the OpenAPI schema, which includes routers that this
    FastAPI version mounts lazily)."""
    app: Any = client.app
    found = []
    for path, methods in app.openapi()["paths"].items():
        for method in methods:
            if method.upper() not in ("HEAD", "OPTIONS"):
                found.append((method.upper(), path))
    return sorted(found)


def test_every_private_route_needs_a_login(api_client: TestClient) -> None:
    open_routes = []
    checked = 0
    for method, path in routes(api_client):
        if (method, path) in PUBLIC:
            continue
        checked += 1
        r = api_client.request(method, concrete(path), json={})
        if r.status_code != 401:
            open_routes.append(f"{method} {path} -> {r.status_code}")
    assert checked > 40
    assert open_routes == []


def test_a_bad_token_is_refused_everywhere(api_client: TestClient) -> None:
    headers = {"Authorization": "Bearer not-a-real-session"}
    for method, path in routes(api_client):
        if (method, path) in PUBLIC:
            continue
        r = api_client.request(method, concrete(path), json={}, headers=headers)
        assert r.status_code == 401, f"{method} {path} -> {r.status_code}"
