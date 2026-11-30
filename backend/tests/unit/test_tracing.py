import json
import uuid
from typing import Any

import pytest
from langfuse.types import MaskOtelSpansParams, OtelSpanData, OtelSpanIdentifier
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter

from app.core.config import Settings
from app.observability import tracing as tracing_module
from app.observability.tracing import (
    TracingState,
    init_tracing,
    mask_otel_spans,
    trace_url,
    traced_workflow,
)


def params(attributes: dict[str, Any]) -> tuple[OtelSpanIdentifier, MaskOtelSpansParams]:
    ident = OtelSpanIdentifier(trace_id="0" * 32, span_id="1" * 16)
    span = OtelSpanData(
        trace_id="0" * 32,
        span_id="1" * 16,
        parent_span_id=None,
        name="extract-product",
        instrumentation_scope_name="test",
        instrumentation_scope_version=None,
        attributes=attributes,
        resource_attributes={},
    )
    return ident, MaskOtelSpansParams(spans={ident: span})


def test_tracing_disabled_without_keys() -> None:
    t = init_tracing(Settings(_env_file=None))
    assert t.enabled is False
    assert t.client is None
    with traced_workflow(t, name="x", input={}, user_id=None, metadata={}) as h:
        h.set_output({"ok": True})
    assert h.trace_id is None
    assert trace_url(t, None) is None


def test_disabled_workflow_reraises_errors() -> None:
    t = init_tracing(Settings(_env_file=None))
    with pytest.raises(RuntimeError):
        with traced_workflow(t, name="x", input={}, user_id=None, metadata={}):
            raise RuntimeError("boom")


def enabled_settings() -> Settings:
    # Langfuse keeps one client per public key per process: a unique key per test
    # keeps each test's exporter separate.
    return Settings(
        _env_file=None,
        langfuse_public_key=f"pk-lf-test-{uuid.uuid4().hex}",
        langfuse_secret_key="sk-lf-test",
        langfuse_base_url="http://127.0.0.1:9",
    )


def test_tracing_enabled_instruments_openai() -> None:
    t = init_tracing(enabled_settings(), span_exporter=InMemorySpanExporter())
    try:
        assert t.enabled is True
        assert t.client is not None
        # langfuse.openai instruments the OpenAI SDK in place (it does not subclass it)
        from openai.resources.chat.completions import Completions

        assert type(Completions.create).__name__ == "BoundFunctionWrapper"
        with traced_workflow(
            t, name="unit-test", input={"n": 1}, user_id="u-1", metadata={"k": "v"}
        ) as h:
            h.set_output({"ok": True})
        assert h.trace_id is not None and len(h.trace_id) == 32
    finally:
        assert t.client is not None
        t.client.shutdown()


def test_tracing_init_failure_falls_back_to_disabled(monkeypatch: pytest.MonkeyPatch) -> None:
    def boom(**kwargs: Any) -> None:
        raise RuntimeError("cannot start")

    monkeypatch.setattr(tracing_module, "Langfuse", boom)
    t = init_tracing(
        Settings(_env_file=None, langfuse_public_key="pk-lf-x", langfuse_secret_key="sk-lf-y")
    )
    assert t.enabled is False
    assert t.client is None


def test_mask_redacts_secrets() -> None:
    ident, p = params(
        {
            "langfuse.observation.input": json.dumps(
                {
                    "messages": [{"role": "user", "content": "mail a.b@example.com now"}],
                    "password": "hunter2",
                    "api_key": "abc",
                }
            ),
            "http.header": "Bearer abc.def.ghi",
            "note": "key sk-lf-1234567890abcdef1234 and sk-proj-ABCDEFGHIJKLMNOPQRSTUVWX",
            "langfuse.observation.model.name": "llama3.2:latest",
        }
    )
    result = mask_otel_spans(params=p)
    assert result is not None
    patch = result.span_patches[ident]
    dumped = json.dumps(dict(patch.set_attributes))
    for secret in (
        "a.b@example.com",
        "hunter2",
        "abc.def.ghi",
        "sk-lf-1234567890abcdef1234",
        "sk-proj-ABCDEFGHIJKLMNOPQRSTUVWX",
    ):
        assert secret not in dumped
    assert "[EMAIL]" in dumped
    assert "[REDACTED]" in dumped
    assert "[REDACTED_KEY]" in dumped
    assert (
        "langfuse.observation.model.name" not in patch.set_attributes
    )  # unchanged attrs untouched
    masked_input = json.loads(patch.set_attributes["langfuse.observation.input"])
    assert masked_input["password"] == "[REDACTED]"
    assert masked_input["messages"][0]["role"] == "user"


def test_mask_keeps_token_counts() -> None:
    usage = json.dumps({"prompt_tokens": 37, "completion_tokens": 45, "total_tokens": 82})
    _, p = params({"langfuse.observation.usage_details": usage, "max_tokens": "1024"})
    assert mask_otel_spans(params=p) is None


def test_mask_returns_none_when_clean() -> None:
    _, p = params({"langfuse.observation.output": json.dumps({"name": "Neck fan"}), "n": 3})
    assert mask_otel_spans(params=p) is None


def test_trace_url_none_when_disabled() -> None:
    assert trace_url(TracingState(False, None), "abc") is None


def test_exported_workflow_span_is_masked_and_attributed() -> None:
    exporter = InMemorySpanExporter()
    t = init_tracing(enabled_settings(), span_exporter=exporter)
    assert t.client is not None
    try:
        with traced_workflow(
            t,
            name="masking-check",
            input={"note": "contact me at owner@example.com", "password": "hunter2"},
            user_id="3f2b0c1e-uuid",
            metadata={"prompt_version": "1"},
        ) as h:
            h.set_output({"ok": True})
        t.client.flush()
    finally:
        t.client.shutdown()
    spans = [s for s in exporter.get_finished_spans() if s.name == "masking-check"]
    assert len(spans) == 1
    exported = json.dumps({k: v for k, v in (spans[0].attributes or {}).items()}, default=str)
    assert "owner@example.com" not in exported and "hunter2" not in exported
    assert "[EMAIL]" in exported and "[REDACTED]" in exported
    assert "3f2b0c1e-uuid" in exported  # user id propagated to the trace


def test_app_starts_tracing_and_flushes_on_shutdown(monkeypatch: pytest.MonkeyPatch) -> None:
    from fastapi.testclient import TestClient

    from app.main import create_app

    calls: list[str] = []
    monkeypatch.setattr("app.main.shutdown_tracing", lambda t: calls.append("shutdown"))
    # Startup creates LangGraph's checkpoint tables (never inside a request); no DB here.
    monkeypatch.setattr(
        "app.workflows.runner.Checkpoints.setup", lambda self: calls.append("setup")
    )
    app = create_app(Settings(_env_file=None, app_env="test"))
    assert app.state.tracing.enabled is False
    with TestClient(app):  # runs startup and shutdown
        pass
    assert calls == ["setup", "shutdown"]


def test_workflow_joins_the_request_trace_and_is_the_langfuse_app_root() -> None:
    # Phase 8: one trace id for the request and the AI workflow. Langfuse drops the
    # framework span and marks the workflow as the trace's application root, so the
    # Langfuse view is not an orphan. Our own spans (scope "dropgenius") are exported too.
    from app.observability import telemetry

    exporter = InMemorySpanExporter()
    t = init_tracing(enabled_settings(), span_exporter=exporter)
    assert t.client is not None
    framework_tracer = telemetry.provider().get_tracer("opentelemetry.instrumentation.fastapi")
    try:
        with framework_tracer.start_as_current_span("GET /api/v1/x") as request_span:
            with traced_workflow(t, name="root-check", input={}, user_id=None, metadata={}):
                with telemetry.tracer().start_as_current_span("tool searxng.search"):
                    pass
        t.client.flush()
    finally:
        t.client.shutdown()
    exported = exporter.get_finished_spans()
    names = {s.name for s in exported}
    assert "GET /api/v1/x" not in names  # framework spans never reach Langfuse
    [span] = [s for s in exported if s.name == "root-check"]
    assert span.context.trace_id == request_span.get_span_context().trace_id
    assert (span.attributes or {}).get("langfuse.internal.is_app_root") is True
    [tool] = [s for s in exported if s.name == "tool searxng.search"]
    assert tool.parent is not None and tool.parent.span_id == span.context.span_id


# --- security hardening S5/S6: more masking, and a regex that stays fast ---------------


def test_mask_free_text_secrets_phones_unicode_emails() -> None:
    from app.observability.tracing import _mask_text

    google_key = "AIza" + "B" * 35
    text = (
        f"key {google_key} password: hunter2 api_key=abc123 "
        "call +91 98765 43210 or 9876543210 mail jürgen@münchen.de and a.b@example.co.in"
    )
    out = _mask_text(text)
    for leaked in (google_key, "hunter2", "abc123", "98765 43210", "9876543210", "jürgen", "a.b@"):
        assert leaked not in out, leaked
    assert "password: [REDACTED]" in out


def test_mask_keeps_ordinary_numbers_and_dates() -> None:
    from app.observability.tracing import _mask_text

    text = "traffic 20000+ on 2026-11-21, score 87, max_tokens: 512, price 1,299.00"
    assert _mask_text(text) == text


def test_mask_email_regex_is_fast_on_adversarial_input() -> None:
    import time

    from app.observability.tracing import _mask_text

    for evil in ("a" * 20_000, "a@" * 10_000, "a." * 10_000 + "@", "1-" * 10_000):
        started = time.perf_counter()
        _mask_text(evil)
        assert time.perf_counter() - started < 0.2, evil[:10]


def test_mask_never_changes_ids_or_timestamps() -> None:
    # Review finding: the phone pattern rewrote ~1% of UUIDs (run_id, user_id) and
    # str(datetime), which breaks matching runs to their traces.
    import uuid
    from datetime import UTC, datetime

    from app.observability.tracing import _mask_text

    values = [str(uuid.uuid4()) for _ in range(5000)]
    values += [str(datetime.now(UTC)), "2026-11-21 10:30:00+00:00", uuid.uuid4().hex]
    changed = [v for v in values if _mask_text(v) != v]
    assert changed == []


def test_mask_quoted_and_basic_auth_secrets() -> None:
    from app.observability.tracing import _mask_text

    for text, leaked in (
        ("{'password': 'hunter2'}", "hunter2"),
        ('{"api_key": "abc123xyz"}', "abc123xyz"),
        ("Authorization: Basic dXNlcjpwYXNzd29yZA==", "dXNlcjpwYXNzd29yZA=="),
    ):
        assert leaked not in _mask_text(text), text
