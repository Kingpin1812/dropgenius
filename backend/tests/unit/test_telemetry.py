"""OpenTelemetry core: one global provider, opt-in export, redaction, request/trace ids."""

import json
import logging
import re

import pytest
from fastapi.testclient import TestClient
from opentelemetry import trace
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter
from opentelemetry.trace import Status, StatusCode

from app.core.config import Settings
from app.main import create_app
from app.observability import telemetry
from app.observability.log_context import CorrelationFilter, request_id_var
from tests.otel import by_name, captured_spans

HEX32 = re.compile(r"^[0-9a-f]{32}$")


def test_one_global_sdk_provider() -> None:
    p = telemetry.provider()
    assert isinstance(p, TracerProvider)
    assert trace.get_tracer_provider() is p
    assert telemetry.provider() is p


def test_export_is_off_unless_enabled() -> None:
    state = telemetry.init_telemetry(Settings(_env_file=None))
    assert state.exporting is False and state.endpoint is None


class FakeOTLP(InMemorySpanExporter):
    def __init__(self, *, endpoint: str, timeout: float) -> None:
        super().__init__()
        self.endpoint = endpoint


def test_export_endpoint_is_otlp_http_and_added_once(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(telemetry, "OTLPSpanExporter", FakeOTLP)  # never leaves the process
    s = Settings(
        _env_file=None, otel_export_enabled=True, otel_exporter_otlp_endpoint="http://127.0.0.1:9/"
    )
    first = telemetry.init_telemetry(s)
    second = telemetry.init_telemetry(s)
    assert first.exporting and first.endpoint == "http://127.0.0.1:9/v1/traces"
    assert second.endpoint == first.endpoint
    assert telemetry.exporter_endpoints().count("http://127.0.0.1:9/v1/traces") == 1


def test_endpoint_with_credentials_is_refused() -> None:
    with pytest.raises(ValueError):
        Settings(_env_file=None, otel_exporter_otlp_endpoint="http://user:pw@127.0.0.1:4318")


def test_redaction_of_attributes_events_and_status() -> None:
    spans = captured_spans()
    tracer = telemetry.tracer()
    with tracer.start_as_current_span("redact-me") as span:
        span.set_attribute("langfuse.observation.input", json.dumps({"text": "my product"}))
        span.set_attribute("gen_ai.prompt.0.content", "the whole prompt")
        span.set_attribute("http.request.header.authorization", ("Bearer abc.def",))
        span.set_attribute("http.request.header.cookie", ("session=xyz",))
        span.set_attribute(
            "url.full", "https://api.telegram.org/bot123456789:AAHdqTcvCH1vGWJxfSeofSAs0K5PALDsaw/x"
        )
        span.set_attribute("url.query", "https://x.test/search?q=fan&api_key=SECRETVALUE1&n=2")
        span.set_attribute("note", "write to owner@example.com")
        span.set_attribute("db.url", "postgresql://dropgenius:dbpass77@127.0.0.1:5432/x")
        span.set_attribute("llm.tokens.prompt", 37)
        span.set_attribute("db.statement", "SELECT users.id FROM users WHERE users.email = %(e)s")
        span.add_event(
            "exception",
            {"exception.message": "failed for a@b.co password=hunter2", "exception.type": "X"},
        )
        span.set_status(Status(StatusCode.ERROR, "token=supersecret1 for c@d.org"))
    exported = by_name(spans.get_finished_spans(), "redact-me")
    attrs = dict(exported.attributes or {})
    dumped = json.dumps(
        {
            "a": attrs,
            "e": [dict(e.attributes or {}) for e in exported.events],
            "s": exported.status.description,
        },
        default=str,
    )
    for leaked in (
        "my product",
        "the whole prompt",
        "abc.def",
        "session=xyz",
        "AAHdqTcvCH1vGWJxfSeofSAs0K5PALDsaw",
        "SECRETVALUE1",
        "owner@example.com",
        "dbpass77",
        "a@b.co",
        "hunter2",
        "supersecret1",
        "c@d.org",
    ):
        assert leaked not in dumped, leaked
    assert attrs["llm.tokens.prompt"] == 37
    assert attrs["db.statement"].startswith("SELECT users.id")
    assert "q=fan" in attrs["url.query"]
    assert exported.status.status_code is StatusCode.ERROR


@pytest.fixture
def app_client() -> TestClient:
    app = create_app(Settings(_env_file=None, app_env="test", rate_limit_backend="memory"))

    def boom() -> None:
        raise RuntimeError("token=leakedvalue9 for x@y.org")

    app.add_api_route("/api/v1/boom", boom, methods=["GET"])
    return TestClient(app, raise_server_exceptions=False)


def test_responses_carry_request_and_trace_ids(app_client: TestClient) -> None:
    spans = captured_spans()
    r = app_client.get("/api/v1/auth/me", headers={"X-Request-ID": "req-123"})
    assert r.status_code == 401
    assert r.headers["X-Request-ID"] == "req-123"
    trace_id = r.headers["X-Trace-ID"]
    assert HEX32.match(trace_id)
    server = by_name(spans.get_finished_spans(), "GET /api/v1/auth/me")
    assert format(server.context.trace_id, "032x") == trace_id
    assert (server.attributes or {})["dropgenius.request_id"] == "req-123"


def test_unhandled_error_returns_ids_and_is_redacted(app_client: TestClient) -> None:
    spans = captured_spans()
    r = app_client.get("/api/v1/boom")
    assert r.status_code == 500
    body = r.json()
    assert body["detail"] == "Internal server error"
    assert body["request_id"] == r.headers["X-Request-ID"]
    assert body["trace_id"] == r.headers["X-Trace-ID"]
    assert HEX32.match(body["trace_id"])
    assert r.headers["X-Content-Type-Options"] == "nosniff"
    assert r.headers["Cache-Control"] == "no-store"
    assert "leakedvalue9" not in r.text
    server = by_name(spans.get_finished_spans(), "GET /api/v1/boom")
    assert server.status.status_code is StatusCode.ERROR
    dumped = json.dumps(
        [server.status.description, [dict(e.attributes or {}) for e in server.events]],
        default=str,
    )
    assert "leakedvalue9" not in dumped and "x@y.org" not in dumped


def test_log_records_carry_ids_and_are_masked() -> None:
    record = logging.LogRecord(
        "app.x", logging.WARNING, __file__, 1, "mail %s api_key=%s", ("o@e.com", "abc123"), None
    )
    token = request_id_var.set("req-9")
    try:
        with telemetry.tracer().start_as_current_span("log-span") as span:
            assert CorrelationFilter().filter(record)
            expected = format(span.get_span_context().trace_id, "032x")
    finally:
        request_id_var.reset(token)
    assert record.request_id == "req-9"  # type: ignore[attr-defined]
    assert record.trace_id == expected  # type: ignore[attr-defined]
    message = record.getMessage()
    assert "o@e.com" not in message and "abc123" not in message


def test_log_records_outside_a_request() -> None:
    record = logging.LogRecord("app.x", logging.INFO, __file__, 1, "plain", None, None)
    assert CorrelationFilter().filter(record)
    assert record.request_id == "-" and record.trace_id == "-"  # type: ignore[attr-defined]


def test_incoming_baggage_is_ignored() -> None:
    # Review finding: baggage headers became Langfuse trace fields (forged user/session).
    from opentelemetry import baggage, propagate

    import app.observability.telemetry  # noqa: F401 - sets the global propagator

    ctx = propagate.extract(
        {
            "baggage": "langfuse_user_id=someone-else,langfuse_session_id=forged",
            "traceparent": "00-" + "a" * 32 + "-" + "b" * 16 + "-01",
        }
    )
    assert baggage.get_all(ctx) == {}
