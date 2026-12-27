"""Standalone settings for the PISS-KTB Blogger-feed client.

This module deliberately depends only on ``pydantic-settings`` (not on
``app.core.config``) so the same core can be imported by the standalone MCP
server in ``mcp_servers/piss_ktb`` without pulling in the FastAPI backend.
"""

from functools import lru_cache

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

DEFAULT_USER_AGENT = "KyAI-Bot/0.1 (+https://ky-ai-theta.vercel.app)"


class PissKtbSettings(BaseSettings):
    """Runtime configuration, read from ``PISS_KTB_*`` environment variables."""

    model_config = SettingsConfigDict(
        env_prefix="PISS_KTB_", env_file=None, extra="ignore", frozen=True
    )

    ENABLED: bool = True
    BASE_URL: str = "https://www.piss-ktb.com"
    USER_AGENT: str = DEFAULT_USER_AGENT
    # Politeness: minimum seconds between two requests from this process.
    MIN_REQUEST_INTERVAL_SEC: float = Field(default=2.0, ge=0.0)
    CONNECT_TIMEOUT_SEC: float = Field(default=10.0, gt=0.0)
    REQUEST_TIMEOUT_SEC: float = Field(default=30.0, gt=0.0)
    MAX_RETRIES: int = Field(default=2, ge=0, le=5)
    RETRY_BACKOFF_SEC: float = Field(default=2.0, ge=0.0)
    # Upper bound for a server-requested Retry-After wait.
    MAX_RETRY_AFTER_SEC: float = Field(default=60.0, ge=0.0)
    ROBOTS_CACHE_TTL_SEC: float = Field(default=24 * 3600.0, ge=0.0)
    MAX_RESULTS_LIMIT: int = Field(default=25, ge=1, le=150)
    # Published author names that are the site/admin account (kept); others dropped.
    ADMIN_AUTHOR_NAMES: tuple[str, ...] = ("PISS-KTB", "PISS KTB", "Admin PISS-KTB")

    @property
    def base_url(self) -> str:
        return self.BASE_URL.rstrip("/")


@lru_cache
def get_piss_ktb_settings() -> PissKtbSettings:
    return PissKtbSettings()
