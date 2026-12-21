"""Liveness and readiness endpoints.

/health (liveness): "is the process alive?" It checks NOTHING external. If it
checked the database, a DB outage would make the platform restart a perfectly
healthy app over and over, which only makes things worse.

/ready (readiness): "can I serve traffic right now?" It checks Postgres and Redis,
and returns 503 if either is unreachable, so a load balancer stops sending traffic.
"""

import logging

import redis
from fastapi import APIRouter, Request, Response
from sqlalchemy import Engine, text

logger = logging.getLogger(__name__)

router = APIRouter(tags=["health"])


@router.get("/health")
async def health() -> dict[str, str]:
    return {"status": "ok"}


# A plain `def` (not async): the checks below block on network I/O, and FastAPI
# runs `def` routes in a thread pool so they don't block other requests.
@router.get("/ready")
def ready(request: Request, response: Response) -> dict[str, object]:
    checks = {
        "postgres": _check_postgres(request.app.state.db_engine),
        "redis": _check_redis(request.app.state.redis),
    }
    is_ready = all(result == "ok" for result in checks.values())
    if not is_ready:
        response.status_code = 503
    return {"status": "ready" if is_ready else "not_ready", "checks": checks}


def _check_postgres(engine: Engine) -> str:
    try:
        with engine.connect() as connection:
            connection.execute(text("SELECT 1"))
        return "ok"
    except Exception:
        # Details go to our logs only; the response just says "error"
        # (error messages can reveal hostnames or usernames).
        logger.warning("readiness_check_failed", extra={"dependency": "postgres"}, exc_info=True)
        return "error"


def _check_redis(client: redis.Redis) -> str:
    try:
        client.ping()
        return "ok"
    except Exception:
        logger.warning("readiness_check_failed", extra={"dependency": "redis"}, exc_info=True)
        return "error"
