"""API test fixtures. `require_services` comes from the repo-root conftest.py."""

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from api.main import create_app
from shared.config import Settings


@pytest.fixture
def live_app(require_services: None) -> FastAPI:
    # Real DATABASE_URL / REDIS_URL from .env. Tests all act as the same dev user,
    # so the daily ask limit is raised: many test runs in a day mustn't hit it.
    return create_app(Settings(app_env="ci", ask_daily_limit=1_000_000, qa_daily_limit=1_000_000))


@pytest.fixture
def live_client(live_app: FastAPI) -> TestClient:
    return TestClient(live_app)
