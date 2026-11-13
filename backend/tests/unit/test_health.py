from fastapi.testclient import TestClient


def test_health_ok(client: TestClient) -> None:
    r = client.get("/health")
    assert r.status_code == 200
    assert r.json() == {"status": "ok", "version": "0.1.0", "env": "test"}


def test_request_id_generated(client: TestClient) -> None:
    r = client.get("/health")
    assert len(r.headers["X-Request-ID"]) == 32


def test_valid_request_id_echoed(client: TestClient) -> None:
    r = client.get("/health", headers={"X-Request-ID": "abc-123.x_y"})
    assert r.headers["X-Request-ID"] == "abc-123.x_y"


def test_invalid_request_id_is_replaced(client: TestClient) -> None:
    for bad in ["x" * 10_000, "has space", "a;b=c", ""]:
        r = client.get("/health", headers={"X-Request-ID": bad})
        assert r.headers["X-Request-ID"] != bad
        assert len(r.headers["X-Request-ID"]) == 32
