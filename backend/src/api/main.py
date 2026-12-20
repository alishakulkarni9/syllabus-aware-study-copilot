"""Builds the FastAPI app.

Run locally (from the repo root):
    uv run uvicorn api.main:create_app --factory --reload

WHY an app factory (create_app) instead of a global `app = FastAPI()`:
tests can build a fresh app with their own settings, and importing this module
doesn't do any work (no logging setup or connections just because of an import).
"""

import logging

from fastapi import FastAPI

from api.health import router as health_router
from api.middleware import RequestIdMiddleware
from shared.config import Settings, get_settings
from shared.logs import configure_logging

logger = logging.getLogger(__name__)


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or get_settings()
    configure_logging(settings.log_level)

    # The interactive API docs (/docs) are handy locally but reveal every endpoint,
    # so they're switched off in production.
    is_production = settings.app_env == "production"
    app = FastAPI(
        title="Study Copilot API",
        version="0.1.0",
        openapi_url=None if is_production else "/openapi.json",
    )

    app.add_middleware(RequestIdMiddleware)
    app.include_router(health_router)

    logger.info("app_created", extra={"env": settings.app_env})
    return app
