"""Per-user rate limits, counted in Redis.

Algorithm: FIXED WINDOW. One counter per user per day; each request adds 1; the
counter deletes itself when the window ends. Simple and cheap (2 Redis commands).
Its known weakness: a burst at 23:59 + another at 00:00 can pass 2x the limit. A
sliding window (or token bucket) fixes that, at more Redis work. For a daily quota
on a free tier, fixed window is the right-sized choice.
"""

import logging
from datetime import UTC, datetime

import redis
from fastapi import HTTPException, Request

from shared.models import User

logger = logging.getLogger(__name__)

DAY_SECONDS = 24 * 60 * 60


def hit(client: redis.Redis, key: str, limit: int, window_seconds: int) -> bool:
    """Count one request under `key`. True = allowed, False = over the limit."""
    # MULTI/EXEC: both commands run together, so a counter can never be left
    # without an expiry (which would block the user forever).
    # EXPIRE ... NX sets the expiry only on the FIRST request of the window.
    pipe = client.pipeline(transaction=True)
    pipe.incr(key)
    pipe.expire(key, window_seconds, nx=True)
    count, _ = pipe.execute()
    return count <= limit


def enforce_daily_ask_limit(request: Request, user: User) -> None:
    limit = request.app.state.settings.ask_daily_limit
    enforce_daily_limit(
        request, user, "ask", limit, f"You've asked {limit} questions today, which is the"
    )


def enforce_daily_qa_limit(request: Request, user: User) -> None:
    limit = request.app.state.settings.qa_daily_limit
    enforce_daily_limit(
        request, user, "qa", limit, f"You've started {limit} Q&A sets today, which is the"
    )


def enforce_daily_limit(
    request: Request, user: User, name: str, limit: int, message_start: str
) -> None:
    settings = request.app.state.settings
    today = datetime.now(UTC).strftime("%Y-%m-%d")
    # The env is part of the key so test runs never use up your local quota.
    key = f"ratelimit:{settings.app_env}:{name}:{user.id}:{today}"
    try:
        allowed = hit(request.app.state.redis, key, limit, DAY_SECONDS)
    except redis.RedisError:
        # FAIL OPEN: if Redis is down, let the request through rather than break
        # asking for everyone. The cost is a few unmetered calls; the provider's own
        # 429s still protect us. (A bank would fail CLOSED here.)
        logger.warning("rate_limit_unavailable", exc_info=True)
        return
    if not allowed:
        logger.info("rate_limited", extra={"limit_name": name, "limit": limit})
        raise HTTPException(
            status_code=429,
            detail=f"{message_start} daily limit. It resets at midnight UTC (5:30 AM IST).",
        )
