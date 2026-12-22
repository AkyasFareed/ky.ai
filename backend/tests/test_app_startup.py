"""Tests for FastAPI application startup, lifecycle, and middleware."""

from fastapi.testclient import TestClient

from app.core.config import Settings
from app.main import create_app


def test_app_startup_and_routes(test_settings: Settings) -> None:
    app = create_app(settings_override=test_settings)
    openapi_paths = set(app.openapi()["paths"].keys())

    assert app.title == "Islamic AI"
    assert "/health" in openapi_paths
    assert "/health/db" in openapi_paths
    assert "/api/v1/health" in openapi_paths
    assert "/api/v1/health/db" in openapi_paths

    with TestClient(app) as test_client:
        response = test_client.get("/health")
        assert response.status_code == 200
        assert "X-Request-ID" in response.headers


def test_production_disables_interactive_docs(tmp_path) -> None:
    prod_settings = Settings(
        APP_ENV="production",
        DEBUG=False,
        ALLOW_STATIC_ADMIN_KEY=False,
        DATABASE_URL=f"sqlite+pysqlite:///{tmp_path / 'prod.db'}",
        CORS_ORIGINS=["https://example.org"],
    )
    app = create_app(settings_override=prod_settings)

    assert app.docs_url is None
    assert app.redoc_url is None


def test_structured_404_error_response(client: TestClient) -> None:
    response = client.get("/api/v1/nonexistent-route", headers={"X-Request-ID": "req-test-404"})

    assert response.status_code == 404
    body = response.json()
    assert body["error"]["code"] == "http_404"
    assert body["error"]["request_id"] == "req-test-404"
    assert response.headers["X-Request-ID"] == "req-test-404"
