"""Test fixtures shared by every package's tests. pytest loads this file automatically.

Tests that need real Postgres and Redis request `require_services` (directly or via
another fixture). They're SKIPPED, not failed, when Docker isn't running, so the
fast unit tests still run anywhere. Run `uv run alembic upgrade head` first.
"""

import socket
from collections.abc import Iterator

import pytest
from sqlalchemy import text
from sqlalchemy.orm import Session, sessionmaker

from shared.config import Settings
from shared.db import make_engine, make_session_factory


def _port_open(port: int) -> bool:
    with socket.socket() as sock:
        sock.settimeout(0.5)
        return sock.connect_ex(("127.0.0.1", port)) == 0


@pytest.fixture
def require_services() -> Iterator[None]:
    if not (_port_open(5432) and _port_open(6379)):
        pytest.skip("needs local Postgres and Redis (docker compose -f infra/compose.yaml up -d)")
    # Tests share the dev database (until BACKLOG "Separate test database"). Jobs a test
    # leaves QUEUED would later be run by your real worker, e.g. a real Gemini call for a
    # test syllabus, using up free quota. So delete whatever jobs this test queued.
    engine = make_engine(Settings(app_env="ci").database_url)
    with engine.connect() as connection:
        before = connection.execute(text("SELECT coalesce(max(id), 0) FROM jobs")).scalar_one()
    yield
    with engine.begin() as connection:
        connection.execute(
            text("DELETE FROM jobs WHERE id > :before AND status = 'queued'"), {"before": before}
        )
    engine.dispose()


@pytest.fixture
def session_factory(require_services: None) -> Iterator[sessionmaker[Session]]:
    engine = make_engine(Settings(app_env="ci").database_url)  # real URL from .env
    yield make_session_factory(engine)
    engine.dispose()
