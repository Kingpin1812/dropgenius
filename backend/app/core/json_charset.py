"""Label JSON responses as UTF-8.

JSON is always UTF-8 (RFC 8259), but Windows PowerShell 5.1's Invoke-RestMethod decodes a
response without an explicit charset as ISO-8859-1, so "Café" shows as "CafÃ©". Adding
`charset=utf-8` is harmless for every other client.
"""

from collections.abc import Awaitable, Callable

from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import Response


class JSONCharsetMiddleware(BaseHTTPMiddleware):
    async def dispatch(
        self, request: Request, call_next: Callable[[Request], Awaitable[Response]]
    ) -> Response:
        response = await call_next(request)
        if response.headers.get("content-type") == "application/json":
            response.headers["content-type"] = "application/json; charset=utf-8"
        return response
