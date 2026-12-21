"""Shared test fixtures. pytest loads this file automatically.

Tests that need real Postgres and Redis use `live_app` / `live_client`. They're
SKIPPED (not failed) when Docker isn't running, so the fast unit tests still run anywhere.
Run migrations first: `uv run alembic upgrade head`.
"""

import socket

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from api.main import create_app
from shared.config import Settings


def _port_open(port: int) -> bool:
    with socket.socket() as sock:
        sock.settimeout(0.5)
        return sock.connect_ex(("127.0.0.1", port)) == 0


@pytest.fixture
def live_app() -> FastAPI:
    if not (_port_open(5432) and _port_open(6379)):
        pytest.skip("needs local Postgres and Redis (docker compose -f infra/compose.yaml up -d)")
    # Real DATABASE_URL / REDIS_URL from .env.
    return create_app(Settings(app_env="ci"))


@pytest.fixture
def live_client(live_app: FastAPI) -> TestClient:
    return TestClient(live_app)
