"""Tests for Phase 10: Observability & Operational Maturity."""

import pytest
from fastapi.testclient import TestClient
from unittest.mock import patch

from backend.main import app
from backend.middleware.metrics import reset_metrics, get_metrics_summary, _request_counts
from backend.logging_config import get_logger, setup_logging


@pytest.fixture(autouse=True)
def clean_metrics():
    """Reset metrics before each test."""
    reset_metrics()
    yield
    reset_metrics()


client = TestClient(app, raise_server_exceptions=False)


def test_health_live_returns_200():
    """GET /health/live returns 200 with status ok."""
    response = client.get("/health/live")
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "ok"


def test_health_ready_returns_status():
    """GET /health/ready returns healthy status when DB is reachable."""
    response = client.get("/health/ready")
    # Should return 200 with status ready (SQLite always available in tests)
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "ready"
    assert data["database"] == "connected"


def test_health_ready_does_not_expose_database_exception():
    """Readiness failures should not expose raw exception details."""
    class FailingEngine:
        def connect(self):
            raise RuntimeError("sensitive database path")

    with patch("backend.database.db.get_async_engine", return_value=FailingEngine()):
        response = client.get("/health/ready")

    assert response.status_code == 503
    data = response.json()
    assert data["status"] == "not_ready"
    assert data["database"] == "unavailable"
    assert "sensitive database path" not in response.text


def test_metrics_endpoint_requires_admin():
    """GET /metrics is not public: it lists every endpoint the server has seen."""
    client.get("/health/live")
    assert client.get("/metrics").status_code == 401


def test_metrics_endpoint_returns_data_for_admin():
    from types import SimpleNamespace

    from backend.routers.auth import get_current_user

    app.dependency_overrides[get_current_user] = lambda: SimpleNamespace(id=1, role="admin")
    try:
        client.get("/health/live")
        response = client.get("/metrics")
        assert response.status_code == 200
        data = response.json()
        assert data["success"] is True
        assert "GET /health/live" in data["data"]
        app.dependency_overrides[get_current_user] = lambda: SimpleNamespace(id=2, role="analyst")
        assert client.get("/metrics").status_code == 403
    finally:
        app.dependency_overrides.pop(get_current_user, None)


def test_metrics_keys_use_route_templates_and_are_bounded():
    """Random or ID-bearing URLs must not create new keys without limit."""
    from backend.middleware.metrics import MAX_METRIC_KEYS

    for i in range(MAX_METRIC_KEYS + 50):
        client.get(f"/no-such-path-{i}")
    summary = get_metrics_summary()
    assert len(summary) <= MAX_METRIC_KEYS + 1
    assert not any("no-such-path" in key for key in summary)
    assert "GET unmatched" in summary
    client.get("/api/v1/cases/987654")
    assert not any("987654" in key for key in get_metrics_summary())


def test_metrics_middleware_tracks_requests():
    """Metrics middleware tracks request counts correctly."""
    reset_metrics()
    # Make several requests
    client.get("/health/live")
    client.get("/health/live")
    client.get("/health/live")

    summary = get_metrics_summary()
    # The /health/live endpoint should have been counted
    assert "GET /health/live" in summary
    assert summary["GET /health/live"]["count"] >= 3


def test_structured_logger_instantiation():
    """Structured logger can be instantiated without error."""
    log = get_logger("test_module")
    assert log is not None
    # Verify it has standard logging methods
    assert callable(getattr(log, "info", None))
    assert callable(getattr(log, "error", None))
    assert callable(getattr(log, "warning", None))
