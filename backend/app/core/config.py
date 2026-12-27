"""Application configuration management using Pydantic Settings."""

from functools import lru_cache
from typing import Literal

from pydantic import Field, SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

SUPPORTED_MADHHABS: tuple[str, ...] = ("hanafi", "maliki", "shafii", "hanbali")
MadhhabType = Literal["hanafi", "maliki", "shafii", "hanbali"]
EnvironmentType = Literal["development", "staging", "production", "test"]
LogFormatType = Literal["json", "text"]


class Settings(BaseSettings):
    """Validated runtime settings loaded from environment variables."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=True,
        extra="ignore",
    )

    # Application
    APP_NAME: str = "Islamic AI"
    APP_ENV: EnvironmentType = "development"
    APP_VERSION: str = "0.1.0"
    DEBUG: bool = False
    LOG_LEVEL: str = "INFO"
    LOG_FORMAT: LogFormatType = "json"
    API_V1_PREFIX: str = "/api/v1"

    # Domain defaults
    DEFAULT_MADHHAB: MadhhabType = "shafii"

    # Database (must be provided via environment; never hardcode credentials)
    DATABASE_URL: str = Field(..., min_length=1)
    DB_POOL_SIZE: int = Field(default=5, ge=1, le=50)
    DB_MAX_OVERFLOW: int = Field(default=10, ge=0, le=100)
    DB_POOL_TIMEOUT: int = Field(default=30, ge=1, le=120)
    DB_POOL_RECYCLE: int = Field(default=1800, ge=60, le=86400)
    DB_SSL_MODE: str | None = None

    # Security / CORS / Auth & RBAC
    CORS_ORIGINS: str | list[str] = "http://localhost:3000"
    CORS_ALLOW_CREDENTIALS: bool = True
    # Explicit dev fallback write key (disabled in production via ALLOW_STATIC_ADMIN_KEY=False)
    ADMIN_API_KEY: SecretStr | None = None
    ALLOW_STATIC_ADMIN_KEY: bool = True
    # OIDC / JWT Bearer verification (HS256 via JWT_SECRET_KEY or RS256 via JWT_JWKS_URL)
    JWT_SECRET_KEY: SecretStr | None = None
    JWT_JWKS_URL: str | None = None
    JWT_ISSUER: str | None = None
    JWT_AUDIENCE: str | None = None
    JWT_ALGORITHMS: str = "HS256,RS256"
    # Reviewer email+password login issues short-lived HS256 session tokens signed
    # with JWT_SECRET_KEY (no token copy-pasting for non-technical reviewers).
    REVIEWER_SESSION_HOURS: int = Field(default=8, ge=1, le=72)

    # Rate Limiting & Request Timeout
    RATE_LIMIT_ENABLED: bool | None = None
    RATE_LIMIT_REQUESTS_PER_MINUTE: int = Field(default=120, ge=1, le=10000)
    RATE_LIMIT_WRITE_PER_MINUTE: int = Field(default=30, ge=1, le=5000)
    REQUEST_TIMEOUT_SECONDS: float = Field(default=60.0, gt=0.0, le=300.0)

    # Page Asset Storage & Signed URL Delivery (backend-only; never expose secrets)
    STORAGE_PROVIDER: Literal["hmac_cdn", "r2"] = "hmac_cdn"
    ASSET_CDN_BASE_URL: str | None = None
    ASSET_SIGNING_SECRET: SecretStr | None = None
    ASSET_URL_TTL_SECONDS: int = Field(default=300, ge=30, le=3600)
    R2_ACCOUNT_ID: str | None = None
    R2_BUCKET_NAME: str | None = None
    R2_ACCESS_KEY_ID: str | None = None
    R2_SECRET_ACCESS_KEY: SecretStr | None = None
    R2_ENDPOINT_URL: str | None = None

    # LLM & Embedding Provider (Gemini embeddings in Sprint 5+, grounded answers in Sprint 7+)
    GEMINI_API_KEY: SecretStr | None = None
    GEMINI_ANSWER_MODEL: str = "gemini-3.5-flash"
    GEMINI_ANSWER_TIMEOUT_SEC: float = Field(default=45.0, gt=0.0, le=120.0)
    GEMINI_ANSWER_MAX_RETRIES: int = Field(default=2, ge=0, le=5)
    EMBEDDING_MODEL_NAME: str = "models/gemini-embedding-2"
    EMBEDDING_MODEL_VERSION: str = "2026-12"
    EMBEDDING_DIMENSIONS: int = Field(default=1536, ge=64, le=2000)
    EMBEDDING_TIMEOUT_SEC: float = Field(default=20.0, gt=0.0, le=120.0)
    EMBEDDING_MAX_RETRIES: int = Field(default=2, ge=0, le=5)

    # Shamela MCP Connector (backend-only; never expose to frontend)
    SHAMELA_MCP_URL: str = "https://mcp.shamela.ws"
    SHAMELA_MCP_ENABLED: bool = True
    SHAMELA_MCP_CONNECT_TIMEOUT: float = Field(default=10.0, gt=0.0, le=60.0)
    SHAMELA_MCP_REQUEST_TIMEOUT: float = Field(default=30.0, gt=0.0, le=120.0)
    SHAMELA_MCP_MAX_RETRIES: int = Field(default=2, ge=0, le=5)
    SHAMELA_MCP_RETRY_BACKOFF: float = Field(default=0.5, ge=0.0, le=10.0)

    # Optional, non-authoritative Telegram reviewer notifications (disabled unless both set)
    TELEGRAM_BOT_TOKEN: SecretStr | None = None
    TELEGRAM_CHAT_ID: str | None = None
    TELEGRAM_TIMEOUT_SEC: float = Field(default=5.0, gt=0.0, le=30.0)

    @field_validator("DATABASE_URL")
    @classmethod
    def validate_database_url(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("DATABASE_URL must not be empty.")
        if "://" not in cleaned:
            raise ValueError("DATABASE_URL must be a valid SQLAlchemy URL.")
        return cleaned

    @field_validator("LOG_LEVEL")
    @classmethod
    def validate_log_level(cls, value: str) -> str:
        upper = value.strip().upper()
        allowed = {"DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"}
        if upper not in allowed:
            raise ValueError(f"LOG_LEVEL must be one of {sorted(allowed)}.")
        return upper

    @field_validator("CORS_ORIGINS", mode="before")
    @classmethod
    def parse_cors_origins(cls, value: str | list[str]) -> list[str]:
        if isinstance(value, str):
            origins = [origin.strip() for origin in value.split(",") if origin.strip()]
        elif isinstance(value, list):
            origins = [str(origin).strip() for origin in value if str(origin).strip()]
        else:
            raise TypeError("CORS_ORIGINS must be a comma-separated string or list of strings.")
        return origins

    @model_validator(mode="after")
    def validate_security_invariants(self) -> "Settings":
        origins = self.cors_origins_list
        if self.CORS_ALLOW_CREDENTIALS and "*" in origins:
            raise ValueError(
                "Wildcard '*' in CORS_ORIGINS is not permitted when CORS_ALLOW_CREDENTIALS is True."
            )
        if self.APP_ENV == "production" and self.DEBUG:
            raise ValueError("DEBUG must be False in production.")
        if self.APP_ENV == "production" and self.ALLOW_STATIC_ADMIN_KEY:
            raise ValueError(
                "ALLOW_STATIC_ADMIN_KEY must be False in production; use OIDC/JWT auth."
            )
        return self

    @property
    def jwt_algorithms_list(self) -> list[str]:
        return [alg.strip() for alg in self.JWT_ALGORITHMS.split(",") if alg.strip()]

    @property
    def rate_limit_active(self) -> bool:
        if self.RATE_LIMIT_ENABLED is not None:
            return self.RATE_LIMIT_ENABLED
        return self.APP_ENV != "test"

    @property
    def cors_origins_list(self) -> list[str]:
        if isinstance(self.CORS_ORIGINS, list):
            return self.CORS_ORIGINS
        return [origin.strip() for origin in self.CORS_ORIGINS.split(",") if origin.strip()]


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return cached application settings."""
    return Settings()
