"""Liveness and readiness endpoints.

/health (liveness): "is the process alive?" It checks NOTHING external. If it
checked the database, a DB outage would make the platform restart a perfectly
healthy app over and over, which only makes things worse.

/ready (readiness): "can I serve traffic right now?" It will check Postgres and
Redis once they exist. For now there's nothing to check, and it says so honestly.
"""

from fastapi import APIRouter

router = APIRouter(tags=["health"])


@router.get("/health")
async def health() -> dict[str, str]:
    return {"status": "ok"}


@router.get("/ready")
async def ready() -> dict[str, object]:
    return {"status": "ready", "checks": {}}
