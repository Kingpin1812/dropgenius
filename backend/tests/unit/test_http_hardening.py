"""Security hardening: request size cap (S4), DB error parameters (S9),
security headers (H1), and API docs hidden in production (H2)."""

from collections.abc import Iterator

from fastapi.testclient import TestClient

from app.core.body_limit import MAX_BODY_BYTES
from app.core.config import Settings
from app.db.session import make_engine
from app.main import create_app

LOGIN = "/api/v1/auth/login"


def test_oversized_body_rejected_413(client: TestClient) -> None:
    body = b'{"email": "a@example.com", "password": "' + b"x" * MAX_BODY_BYTES + b'"}'
    r = client.post(LOGIN, content=body, headers={"Content-Type": "application/json"})
    assert r.status_code == 413
    assert r.json() == {"detail": "Request body too large"}


def test_streamed_oversized_body_rejected(client: TestClient) -> None:
    # No Content-Length (chunked upload): the bytes are counted as they arrive.
    def chunks() -> Iterator[bytes]:
        for _ in range(MAX_BODY_BYTES // 1024 + 2):
            yield b"x" * 1024

    r = client.post(LOGIN, content=chunks(), headers={"Content-Type": "application/json"})
    assert r.status_code == 413


def test_normal_body_still_reaches_the_route(client: TestClient) -> None:
    r = client.post(LOGIN, json={"email": "not-an-email", "password": "x"})
    assert r.status_code == 422  # validation ran: the body got through


def test_security_headers_present(client: TestClient) -> None:
    r = client.get("/health")
    assert r.headers["X-Content-Type-Options"] == "nosniff"
    assert r.headers["X-Frame-Options"] == "DENY"
    assert r.headers["Referrer-Policy"] == "no-referrer"
    api = client.get("/api/v1/auth/me")
    assert api.headers["Cache-Control"] == "no-store"
    assert api.headers["X-Content-Type-Options"] == "nosniff"


def test_docs_available_outside_production(client: TestClient) -> None:
    assert client.get("/openapi.json").status_code == 200


def test_docs_disabled_in_production() -> None:
    settings = Settings(
        _env_file=None,  # type: ignore[call-arg]
        app_env="production",
        database_url="postgresql+psycopg://app:s3cret-value@127.0.0.1:5432/dropgenius",
        metrics_token="m" * 32,
    )
    prod = TestClient(create_app(settings))
    for path in ("/docs", "/redoc", "/openapi.json"):
        assert prod.get(path).status_code == 404, path


def test_engine_hides_parameters() -> None:
    # SQL errors must not carry bound values such as emails into logs.
    engine = make_engine("postgresql+psycopg://u:p@127.0.0.1:5432/x")
    assert engine.hide_parameters is True
