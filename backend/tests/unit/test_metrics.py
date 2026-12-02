"""Prometheus metrics: bounded labels, /metrics content and access rules."""

import uuid

import pytest
from fastapi.testclient import TestClient
from prometheus_client import REGISTRY
from pydantic import SecretStr, ValidationError

from app.core.config import Settings
from app.main import create_app
from app.observability import metrics
from app.services.readiness import get_readiness_checks


def sample(name: str, **labels: str) -> float:
    return REGISTRY.get_sample_value(name, labels) or 0.0


async def _ok() -> None:
    return None


async def _down() -> None:
    raise ConnectionError("refused")


def make_client(**overrides: object) -> TestClient:
    settings = Settings(
        _env_file=None,
        app_env=overrides.pop("app_env", "test"),  # type: ignore[arg-type]
        rate_limit_backend="memory",
        **overrides,  # type: ignore[arg-type]
    )
    app = create_app(settings)
    app.dependency_overrides[get_readiness_checks] = lambda: {"postgres": _ok, "redis": _down}

    def boom() -> None:
        raise RuntimeError("boom")

    app.add_api_route("/api/v1/metrics-boom", boom, methods=["GET"])
    return TestClient(app, raise_server_exceptions=False)


def test_requests_are_labelled_by_route_template_not_path() -> None:
    client = make_client()
    labels = {"method": "GET", "route": "/api/v1/workflows/{run_id}", "status": "401"}
    before = sample("dropgenius_http_requests_total", **labels)
    run_id = str(uuid.uuid4())
    assert client.get(f"/api/v1/workflows/{run_id}").status_code == 401
    assert sample("dropgenius_http_requests_total", **labels) == before + 1
    count = sample(
        "dropgenius_http_request_duration_seconds_count",
        method="GET",
        route="/api/v1/workflows/{run_id}",
    )
    assert count >= 1
    text = client.get("/metrics").text
    assert run_id not in text


def test_unknown_paths_share_one_label() -> None:
    client = make_client()
    labels = {"method": "GET", "route": "unmatched", "status": "404"}
    before = sample("dropgenius_http_requests_total", **labels)
    client.get("/wp-admin/x@example.com")
    client.get("/another/scanner/path")
    assert sample("dropgenius_http_requests_total", **labels) == before + 2
    assert "x@example.com" not in client.get("/metrics").text


def test_unhandled_errors_count_as_500() -> None:
    client = make_client()
    labels = {"method": "GET", "route": "/api/v1/metrics-boom", "status": "500"}
    before = sample("dropgenius_http_requests_total", **labels)
    assert client.get("/api/v1/metrics-boom").status_code == 500
    assert sample("dropgenius_http_requests_total", **labels) == before + 1


def test_metrics_endpoint_reports_dependencies_and_build() -> None:
    client = make_client()
    r = client.get("/metrics")
    assert r.status_code == 200
    assert r.headers["content-type"].startswith("text/plain")
    assert 'dropgenius_dependency_up{dependency="postgres"} 1.0' in r.text
    assert 'dropgenius_dependency_up{dependency="redis"} 0.0' in r.text
    assert "dropgenius_build_info{" in r.text
    assert "dropgenius_workflow_runs_total" in r.text


def test_metrics_need_the_token_when_one_is_set() -> None:
    client = make_client(metrics_token="scrape-secret-1")
    assert client.get("/metrics").status_code == 401
    bad = client.get("/metrics", headers={"Authorization": "Bearer wrong"})
    assert bad.status_code == 401
    ok = client.get("/metrics", headers={"Authorization": "Bearer scrape-secret-1"})
    assert ok.status_code == 200


def test_production_without_a_token_hides_metrics() -> None:
    database_url = "postgresql+psycopg://u:not-the-placeholder@127.0.0.1:5432/x"
    # Production refuses to start without a token (Phase 11b) ...
    with pytest.raises(ValidationError, match="METRICS_TOKEN"):
        make_client(app_env="production", database_url=database_url)
    # ... and /metrics still hides itself if settings ever skip that check.
    settings = Settings(
        _env_file=None,  # type: ignore[call-arg]
        app_env="production",
        rate_limit_backend="memory",
        database_url=database_url,
        metrics_token="m" * 32,
    ).model_copy(update={"metrics_token": SecretStr("")})
    client = TestClient(create_app(settings), raise_server_exceptions=False)
    assert client.get("/metrics").status_code == 404


@pytest.mark.parametrize(
    ("code", "label"), [(200, "2xx"), (302, "3xx"), (401, "401"), (429, "429"), (503, "5xx")]
)
def test_status_class_is_bounded(code: int, label: str) -> None:
    assert metrics.status_class(code) == label


def test_event_log_is_bounded_and_windowed() -> None:
    log = metrics.EventLog(maxlen=3)
    for i in range(5):
        log.add(metrics.ProviderEvent(at=float(i), kind="provider", provider="p", status="5xx"))
    assert [e.at for e in log.since(0)] == [2.0, 3.0, 4.0]
    assert [e.at for e in log.since(3.5)] == [4.0]
