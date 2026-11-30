"""Log correlation: every app log line carries the request id and trace id, masked.

Format: `2026-11-27 10:00:00 WARNING app.workflows.runner [request_id=… trace_id=…] message`.
Search the trace id in Jaeger (or Langfuse for AI calls) to see what the request did.
"""

import logging
from contextvars import ContextVar

from app.observability.tracing import mask_text

request_id_var: ContextVar[str | None] = ContextVar("request_id", default=None)

LOG_FORMAT = (
    "%(asctime)s %(levelname)s %(name)s [request_id=%(request_id)s trace_id=%(trace_id)s] "
    "%(message)s"
)
_MARKER = "_dropgenius_handler"


class CorrelationFilter(logging.Filter):
    """Adds `request_id` and `trace_id` to a record and masks secrets in its message."""

    def filter(self, record: logging.LogRecord) -> bool:
        from app.observability.telemetry import current_trace_id

        record.request_id = request_id_var.get() or "-"
        record.trace_id = current_trace_id() or "-"
        try:
            message = record.getMessage()
        except (TypeError, ValueError):
            return True  # a broken format string is logging's problem, not ours
        masked = mask_text(message)
        if masked != message:
            record.msg, record.args = masked, None
        return True


def configure_logging() -> None:
    """One handler on the `app` logger (idempotent). Records still propagate to the root
    logger, so pytest and any host logging setup keep working."""
    app_logger = logging.getLogger("app")
    if any(getattr(h, _MARKER, False) for h in app_logger.handlers):
        return
    handler = logging.StreamHandler()
    handler.setFormatter(logging.Formatter(LOG_FORMAT))
    handler.addFilter(CorrelationFilter())
    setattr(handler, _MARKER, True)
    app_logger.addHandler(handler)
    if app_logger.level == logging.NOTSET:
        app_logger.setLevel(logging.INFO)
