import secrets

import pytest
from fastapi.testclient import TestClient

from app.config import get_settings
from app.main import create_app

FRONTEND = "http://localhost:3000"


@pytest.fixture
def settings(monkeypatch):
    def set_secret(value):
        monkeypatch.setenv("JWT_SECRET", value)
        get_settings.cache_clear()

    yield set_secret
    get_settings.cache_clear()


@pytest.mark.parametrize("weak", ["", "change-me", "x" * 31])
def test_the_api_does_not_start_with_a_weak_secret(settings, weak):
    settings(weak)

    with pytest.raises(RuntimeError, match="at least 32 characters"):
        with TestClient(create_app()):
            pass


def test_the_api_starts_with_a_long_secret(settings):
    settings(secrets.token_hex(32))

    with TestClient(create_app()) as client:
        assert client.get("/openapi.json").status_code == 200


def preflight(client, origin):
    headers = {
        "Origin": origin,
        "Access-Control-Request-Method": "POST",
        "Access-Control-Request-Headers": "authorization,content-type",
    }
    return client.options("/auth/login", headers=headers)


def test_the_web_frontend_may_call_the_api_and_read_the_session_token(settings):
    settings(secrets.token_hex(32))
    client = TestClient(create_app())

    allowed = preflight(client, FRONTEND)
    actual = client.get("/openapi.json", headers={"Origin": FRONTEND})

    assert allowed.status_code == 200
    assert allowed.headers["access-control-allow-origin"] == FRONTEND
    assert "X-Session-Token" in actual.headers["access-control-expose-headers"]
    assert "access-control-allow-credentials" not in allowed.headers


def test_another_origin_is_not_allowed(settings):
    settings(secrets.token_hex(32))
    client = TestClient(create_app())

    refused = preflight(client, "https://example.org")

    assert "access-control-allow-origin" not in refused.headers
