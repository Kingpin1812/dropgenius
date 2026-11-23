"""Reject request bodies over MAX_BODY_BYTES with 413 (pure ASGI middleware).

Every endpoint today takes small JSON, so a large body is either a mistake or an attempt
to tie up memory. A declared Content-Length is checked first; chunked bodies (no length)
are counted as they arrive, so a lying or missing header cannot get past the cap.
"""

import json
import logging

from starlette.types import ASGIApp, Message, Receive, Scope, Send

logger = logging.getLogger(__name__)

MAX_BODY_BYTES = 256 * 1024
_DETAIL = json.dumps({"detail": "Request body too large"}).encode()


async def _send_413(send: Send) -> None:
    await send(
        {
            "type": "http.response.start",
            "status": 413,
            "headers": [
                (b"content-type", b"application/json; charset=utf-8"),
                (b"content-length", str(len(_DETAIL)).encode()),
                (b"connection", b"close"),
            ],
        }
    )
    await send({"type": "http.response.body", "body": _DETAIL})


class BodySizeLimitMiddleware:
    def __init__(self, app: ASGIApp, max_bytes: int = MAX_BODY_BYTES) -> None:
        self.app = app
        self.max_bytes = max_bytes

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        for name, value in scope["headers"]:
            if name == b"content-length":
                try:
                    declared = int(value)
                except ValueError:
                    declared = self.max_bytes + 1  # unparseable: refuse
                if declared > self.max_bytes:
                    await _send_413(send)
                    return

        received = 0
        started = rejected = False

        async def limited_receive() -> Message:
            # Raising here would not work: FastAPI turns any body-read error into a 400.
            # Instead answer 413 ourselves and tell the app the client went away.
            nonlocal received, started, rejected
            if rejected:
                return {"type": "http.disconnect"}
            message = await receive()
            if message["type"] == "http.request":
                received += len(message.get("body", b""))
                if received > self.max_bytes:
                    rejected = True
                    if not started:
                        started = True
                        await _send_413(send)
                    return {"type": "http.disconnect"}
            return message

        async def tracking_send(message: Message) -> None:
            nonlocal started
            if rejected:
                return  # the 413 has been sent; drop whatever the app answers
            if message["type"] == "http.response.start":
                started = True
            await send(message)

        try:
            await self.app(scope, limited_receive, tracking_send)
        except Exception as exc:
            if not rejected:
                raise  # a real error: let the normal handlers see it
            # Expected after a 413 (the app sees a disconnect); logged in case it is not.
            logger.debug("Error after oversized body was refused (%s)", type(exc).__name__)
