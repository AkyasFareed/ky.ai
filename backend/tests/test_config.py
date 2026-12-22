"""Tests for Pydantic configuration validation and security invariants."""

import pytest
from pydantic import ValidationError

from app.core.config import SUPPORTED_MADHHABS, Settings


def test_default_settings_use_shafii_madhhab() -> None:
    settings = Settings(
        _env_file=None,
        DATABASE_URL="sqlite+pysqlite:///:memory:",
    )
    assert settings.APP_NAME == "Islamic AI"
    assert settings.DEFAULT_MADHHAB == "shafii"
    assert set(SUPPORTED_MADHHABS) == {"hanafi", "maliki", "shafii", "hanbali"}
    assert settings.cors_origins_list == ["http://localhost:3000"]


def test_invalid_madhhab_is_rejected() -> None:
    with pytest.raises(ValidationError):
        Settings(
            _env_file=None,
            DATABASE_URL="sqlite+pysqlite:///:memory:",
            DEFAULT_MADHHAB="unsupported_school",  # type: ignore[arg-type]
        )


def test_empty_or_invalid_database_url_is_rejected() -> None:
    with pytest.raises(ValidationError):
        Settings(_env_file=None, DATABASE_URL="   ")

    with pytest.raises(ValidationError):
        Settings(_env_file=None, DATABASE_URL="not-a-valid-url")


def test_wildcard_cors_with_credentials_is_rejected() -> None:
    with pytest.raises(ValidationError):
        Settings(
            _env_file=None,
            DATABASE_URL="sqlite+pysqlite:///:memory:",
            CORS_ORIGINS="*",
            CORS_ALLOW_CREDENTIALS=True,
        )


def test_production_debug_mode_is_rejected() -> None:
    with pytest.raises(ValidationError):
        Settings(
            _env_file=None,
            APP_ENV="production",
            DEBUG=True,
            DATABASE_URL="sqlite+pysqlite:///:memory:",
        )


def test_gemini_api_key_is_masked_as_secret() -> None:
    settings = Settings(
        _env_file=None,
        DATABASE_URL="sqlite+pysqlite:///:memory:",
        GEMINI_API_KEY="test-secret-key-do-not-leak",
    )
    assert settings.GEMINI_API_KEY is not None
    assert "test-secret-key-do-not-leak" not in repr(settings.GEMINI_API_KEY)
    assert settings.GEMINI_API_KEY.get_secret_value() == "test-secret-key-do-not-leak"
