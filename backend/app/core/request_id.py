"""Attach a request ID to every request/response for log and trace correlation.

Pure ASGI (not BaseHTTPMiddleware): the id is in a context variable for every log line of
the request, and is also stored on the request's server span. Responses carry
`X-Request-ID` and, when a trace is active, `X-Trace-ID` (search it in Jaeger/Langfuse).
"""

import re
import uuid

from opentelemetry import trace
from starlette.datastructures import Headers, MutableHeaders
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from app.observability.log_context import request_id_var
from app.observability.telemetry import current_trace_id

REQUEST_ID_HEADER = "X-Request-ID"
TRACE_ID_HEADER = "X-Trace-ID"
_VALID_REQUEST_ID = re.compile(r"[A-Za-z0-9._-]{1,64}")


class RequestIDMiddleware:
    """Reuse a well-formed incoming X-Request-ID, otherwise generate a new one.

    Client-supplied values are untrusted: anything outside a short safe
    character set is replaced so it cannot pollute logs or headers.
    """

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        incoming = Headers(scope=scope).get(REQUEST_ID_HEADER, "")
        request_id = incoming if _VALID_REQUEST_ID.fullmatch(incoming) else uuid.uuid4().hex
        scope.setdefault("state", {})["request_id"] = request_id  # = request.state.request_id
        span = trace.get_current_span()
        if span.is_recording():
            span.set_attribute("dropgenius.request_id", request_id)
        trace_id = current_trace_id()

        async def send_with_ids(message: Message) -> None:
            if message["type"] == "http.response.start":
                headers = MutableHeaders(scope=message)
                headers[REQUEST_ID_HEADER] = request_id
                if trace_id and TRACE_ID_HEADER not in headers:
                    headers[TRACE_ID_HEADER] = trace_id
            await send(message)

        token = request_id_var.set(request_id)
        try:
            await self.app(scope, receive, send_with_ids)
        finally:
            request_id_var.reset(token)
