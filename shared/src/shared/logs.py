"""Structured JSON logging with a request ID on every line.

WHY JSON: each log line is one object, so you can filter by field
(e.g. all lines with request_id=X, or every status=500) instead of searching free text.

WHY a ContextVar for the request ID: in async code many requests share one thread,
so a thread-local would mix them up. A ContextVar is copied into each asyncio task,
so every line logged while handling a request carries that request's ID
automatically, without passing it through every function. Later the worker
sets it per job, so one ID follows an action from the API into the job.
"""

import json
import logging
import sys
from contextvars import ContextVar
from datetime import UTC, datetime

request_id_var: ContextVar[str | None] = ContextVar("request_id", default=None)

# Attributes that every LogRecord already has. Anything else on a record was
# passed by us through `extra={...}`, and gets copied into the JSON output.
_BUILTIN_ATTRS = set(vars(logging.LogRecord("", 0, "", 0, "", None, None))) | {
    "message",
    "asctime",
}


class JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        entry: dict[str, object] = {
            "ts": datetime.fromtimestamp(record.created, UTC).isoformat(timespec="milliseconds"),
            "level": record.levelname,
            "logger": record.name,
            "msg": record.getMessage(),
        }
        request_id = request_id_var.get()
        if request_id:
            entry["request_id"] = request_id
        for key, value in vars(record).items():
            if key not in _BUILTIN_ATTRS and not key.startswith("_"):
                entry[key] = value
        if record.exc_info:
            entry["exc"] = self.formatException(record.exc_info)
        # default=str: never crash while logging just because a value isn't JSON-serialisable.
        return json.dumps(entry, default=str)


def configure_logging(level: str = "INFO") -> None:
    """Send all logs to stdout as JSON. Hosting platforms (Render, Docker) collect stdout."""
    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(JsonFormatter())

    root = logging.getLogger()
    root.handlers = [handler]
    root.setLevel(level)

    # Make uvicorn's own logs use our JSON format too.
    for name in ("uvicorn", "uvicorn.error"):
        uvicorn_logger = logging.getLogger(name)
        uvicorn_logger.handlers = []
        uvicorn_logger.propagate = True
    # Our middleware writes the access log. Uvicorn's would duplicate it, and it
    # includes query strings, which can contain personal data.
    logging.getLogger("uvicorn.access").disabled = True
