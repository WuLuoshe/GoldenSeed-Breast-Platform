"""Keep unexpected HTTP exceptions from reaching the server logger."""

import logging

from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Receive, Scope, Send

log = logging.getLogger(__name__)


class PrivateHTTPErrors:
    def __init__(self, app: ASGIApp):
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        started = False

        async def track_start(message):
            nonlocal started
            if message["type"] == "http.response.start":
                started = True
            await send(message)

        try:
            await self.app(scope, receive, track_start)
            return
        except Exception as exc:
            log.error("INTERNAL_ERROR (%s)", type(exc).__name__)

        # Leave the exception handler before sending or raising so a later
        # transport error cannot carry the private exception as its context.
        if started:
            raise RuntimeError("API response interrupted")

        response = JSONResponse(status_code=500, content={"detail": {
            "code": "INTERNAL_ERROR", "message": "Operation could not be completed",
        }})
        await response(scope, receive, send)
