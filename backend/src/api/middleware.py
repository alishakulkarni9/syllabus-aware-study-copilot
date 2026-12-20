"""Request ID + access log + last-resort error handler, as one ASGI middleware.

For every HTTP request it:
1. takes the caller's X-Request-ID if it's safe, otherwise generates one;
2. stores it in a ContextVar, so every log line during the request includes it;
3. adds it to the response headers, so a user can report it and you can find the logs;
4. turns any unhandled exception into a JSON 500 (no stack trace) that includes the ID;
5. writes one access log line: method, path, status, duration.

WHY pure ASGI instead of FastAPI's simpler BaseHTTPMiddleware: BaseHTTPMiddleware
has known problems with streaming responses and ContextVars, and we'll stream
chat answers later.

WHY errors are handled here and not in an `@app.exception_handler(Exception)`:
Starlette runs that handler in its outermost layer, OUTSIDE this middleware,
where the request ID has already been cleared. So the error response would
have no request ID to show.
"""

import json
import logging
import re
import time
import uuid

from starlette.types import ASGIApp, Message, Receive, Scope, Send

from shared.logs import request_id_var

logger = logging.getLogger("api.access")

REQUEST_ID_HEADER = b"x-request-id"
# The incoming ID ends up in our logs, so only accept short, plain values
# (prevents log injection and oversized headers).
_SAFE_REQUEST_ID = re.compile(r"[A-Za-z0-9._-]{1,64}")


def _incoming_request_id(scope: Scope) -> str | None:
    for name, value in scope["headers"]:  # ASGI gives header names in lowercase bytes
        if name == REQUEST_ID_HEADER:
            candidate = value.decode("latin-1")
            return candidate if _SAFE_REQUEST_ID.fullmatch(candidate) else None
    return None


class RequestIdMiddleware:
    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":  # e.g. lifespan events: nothing to do
            await self.app(scope, receive, send)
            return

        request_id = _incoming_request_id(scope) or uuid.uuid4().hex
        token = request_id_var.set(request_id)
        start = time.perf_counter()
        status_code = 500
        response_started = False

        async def send_with_request_id(message: Message) -> None:
            nonlocal status_code, response_started
            if message["type"] == "http.response.start":
                response_started = True
                status_code = message["status"]
                headers = [*message.get("headers", []), (REQUEST_ID_HEADER, request_id.encode())]
                message = {**message, "headers": headers}
            await send(message)

        try:
            await self.app(scope, receive, send_with_request_id)
        except Exception:
            logger.exception("unhandled_error")  # full traceback goes to OUR logs only
            if response_started:
                # Headers were already sent (e.g. mid-stream), so we can't replace
                # the response. Let the server close the connection.
                raise
            status_code = 500
            await _send_internal_error(send_with_request_id, request_id)
        finally:
            logger.info(
                "request",
                extra={
                    "method": scope["method"],
                    "path": scope["path"],  # path only: query strings can contain personal data
                    "status": status_code,
                    "duration_ms": round((time.perf_counter() - start) * 1000, 2),
                },
            )
            request_id_var.reset(token)


async def _send_internal_error(send: Send, request_id: str) -> None:
    body = json.dumps({"error": "internal_error", "request_id": request_id}).encode()
    await send(
        {
            "type": "http.response.start",
            "status": 500,
            "headers": [
                (b"content-type", b"application/json"),
                (b"content-length", str(len(body)).encode()),
            ],
        }
    )
    await send({"type": "http.response.body", "body": body})
