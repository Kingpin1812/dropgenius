"""OpenTelemetry for the whole backend: one tracer provider, opt-in export, redaction.

Spans are always created, so every request and log line has a trace id even when nothing
is exported. Spans leave the process only with OTEL_EXPORT_ENABLED=true, over OTLP/HTTP to
the local OpenTelemetry Collector (port 4318), after `RedactingSpanExporter` removed model
prompts/outputs and masked secrets, keys and email addresses.

The provider is process-wide and registered as the global provider *before* Langfuse
starts, so Langfuse adds its own processor to the same provider: Langfuse spans and
application spans share one trace id (Langfuse still exports only its own spans and our
"dropgenius" scope; see `tracing.py`).
"""

import logging
import re
import threading
import weakref
from collections.abc import Iterator, Sequence
from contextlib import contextmanager
from dataclasses import dataclass
from typing import Any

from opentelemetry import context as otel_context
from opentelemetry import propagate, trace
from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import Event, ReadableSpan, TracerProvider
from opentelemetry.sdk.trace.export import BatchSpanProcessor, SpanExporter, SpanExportResult
from opentelemetry.trace import Status
from opentelemetry.trace.propagation.tracecontext import TraceContextTextMapPropagator

from app.core.config import Settings
from app.observability.tracing import is_sensitive_key, mask_text, mask_value

logger = logging.getLogger(__name__)

TRACER_NAME = "dropgenius"
# Accept only W3C trace context from callers. The default also reads `baggage`, which
# Langfuse turns into trace fields (user id, session, environment): a caller could forge them.
propagate.set_global_textmap(TraceContextTextMapPropagator())
REDACTED = "[REDACTED]"
# Prompt and answer payloads never leave for the trace store (Langfuse has its own masking
# and is where model input/output belongs, by design).
_PAYLOAD_KEY = re.compile(
    r"^(langfuse\.(observation|trace)\.(input|output)"
    r"|gen_ai\.(prompt|completion|input|output|system_instructions)(\..*)?"
    r"|llm\.(input|output)_messages(\..*)?)$"
)

_lock = threading.Lock()
_provider: TracerProvider | None = None
_endpoints: list[str] = []
_libraries_instrumented = False


def provider() -> TracerProvider:
    """The process-wide SDK tracer provider (registered globally on first use)."""
    global _provider
    with _lock:
        if _provider is None:
            current = trace.get_tracer_provider()
            if isinstance(current, TracerProvider):  # someone registered one already
                _provider = current
            else:
                _provider = TracerProvider(
                    resource=Resource.create({"service.name": "dropgenius-backend"})
                )
                trace.set_tracer_provider(_provider)
        return _provider


def tracer() -> trace.Tracer:
    """Tracer for our own spans (workflow, node, agent, tool, model call)."""
    return provider().get_tracer(TRACER_NAME)


# --- redaction -----------------------------------------------------------------------


def _redact_attributes(attributes: Any) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for key, value in dict(attributes or {}).items():
        if _PAYLOAD_KEY.match(key) or is_sensitive_key(key):
            out[key] = REDACTED
        else:
            out[key] = mask_value(value)
    return out


def redact_span(span: ReadableSpan) -> ReadableSpan:
    """Copy of `span` safe to store outside the process."""
    events = [
        Event(name=e.name, attributes=_redact_attributes(e.attributes), timestamp=e.timestamp)
        for e in span.events
    ]
    status = span.status
    if status.description:
        status = Status(status.status_code, mask_text(status.description))
    return ReadableSpan(
        name=span.name,
        context=span.context,
        parent=span.parent,
        resource=span.resource,
        attributes=_redact_attributes(span.attributes),
        events=events,
        links=span.links,
        kind=span.kind,
        status=status,
        start_time=span.start_time,
        end_time=span.end_time,
        instrumentation_scope=span.instrumentation_scope,
    )


class RedactingSpanExporter(SpanExporter):
    """Wraps an exporter; every span is redacted before it is handed on."""

    def __init__(self, inner: SpanExporter) -> None:
        self._inner = inner

    def export(self, spans: Sequence[ReadableSpan]) -> SpanExportResult:
        return self._inner.export([redact_span(s) for s in spans])

    def shutdown(self) -> None:
        self._inner.shutdown()

    def force_flush(self, timeout_millis: int = 30000) -> bool:
        return self._inner.force_flush(timeout_millis)


# --- setup -------------------------------------------------------------------------


@dataclass(frozen=True)
class TelemetryState:
    exporting: bool
    endpoint: str | None


def exporter_endpoints() -> list[str]:
    """OTLP endpoints spans are exported to (diagnostics and tests)."""
    with _lock:
        return list(_endpoints)


def _instrument_libraries() -> None:
    """Redis client spans: a process-wide patch, applied once."""
    global _libraries_instrumented
    with _lock:
        if _libraries_instrumented:
            return
        _libraries_instrumented = True
    from opentelemetry.instrumentation.redis import RedisInstrumentor

    RedisInstrumentor().instrument(tracer_provider=provider())


_traced_engines: "weakref.WeakSet[Any]" = weakref.WeakSet()


def instrument_engine(engine: Any) -> None:
    """Database spans for one SQLAlchemy engine (SQL text only, never bound values).

    Uses the instrumentation's engine tracer directly: its global `instrument()` refuses
    SQLAlchemy 2.1 by version number and also patches the asyncio extension (needs
    greenlet, which we do not use). The tracer relies only on the stable engine event API,
    which 2.1 keeps; `tests/integration/test_observability_trace.py` proves the spans.
    """
    from opentelemetry import metrics
    from opentelemetry.instrumentation.sqlalchemy.engine import EngineTracer

    with _lock:
        if engine in _traced_engines:
            return
        _traced_engines.add(engine)
    sql_tracer = provider().get_tracer("opentelemetry.instrumentation.sqlalchemy")
    usage = metrics.get_meter("opentelemetry.instrumentation.sqlalchemy").create_up_down_counter(
        "db.client.connections.usage"
    )
    EngineTracer(sql_tracer, engine, usage)  # type: ignore[no-untyped-call]


def init_telemetry(settings: Settings) -> TelemetryState:
    """Set up tracing for this process; adds the OTLP exporter once per endpoint."""
    provider()
    _instrument_libraries()
    if not settings.otel_export_enabled:
        return TelemetryState(False, None)
    endpoint = settings.otel_exporter_otlp_endpoint.rstrip("/") + "/v1/traces"
    tracer_provider = provider()
    with _lock:
        if endpoint not in _endpoints:
            exporter = OTLPSpanExporter(endpoint=endpoint, timeout=5)
            tracer_provider.add_span_processor(BatchSpanProcessor(RedactingSpanExporter(exporter)))
            _endpoints.append(endpoint)
    if settings.otel_exporter_otlp_endpoint.rstrip("/").endswith(":4317"):
        logger.warning("OTLP export uses HTTP (port 4318); port 4317 is the gRPC port")
    return TelemetryState(True, endpoint)


def flush_telemetry() -> None:
    """Send buffered spans (app shutdown). The provider stays: it is process-wide."""
    try:
        provider().force_flush(timeout_millis=5000)
    except Exception as exc:  # noqa: BLE001 - telemetry must never break shutdown
        logger.warning("Span flush failed (%s)", type(exc).__name__)


def instrument_app(app: Any) -> None:
    """Server spans for every request except health checks and metric scrapes."""
    from opentelemetry.instrumentation.fastapi import FastAPIInstrumentor

    FastAPIInstrumentor.instrument_app(
        app,
        tracer_provider=provider(),
        excluded_urls="/health$,/ready$,/metrics$",  # whole paths only
        exclude_spans=["receive", "send"],
    )


def instrument_http_client(client: Any) -> None:
    """Client spans for one httpx client (outgoing calls to external providers)."""
    from opentelemetry.instrumentation.httpx import HTTPXClientInstrumentor

    HTTPXClientInstrumentor.instrument_client(client, tracer_provider=provider())


# --- correlation -------------------------------------------------------------------


def current_trace_id() -> str | None:
    """The active trace id as 32 hex characters, or None outside any span."""
    ctx = trace.get_current_span().get_span_context()
    return format(ctx.trace_id, "032x") if ctx.is_valid else None


def inject_context() -> dict[str, str]:
    """The active trace context as W3C headers, to continue it in background work."""
    carrier: dict[str, str] = {}
    propagate.inject(carrier)
    return carrier


@contextmanager
def continued_context(carrier: dict[str, str] | None) -> Iterator[None]:
    """Run the block inside the trace context captured by `inject_context`."""
    if not carrier:
        yield
        return
    token = otel_context.attach(propagate.extract(carrier))
    try:
        yield
    finally:
        otel_context.detach(token)
