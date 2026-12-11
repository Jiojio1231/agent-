"""Pure ASGI middleware: request id, timing and access logs.

A pure ASGI middleware is used instead of BaseHTTPMiddleware so that SSE
streams are never buffered by the middleware layer.
"""

from __future__ import annotations

import logging
import time
import uuid

from starlette.datastructures import MutableHeaders

from enterprise_agent.core.config import Settings
from enterprise_agent.core.logging import log_event, request_id_var

logger = logging.getLogger("enterprise_agent.access")


class RequestContextMiddleware:
    def __init__(self, app, settings: Settings) -> None:
        self.app = app
        self.settings = settings

    async def __call__(self, scope, receive, send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        headers = dict(scope.get("headers") or [])
        incoming = headers.get(b"x-request-id", b"").decode("utf-8", "ignore").strip()
        request_id = incoming[:64] or uuid.uuid4().hex
        scope.setdefault("state", {})["request_id"] = request_id

        token = request_id_var.set(request_id)
        started = time.perf_counter()
        status_code = 500

        async def send_wrapper(message):
            nonlocal status_code
            if message["type"] == "http.response.start":
                status_code = message["status"]
                MutableHeaders(scope=message)["x-request-id"] = request_id
            await send(message)

        try:
            await self.app(scope, receive, send_wrapper)
        finally:
            state = scope.get("state") or {}
            principal = state.get("principal")
            log_event(
                logger,
                logging.INFO,
                "http_request",
                method=scope.get("method"),
                path=scope.get("path"),
                status=status_code,
                duration_ms=round((time.perf_counter() - started) * 1000, 2),
                tenant_id=getattr(principal, "tenant_id", None),
                user_id=getattr(principal, "user_id", None),
            )
            request_id_var.reset(token)