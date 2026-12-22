"""Tests for application and database health endpoints."""

from fastapi.testclient import TestClient

from app.db.session import DatabaseHealthStatus


def test_health_endpoint_returns_ok(client: TestClient) -> None:
    response = client.get("/health")

    assert response.status_code == 200
    payload = response.json()
    assert payload["status"] == "ok"
    assert payload["service"] == "Islamic AI"
    assert payload["default_madhhab"] == "shafii"
    assert payload["supported_madhhabs"] == ["hanafi", "maliki", "shafii", "hanbali"]
    assert "timestamp" in payload


def test_v1_health_endpoint_returns_ok(client: TestClient) -> None:
    response = client.get("/api/v1/health")

    assert response.status_code == 200
    assert response.json()["status"] == "ok"


def test_db_health_endpoint_returns_connected(client: TestClient) -> None:
    response = client.get("/health/db")

    assert response.status_code == 200
    payload = response.json()
    assert payload["status"] == "ok"
    assert payload["database"] == "connected"
    assert payload["latency_ms"] >= 0


def test_db_health_endpoint_returns_503_when_unreachable(
    client: TestClient,
    monkeypatch,
) -> None:
    def _mock_unhealthy() -> DatabaseHealthStatus:
        return DatabaseHealthStatus(
            connected=False,
            dialect="postgresql",
            pgvector_enabled=None,
            latency_ms=12.5,
        )

    monkeypatch.setattr("app.api.v1.health.check_database_health", _mock_unhealthy)

    response = client.get("/api/v1/health/db")

    assert response.status_code == 503
    payload = response.json()
    assert payload["error"]["code"] == "database_unavailable"
    assert "password" not in payload["error"]["message"].lower()
