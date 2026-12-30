"""Enforce request limits before parsing and keep private data out of logs and caches."""
import asyncio

from fastapi.routing import APIRoute
from starlette.datastructures import MutableHeaders
from starlette.requests import Request
from starlette.responses import JSONResponse

from . import settings as cfg
from .domain import Problem
from .measurements import MeasurementInput, measurement_json

JSON_MAX_BYTES = 1024 * 1024
BODY_TIMEOUT = 30
ACTIVE_REQUESTS = 16
HEALTH_ACTIVE_REQUESTS = 4


class _MeasurementRequest(Request):
    async def json(self):
        if not hasattr(self, "_measurements"):
            self._measurements = measurement_json(await self.body())
        return self._measurements


class JSONInputRoute(APIRoute):
    def get_route_handler(self):
        handler = super().get_route_handler()
        if self.body_field is None:
            return handler
        model = self.body_field.field_info.annotation
        exact = isinstance(model, type) and issubclass(model, MeasurementInput)

        async def validate_input(request):
            if exact:
                request = _MeasurementRequest(request.scope, request.receive)
            try:
                value = await request.json()
            except (ValueError, RecursionError):
                return await handler(request)
            pending = [value]
            while pending:
                value = pending.pop()
                if isinstance(value, str) and "\x00" in value:
                    raise Problem(422, "VALIDATION_ERROR", "Request strings cannot contain NUL")
                if isinstance(value, dict):
                    pending.extend(value)
                    pending.extend(value.values())
                elif isinstance(value, list):
                    pending.extend(value)
            return await handler(request)

        return validate_input


class HTTPGuard:
    def __init__(self, app):
        self.app = app
        self.active = 0
        self.health_active = 0

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        path = scope["path"]
        root = scope.get("root_path", "").rstrip("/")
        if root and path.startswith(root + "/"):
            path = path[len(root):]
        parts = path.strip("/").split("/")
        raw_upload = (scope["method"] == "POST" and len(parts) == 4
                      and parts[:2] == ["v1", "encounters"])
        limit, size_code = JSON_MAX_BYTES, "BODY_TOO_LARGE"
        if scope["method"] == "POST" and parts == ["v1", "kb", "documents", "file"]:
            limit, size_code = 3 * 1024 * 1024, "KB_FILE_TOO_LARGE"
        elif raw_upload and parts[-1] == "images":
            limit, size_code = cfg.MAX_BYTES, "IMAGE_TOO_LARGE"
        elif raw_upload and parts[-1] == "ct-studies":
            limit, size_code = cfg.MAX_CT_BYTES, "IMAGE_TOO_LARGE"

        received = 0
        deadline = asyncio.get_running_loop().time() + BODY_TIMEOUT

        async def guarded_receive():
            nonlocal received
            try:
                async with asyncio.timeout_at(deadline):
                    message = await receive()
            except TimeoutError:
                raise Problem(408, "BODY_TIMEOUT", "Request body did not arrive in time") from None
            if message["type"] == "http.request":
                received += len(message.get("body", b""))
                if received > limit:
                    raise Problem(413, size_code, "Request body exceeds its byte limit")
            return message

        async def private_send(message):
            if message["type"] == "http.response.start":
                if parts[0] in {"v1", "health", "openapi.json"}:
                    MutableHeaders(scope=message)["Cache-Control"] = "no-store"
            await send(message)

        is_health = scope["method"] in {"GET", "HEAD"} and parts == ["health"]
        if (self.health_active >= HEALTH_ACTIVE_REQUESTS if is_health else self.active >= ACTIVE_REQUESTS):
            response = JSONResponse(status_code=503, content={"detail": {
                "code": "NOT_READY", "message": "Service is handling too many requests",
            }})
            await response(scope, receive, private_send)
            return

        if is_health:
            self.health_active += 1
        else:
            self.active += 1
        try:
            await self.app(scope, guarded_receive, private_send)
        finally:
            if is_health:
                self.health_active -= 1
            else:
                self.active -= 1
