"""Test helper: capture finished spans in memory, after the same redaction as OTLP export.

One exporter for the whole test process (a span processor cannot be removed from the
provider); each test clears it first.
"""

from opentelemetry.sdk.trace import ReadableSpan
from opentelemetry.sdk.trace.export import SimpleSpanProcessor
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter

from app.observability import telemetry

_exporter: InMemorySpanExporter | None = None


def captured_spans() -> InMemorySpanExporter:
    """The shared in-memory exporter, cleared. Spans reach it redacted, like the collector."""
    global _exporter
    if _exporter is None:
        _exporter = InMemorySpanExporter()
        telemetry.provider().add_span_processor(
            SimpleSpanProcessor(telemetry.RedactingSpanExporter(_exporter))
        )
    _exporter.clear()
    return _exporter


def by_name(spans: tuple[ReadableSpan, ...] | list[ReadableSpan], name: str) -> ReadableSpan:
    matches = [s for s in spans if s.name == name]
    assert len(matches) == 1, (name, [s.name for s in spans])
    return matches[0]
