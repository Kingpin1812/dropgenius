import pytest
from fastapi.testclient import TestClient

from dropshop.config import Settings
from dropshop.main import create_app


def test_health() -> None:
    app = create_app(Settings(_env_file=None, postgres_password="x"))  # type: ignore[call-arg]
    r = TestClient(app).get("/health")
    assert (r.status_code, r.json()) == (200, {"status": "ok"})


@pytest.mark.integration
def test_ready_reports_database(client: TestClient) -> None:
    r = client.get("/ready")
    assert (r.status_code, r.json()) == (200, {"status": "ready", "checks": {"postgres": "ok"}})


def test_ready_reports_unreachable_database() -> None:
    settings = Settings(_env_file=None, postgres_password="x", postgres_port=1)  # type: ignore[call-arg]
    r = TestClient(create_app(settings)).get("/ready")
    assert (r.status_code, r.json()) == (
        503,
        {"status": "not_ready", "checks": {"postgres": "unavailable"}},
    )
