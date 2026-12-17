"""The login screen must know which sign-in methods this deployment can actually offer."""
from types import SimpleNamespace

from fastapi.testclient import TestClient

from backend.main import app
from backend.routers import auth as auth_router

client = TestClient(app, raise_server_exceptions=False)


def test_providers_reports_github_only_when_configured(monkeypatch):
    monkeypatch.setattr(auth_router, "github_auth_service", SimpleNamespace(is_configured=True))
    assert client.get("/api/v1/auth/providers").json() == {"github": True}

    monkeypatch.setattr(auth_router, "github_auth_service", SimpleNamespace(is_configured=False))
    assert client.get("/api/v1/auth/providers").json() == {"github": False}


def test_github_login_is_unavailable_not_a_server_error_when_unconfigured(monkeypatch):
    class Unconfigured:
        is_configured = False

        def get_authorization_url(self, state):
            raise ValueError("GitHub client ID not configured")

    monkeypatch.setattr(auth_router, "github_auth_service", Unconfigured())

    response = client.get("/api/v1/auth/github/login")

    assert response.status_code == 503
    assert "not available" in response.json()["error"]["message"]
