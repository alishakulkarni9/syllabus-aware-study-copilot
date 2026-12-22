"""Builds the FastAPI app.

Run locally (from the repo root):
    uv run uvicorn api.main:create_app --factory --reload

WHY an app factory (create_app) instead of a global `app = FastAPI()`:
tests can build a fresh app with their own settings, and importing this module
doesn't do any work (no logging setup or connections just because of an import).
"""

import logging
import threading
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

import redis
from fastapi import FastAPI

from api.ask import router as ask_router
from api.courses import router as courses_router
from api.health import router as health_router
from api.middleware import RequestIdMiddleware
from api.syllabus import router as syllabus_router
from shared.config import Settings, get_settings
from shared.db import make_engine, make_session_factory
from shared.llm import build_router
from shared.logs import configure_logging

logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    yield
    # Shutdown: close pooled connections cleanly instead of letting them be cut off.
    app.state.db_engine.dispose()
    app.state.redis.close()


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or get_settings()
    configure_logging(settings.log_level)

    # The interactive API docs (/docs) are handy locally but reveal every endpoint,
    # so they're switched off in production.
    is_production = settings.app_env == "production"
    app = FastAPI(
        title="Study Copilot",
        version="0.1.0",
        openapi_url=None if is_production else "/openapi.json",
        lifespan=lifespan,
    )

    app.state.settings = settings

    # Created once per app and shared by all requests. Neither connects yet:
    # connections are opened on first use, so the app starts even if a dependency
    # is down (and /ready reports it).
    app.state.db_engine = make_engine(settings.database_url)
    app.state.session_factory = make_session_factory(app.state.db_engine)
    app.state.redis = redis.Redis.from_url(
        settings.redis_url, socket_connect_timeout=2, socket_timeout=2
    )

    # The embedding model is loaded on first use (see api.deps.get_embedder).
    app.state.embedder = None
    app.state.embedder_lock = threading.Lock()
    app.state.llm_router = build_router(settings)

    app.add_middleware(RequestIdMiddleware)
    app.include_router(health_router)
    app.include_router(courses_router)
    app.include_router(ask_router)
    app.include_router(syllabus_router)

    logger.info("app_created", extra={"env": settings.app_env})
    return app
