"""Langfuse tracing: one client per process, secrets masked before export.

Tracing is optional. Without both Langfuse keys, or if the client fails to start,
the app uses the plain OpenAI client and records nothing outside the machine.
A tracing problem must never break a request.
"""

import json
import logging
import re
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from typing import Any

from langfuse import Langfuse, propagate_attributes
from langfuse.span_filter import is_default_export_span
from langfuse.types import MaskOtelSpansParams, MaskOtelSpansResult, OtelSpanPatch
from opentelemetry.sdk.trace import ReadableSpan
from opentelemetry.sdk.trace.export import SpanExporter

from app.core.config import Settings

logger = logging.getLogger(__name__)

# --- masking -----------------------------------------------------------------

_BEARER = re.compile(r"(?i)\bBearer\s+[A-Za-z0-9._~+/=-]+")
_LANGFUSE_KEY = re.compile(r"\b[sp]k-lf-[A-Za-z0-9-]+")
_API_KEY = re.compile(r"\bsk-[A-Za-z0-9_-]{20,}")
_GOOGLE_KEY = re.compile(r"\bAIza[0-9A-Za-z_-]{35}")
# "password: x", "api_key=x", and quoted forms ('password': 'x', "token": "x") typed into
# free text or a printed dict. "password is x" is not caught (best effort).
_INLINE_SECRET = re.compile(
    r"(?i)\b(password|passwd|pwd|secret|api[_-]?key|access[_-]?token|token)"
    r"([\"']?\s*[:=]\s*[\"']?)[^\s\"',;}]+"
)
_BASIC_AUTH = re.compile(r"(?i)\bBasic\s+[A-Za-z0-9+/=]{8,}")
# Bounded parts (RFC limits) keep this linear: an unbounded `+@...+` took ~2 s on 20k
# adversarial chars. \w also covers non-English addresses such as jürgen@münchen.de.
_EMAIL = re.compile(r"[\w.%+-]{1,64}@[\w-]{1,63}(?:\.[\w-]{1,63}){1,8}")
# 10-14 digits (more with a +country code), optional space/dash separators. Digits touching
# "-" or ":" belong to a UUID or timestamp, never a phone; those must stay intact so runs
# can be matched to their traces. Still masked by design: any free-standing 10+ digit
# number (e.g. a Unix timestamp or an ISBN).
_PHONE = re.compile(r"(?<![\w.+:-])(?:\+\d{1,3}[\s-]?)?(?:\d[\s-]?){9,13}\d(?![\w.:-])")
# Whole-key match, so counters like "prompt_tokens"/"max_tokens" are kept.
_SENSITIVE_KEY = re.compile(
    r"(?i)^(.*[_-])?(password|passwd|secret|api[_-]?key|authorization|access[_-]?token"
    r"|refresh[_-]?token|token|cookie|set[_-]cookie|private[_-]?key)$"
)
# Telegram bot tokens travel in the URL path (/bot<id>:<secret>/...).
_BOT_TOKEN = re.compile(r"\bbot\d{5,}:[A-Za-z0-9_-]{20,}")
# Credentials in a URL: user:password@host, or ?key=... style query parameters.
_URL_USERINFO = re.compile(r"(://)[^/\s:@]{1,256}:[^/\s@]{1,256}@")
_URL_SECRET_PARAM = re.compile(
    r"(?i)([?&](?:key|api[_-]?key|token|access[_-]?token|secret|password|sig|signature)=)[^&#\s]+"
)


def _mask_text(text: str) -> str:
    text = _BOT_TOKEN.sub("bot[REDACTED]", text)
    text = _URL_USERINFO.sub(r"\1[REDACTED]@", text)
    text = _URL_SECRET_PARAM.sub(r"\1[REDACTED]", text)
    text = _BEARER.sub("Bearer [REDACTED]", text)
    text = _LANGFUSE_KEY.sub("[REDACTED_KEY]", text)
    text = _API_KEY.sub("[REDACTED_KEY]", text)
    text = _GOOGLE_KEY.sub("[REDACTED_KEY]", text)
    text = _BASIC_AUTH.sub("Basic [REDACTED]", text)
    text = _INLINE_SECRET.sub(r"\1\2[REDACTED]", text)
    text = _EMAIL.sub("[EMAIL]", text)  # before phones: an address may start with digits
    return _PHONE.sub("[PHONE]", text)


def _mask_json(value: Any) -> Any:
    if isinstance(value, dict):
        return {
            k: "[REDACTED]" if _SENSITIVE_KEY.match(str(k)) else _mask_json(v)
            for k, v in value.items()
        }
    if isinstance(value, list):
        return [_mask_json(v) for v in value]
    if isinstance(value, str):
        return _mask_text(value)
    return value


def _mask_attribute(value: Any) -> Any:
    """Masked copy of one span attribute value (JSON strings are masked structurally)."""
    if isinstance(value, str):
        try:
            decoded = json.loads(value)
        except ValueError:
            return _mask_text(value)
        if isinstance(decoded, (dict, list)):
            masked = _mask_json(decoded)
            return value if masked == decoded else json.dumps(masked, ensure_ascii=False)
        return _mask_text(value)
    if isinstance(value, (list, tuple)):
        return type(value)(_mask_attribute(v) for v in value)
    return value


def mask_text(text: str) -> str:
    """Redact secrets, keys, emails and phone numbers in free text (logs, span text)."""
    return _mask_text(text)


def mask_value(value: Any) -> Any:
    """Masked copy of one telemetry value (JSON strings are masked structurally)."""
    return _mask_attribute(value)


def is_sensitive_key(key: str) -> bool:
    """True for keys naming a secret, including flattened ones such as
    `http.request.header.authorization` or `langfuse.observation.metadata.api_key`."""
    return bool(_SENSITIVE_KEY.match(key) or _SENSITIVE_KEY.match(key.rsplit(".", 1)[-1]))


def mask_otel_spans(*, params: MaskOtelSpansParams) -> MaskOtelSpansResult | None:
    """Export-time hook: redact secrets, keys, and email addresses in every span."""
    patches = {}
    for identifier, span in params.spans.items():
        changed = {}
        for key, value in span.attributes.items():
            masked = _mask_attribute(value)
            if masked != value:
                changed[key] = masked
        if changed:
            patches[identifier] = OtelSpanPatch(set_attributes=changed)
    return MaskOtelSpansResult(span_patches=patches) if patches else None


# --- client lifecycle ----------------------------------------------------------


@dataclass
class TracingState:
    enabled: bool
    client: Langfuse | None


OWN_SCOPE = "dropgenius"  # our workflow/node/agent/tool/model spans (see spans.py)


def export_to_langfuse(span: ReadableSpan) -> bool:
    """Langfuse gets its own spans, model spans, and our agent spans — never the FastAPI,
    database, Redis or HTTP-client spans (those go to the OTel backend only)."""
    scope = span.instrumentation_scope
    return is_default_export_span(span) or (scope is not None and scope.name == OWN_SCOPE)


def init_tracing(settings: Settings, *, span_exporter: SpanExporter | None = None) -> TracingState:
    """Start Langfuse when both keys are configured; otherwise return a disabled state.

    When enabled, importing `langfuse.openai` instruments the OpenAI SDK *in place*
    (process-wide), so every `openai.OpenAI` client is traced from then on.
    `span_exporter` replaces the network exporter (tests only).
    """
    if not settings.langfuse_enabled:
        return TracingState(False, None)
    try:
        client = Langfuse(
            public_key=settings.langfuse_public_key,
            secret_key=settings.langfuse_secret_key.get_secret_value(),
            base_url=settings.langfuse_base_url,
            environment=settings.app_env,
            release=settings.app_version,
            mask_otel_spans=mask_otel_spans,
            span_exporter=span_exporter,
            should_export_span=export_to_langfuse,
        )
        # Import after the client exists so the integration reuses this single instance.
        import langfuse.openai  # noqa: F401
    except Exception as exc:  # noqa: BLE001 - tracing must never stop the app
        logger.warning("Langfuse tracing disabled: failed to start (%s)", type(exc).__name__)
        return TracingState(False, None)
    return TracingState(True, client)


def shutdown_tracing(tracing: TracingState) -> None:
    """Send buffered traces and stop background exporters (call on app shutdown)."""
    if tracing.client is None:
        return
    try:
        tracing.client.flush()
        tracing.client.shutdown()
    except Exception as exc:  # noqa: BLE001
        logger.warning("Langfuse shutdown failed (%s)", type(exc).__name__)


# --- workflow spans ------------------------------------------------------------


@dataclass
class WorkflowHandle:
    trace_id: str | None = None
    _span: Any = field(default=None, repr=False)

    def set_output(self, output: dict[str, Any]) -> None:
        if self._span is not None:
            self._span.update(output=output)


@contextmanager
def traced_workflow(
    tracing: TracingState,
    *,
    name: str,
    input: dict[str, Any],
    user_id: str | None,
    metadata: dict[str, str],
) -> Iterator[WorkflowHandle]:
    """Root span for one agent workflow; model calls inside it nest beneath it.

    `input` should be a summary (sizes, flags), not raw user content.
    """
    client = tracing.client
    if not tracing.enabled or client is None:
        yield WorkflowHandle()
        return
    # Phase 8: the workflow stays in the request's trace (one trace id for Jaeger and
    # Langfuse). Langfuse does not export the FastAPI span above it, and marks this span
    # as the trace's application root instead (`langfuse.internal.is_app_root`), so the
    # Langfuse view still starts here. (Phase 2 started from an empty context instead.)
    with propagate_attributes(user_id=user_id, metadata=metadata, trace_name=name):
        with client.start_as_current_observation(as_type="span", name=name, input=input) as span:
            handle = WorkflowHandle(trace_id=client.get_current_trace_id(), _span=span)
            try:
                yield handle
            except Exception as exc:
                span.update(level="ERROR", status_message=type(exc).__name__)
                raise


def trace_url(tracing: TracingState, trace_id: str | None) -> str | None:
    """Link to the trace in the Langfuse UI, or None (tracing off or lookup failed)."""
    if not tracing.enabled or tracing.client is None or not trace_id:
        return None
    try:
        return tracing.client.get_trace_url(trace_id=trace_id)
    except Exception as exc:  # noqa: BLE001 - a missing link must not fail the request
        logger.warning("Could not build Langfuse trace URL (%s)", type(exc).__name__)
        return None
