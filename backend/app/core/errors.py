"""Unhandled errors: a 500 that says which request and trace to look up, nothing else.

Starlette answers unhandled exceptions in its outermost error middleware, outside our own
middleware, so this response sets the id and security headers itself. The exception text
is never returned (it may contain internals); it is recorded, masked, on the trace.
"""

import logging

from starlette.requests import Request
from starlette.responses import JSONResponse

from app.core.request_id import REQUEST_ID_HEADER, TRACE_ID_HEADER
from app.core.security_headers import _ALWAYS as SECURITY_HEADERS
from app.observability.telemetry import current_trace_id

logger = logging.getLogger(__name__)


async def unhandled_error_handler(request: Request, exc: Exception) -> JSONResponse:
    request_id = request.scope.get("state", {}).get("request_id")
    trace_id = current_trace_id()
    logger.error(
        "Unhandled error on %s %s (%s)", request.method, request.url.path, type(exc).__name__
    )
    headers = dict(SECURITY_HEADERS)
    if request.url.path.startswith("/api/"):
        headers["Cache-Control"] = "no-store"
    if request_id:
        headers[REQUEST_ID_HEADER] = request_id
    if trace_id:
        headers[TRACE_ID_HEADER] = trace_id
    return JSONResponse(
        status_code=500,
        content={"detail": "Internal server error", "request_id": request_id, "trace_id": trace_id},
        headers=headers,
    )
