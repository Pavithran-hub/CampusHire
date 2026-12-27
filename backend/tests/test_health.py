"""Phase 2 smoke tests for FastAPI skeleton and error envelope."""

from fastapi.testclient import TestClient


def test_health_endpoint_returns_expected_shape(client: TestClient) -> None:
    response = client.get("/api/v1/health")
    assert response.status_code == 200
    body = response.json()
    assert body["service"] == "CampusHire"
    assert body["status"] in {"ok", "degraded"}
    assert "checks" in body
    assert body["checks"]["api"] == "ok"
    assert body["checks"]["database"] in {"ok", "unavailable"}
    assert body["checks"]["redis"] in {"ok", "unavailable"}


def test_unknown_route_returns_standard_error_envelope(client: TestClient) -> None:
    response = client.get("/api/v1/does-not-exist")
    assert response.status_code == 404
    body = response.json()
    assert "error" in body
    assert body["error"]["code"] == "NOT_FOUND"
    assert "message" in body["error"]
    assert "details" in body["error"]
