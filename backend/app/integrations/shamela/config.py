"""Backend-only configuration for the Shamela MCP connector."""

from dataclasses import dataclass

from app.core.config import Settings, get_settings


@dataclass(frozen=True)
class ShamelaConfig:
    """Validated runtime settings for the Shamela MCP HTTP client."""

    endpoint_url: str
    enabled: bool = True
    connect_timeout_sec: float = 10.0
    request_timeout_sec: float = 30.0
    max_retries: int = 2
    retry_backoff_sec: float = 0.5

    @classmethod
    def from_settings(cls, settings: Settings | None = None) -> "ShamelaConfig":
        resolved = settings or get_settings()
        return cls(
            endpoint_url=resolved.SHAMELA_MCP_URL.rstrip("/"),
            enabled=resolved.SHAMELA_MCP_ENABLED,
            connect_timeout_sec=resolved.SHAMELA_MCP_CONNECT_TIMEOUT,
            request_timeout_sec=resolved.SHAMELA_MCP_REQUEST_TIMEOUT,
            max_retries=resolved.SHAMELA_MCP_MAX_RETRIES,
            retry_backoff_sec=resolved.SHAMELA_MCP_RETRY_BACKOFF,
        )
