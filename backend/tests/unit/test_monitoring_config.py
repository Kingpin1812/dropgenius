"""The monitoring stack's files agree with the code: every metric an alert or dashboard
uses exists, every port is local-only, every image is pinned. (promtool runs the alert
unit tests themselves: see infra/monitoring/prometheus/alerts.yml.)"""

import json
import re
from pathlib import Path

import yaml
from prometheus_client import REGISTRY

import app.observability.metrics  # noqa: F401 - registers the metrics

ROOT = Path(__file__).resolve().parents[3]
MONITORING = ROOT / "infra" / "monitoring"
METRIC = re.compile(r"\bdropgenius_[a-z_]+")


def known_metrics() -> set[str]:
    # Every exposed name (x_total, x_bucket, ...), including metrics with no samples yet.
    return set(REGISTRY._names_to_collectors)


def alert_rules() -> list[dict[str, object]]:
    data = yaml.safe_load((MONITORING / "prometheus" / "alerts.yml").read_text(encoding="utf-8"))
    return [rule for group in data["groups"] for rule in group["rules"]]


def test_every_alert_uses_existing_metrics_and_has_a_severity() -> None:
    known = known_metrics()
    rules = alert_rules()
    assert len(rules) >= 12
    for rule in rules:
        for name in METRIC.findall(str(rule["expr"])):
            assert name in known, (rule["alert"], name)
        assert rule["labels"]["severity"] in ("info", "warning", "critical")  # type: ignore[index]
    names = {r["alert"] for r in rules}
    required = {
        "DropGeniusBackendDown",
        "ObserverStalled",
        "ApiHigh5xxRate",
        "ApiHighP95Latency",
        "WorkflowFailureSpike",
        "ProviderAuthErrors",
        "ProviderRateLimited",
        "ProviderServerErrors",
        "PostgresDown",
        "RedisDown",
    }
    assert required <= names


def test_dashboard_queries_use_existing_metrics() -> None:
    known = known_metrics()
    path = MONITORING / "grafana" / "dashboards" / "dropgenius-operations.json"
    dashboard = json.loads(path.read_text(encoding="utf-8"))
    exprs = [t["expr"] for p in dashboard["panels"] for t in p.get("targets", [])]
    assert len(exprs) >= 12
    for expr in exprs:
        for name in METRIC.findall(expr):
            assert name in known, name


def test_observability_services_are_local_only_and_pinned() -> None:
    compose = yaml.safe_load((ROOT / "docker-compose.yml").read_text(encoding="utf-8"))
    services = {
        name: svc
        for name, svc in compose["services"].items()
        if "observability" in svc.get("profiles", [])
    }
    assert set(services) == {"otel-collector", "jaeger", "prometheus", "grafana"}
    for name, svc in services.items():
        assert re.fullmatch(r"[\w./-]+:[\w.-]+@sha256:[0-9a-f]{64}", svc["image"]), name
        for port in svc.get("ports", []):
            assert str(port).startswith("127.0.0.1:"), (name, port)
    grafana_env = services["grafana"]["environment"]
    assert grafana_env["GF_AUTH_ANONYMOUS_ENABLED"] == "false"
    assert "GF_SECURITY_ADMIN_PASSWORD" in grafana_env


def test_collector_strips_credentials() -> None:
    config = yaml.safe_load((MONITORING / "otel-collector.yaml").read_text(encoding="utf-8"))
    deleted = {a["key"] for a in config["processors"]["attributes/strip-credentials"]["actions"]}
    assert "http.request.header.authorization" in deleted
    pipeline = config["service"]["pipelines"]["traces"]["processors"]
    assert "attributes/strip-credentials" in pipeline
