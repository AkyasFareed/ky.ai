"""Shared pytest fixtures for backend unit and integration tests."""

import os
from collections.abc import Generator

# Ensure a safe default database URL is set before importing app modules.
os.environ.setdefault("DATABASE_URL", "sqlite+pysqlite:///:memory:")
os.environ.setdefault("APP_ENV", "test")
os.environ.setdefault("LOG_FORMAT", "text")
# Tests never call Shamela MCP or PISS-KTB over the network from the answer pipeline.
os.environ.setdefault("LLM_LIVE_LOOKUP_ENABLED", "false")

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine

from app.core.config import Settings, get_settings
from app.db.base import Base
from app.db.session import build_engine, dispose_engine
from app.main import create_app


@pytest.fixture()
def test_settings(tmp_path) -> Settings:
    """Create isolated test settings backed by a temporary SQLite database."""
    db_file = tmp_path / "test_islamic_ai.db"
    return Settings(
        APP_NAME="Islamic AI",
        APP_ENV="test",
        APP_VERSION="0.1.0",
        DEBUG=False,
        LOG_LEVEL="INFO",
        LOG_FORMAT="text",
        DEFAULT_MADHHAB="shafii",
        DATABASE_URL=f"sqlite+pysqlite:///{db_file}",
        CORS_ORIGINS=["http://localhost:3000"],
        ADMIN_API_KEY="test-admin-write-key",
        JWT_SECRET_KEY="synthetic-test-jwt-secret-key-32bytes-minimum!",
        JWT_ALGORITHMS="HS256",
    )


@pytest.fixture()
def admin_headers() -> dict[str, str]:
    """Headers granting admin/dev write access in isolated tests."""
    return {"X-Admin-API-Key": "test-admin-write-key"}


@pytest.fixture()
def test_engine(test_settings: Settings) -> Generator[Engine, None, None]:
    """Create a fresh SQLAlchemy engine with all tables initialized."""
    engine = build_engine(test_settings)
    Base.metadata.create_all(bind=engine)
    try:
        yield engine
    finally:
        Base.metadata.drop_all(bind=engine)
        engine.dispose()


@pytest.fixture()
def client(
    test_settings: Settings,
    test_engine: Engine,
    monkeypatch: pytest.MonkeyPatch,
) -> Generator[TestClient, None, None]:
    """Provide a FastAPI TestClient wired to isolated test settings and initialized schema."""
    _ = test_engine
    get_settings.cache_clear()
    dispose_engine()
    monkeypatch.setenv("DATABASE_URL", test_settings.DATABASE_URL)
    monkeypatch.setenv("APP_ENV", "test")

    app = create_app(settings_override=test_settings)
    with TestClient(app) as test_client:
        yield test_client

    dispose_engine()
    get_settings.cache_clear()


@pytest.fixture()
def make_reviewer(client: TestClient, admin_headers: dict[str, str]):
    """Register a reviewer account via the admin API and return its login headers."""

    def _make(role: str, email: str, name: str | None = None) -> dict[str, str]:
        password = "synthetic-password-123"
        created = client.post(
            "/api/v1/admin/reviewers",
            json={
                "email": email,
                "display_name": name or f"SYNTHETIC {role}",
                "role": role,
                "password": password,
            },
            headers=admin_headers,
        )
        assert created.status_code == 201, created.text
        login = client.post("/api/v1/auth/login", json={"email": email, "password": password})
        assert login.status_code == 200, login.text
        return {"Authorization": f"Bearer {login.json()['access_token']}"}

    return _make


@pytest.fixture()
def curator_headers(make_reviewer) -> dict[str, str]:
    return make_reviewer("curator", "kurator@example.test", "SYNTHETIC Kurator")


@pytest.fixture()
def scholar_headers(make_reviewer) -> dict[str, str]:
    return make_reviewer("scholar_reviewer", "kyai@example.test", "SYNTHETIC Kyai")
