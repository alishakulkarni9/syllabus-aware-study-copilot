import socket

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from api.main import create_app
from shared.config import Settings

# Port 1 on localhost: nothing listens there, so connections are refused instantly.
# Lets us test "dependency down" without stopping anything.
UNREACHABLE = {
    "database_url": "postgresql://user:pass@127.0.0.1:1/db",
    "redis_url": "redis://127.0.0.1:1/0",
}


def make_settings(**overrides) -> Settings:
    return Settings(**{"app_env": "ci", **UNREACHABLE, **overrides})


@pytest.fixture
def client() -> TestClient:
    return TestClient(create_app(make_settings()))


def test_health_is_ok(client: TestClient):
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_ready_is_503_when_dependencies_are_down(client: TestClient):
    response = client.get("/ready")
    assert response.status_code == 503
    assert response.json() == {
        "status": "not_ready",
        "checks": {"postgres": "error", "redis": "error"},
    }


def _port_open(port: int) -> bool:
    with socket.socket() as sock:
        sock.settimeout(0.5)
        return sock.connect_ex(("127.0.0.1", port)) == 0


@pytest.mark.skipif(
    not (_port_open(5432) and _port_open(6379)),
    reason="needs local Postgres and Redis (docker compose -f infra/compose.yaml up -d)",
)
def test_ready_is_ok_with_local_services():
    # Uses the real DATABASE_URL / REDIS_URL from .env.
    client = TestClient(create_app(Settings(app_env="ci")))
    response = client.get("/ready")
    assert response.status_code == 200
    assert response.json()["checks"] == {"postgres": "ok", "redis": "ok"}


def test_request_id_is_generated_when_missing(client: TestClient):
    response = client.get("/health")
    assert len(response.headers["x-request-id"]) == 32  # uuid4 hex


def test_valid_incoming_request_id_is_reused(client: TestClient):
    response = client.get("/health", headers={"X-Request-ID": "abc-123"})
    assert response.headers["x-request-id"] == "abc-123"


@pytest.mark.parametrize("bad_id", ["a" * 65, "has space", "<script>", "a;b"])
def test_unsafe_incoming_request_id_is_replaced(client: TestClient, bad_id: str):
    response = client.get("/health", headers={"X-Request-ID": bad_id})
    assert response.headers["x-request-id"] != bad_id


def test_unhandled_error_returns_json_500_without_details():
    app = create_app(make_settings())

    @app.get("/boom")
    async def boom():
        raise RuntimeError("secret internal detail")

    response = TestClient(app, raise_server_exceptions=False).get("/boom")

    assert response.status_code == 500
    assert response.json() == {
        "error": "internal_error",
        "request_id": response.headers["x-request-id"],
    }
    assert "secret internal detail" not in response.text


def test_docs_are_disabled_in_production():
    client = TestClient(create_app(make_settings(app_env="production")))
    assert client.get("/docs").status_code == 404


def test_invalid_setting_fails_fast():
    with pytest.raises(ValidationError):
        make_settings(app_env="staging")
