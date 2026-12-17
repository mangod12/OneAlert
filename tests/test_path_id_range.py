"""A path identifier too large for the database is a validation error, not a 500."""
from fastapi.testclient import TestClient

from backend.main import app
from backend.middleware.path_id_range import MAX_DATABASE_ID

client = TestClient(app, raise_server_exceptions=False)

TOO_LARGE = str(MAX_DATABASE_ID + 1)


def test_oversized_identifier_is_rejected_before_the_query_layer():
    for path in (
        f"/api/v1/alerts/{TOO_LARGE}",
        f"/api/v1/alerts/{TOO_LARGE}/remediations",
        f"/api/v1/cases/{TOO_LARGE}/export",
        f"/api/v1/sbom/{TOO_LARGE}/components",
        "/api/v1/cases/" + "9" * 40,
    ):
        response = client.get(path)
        assert response.status_code == 422, path
        assert response.json()["error"] == {
            "code": "HTTP_422", "message": "Path identifier is out of range",
        }


def test_the_largest_identifier_the_database_can_hold_is_still_routed():
    response = client.get(f"/api/v1/alerts/{MAX_DATABASE_ID}")
    assert response.status_code == 401  # routed to the endpoint, which needs a session


def test_ordinary_paths_are_untouched():
    assert client.get("/health/live").status_code == 200
    assert client.get("/api/v1/alerts/1").status_code == 401
    assert client.get("/api/v1/auth/providers").status_code == 200
