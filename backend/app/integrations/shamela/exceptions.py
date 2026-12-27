"""Structured exception hierarchy for Shamela MCP integration."""

from fastapi import status

from app.core.exceptions import AppError


class ShamelaError(AppError):
    """Base error raised by the Shamela MCP adapter."""

    def __init__(
        self,
        message: str,
        code: str = "shamela_mcp_error",
        status_code: int = status.HTTP_502_BAD_GATEWAY,
        details: object | None = None,
    ) -> None:
        super().__init__(
            message=message,
            code=code,
            status_code=status_code,
            details=details,
        )


class ShamelaUnavailableError(ShamelaError):
    """Raised when the Shamela MCP server is disabled, unreachable, or unhealthy."""

    def __init__(self, message: str = "Shamela MCP server is currently unavailable.") -> None:
        super().__init__(
            message=message,
            code="shamela_unavailable",
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
        )


class ShamelaTimeoutError(ShamelaError):
    """Raised when a Shamela MCP request exceeds the configured timeout."""

    def __init__(self, message: str = "Shamela MCP request timed out.") -> None:
        super().__init__(
            message=message,
            code="shamela_timeout",
            status_code=status.HTTP_504_GATEWAY_TIMEOUT,
        )


class ShamelaRateLimitError(ShamelaError):
    """Raised when the Shamela MCP server responds with HTTP 429 rate limiting."""

    def __init__(
        self,
        message: str = "Shamela MCP server rate limit exceeded.",
        retry_after_sec: float | None = None,
    ) -> None:
        details = {"retry_after_sec": retry_after_sec} if retry_after_sec is not None else None
        super().__init__(
            message=message,
            code="shamela_rate_limited",
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            details=details,
        )


class ShamelaToolNotFoundError(ShamelaError):
    """Raised when dynamic tool discovery cannot locate a required read-only capability."""

    def __init__(self, capability: str) -> None:
        super().__init__(
            message=f"Shamela MCP server does not expose a compatible '{capability}' tool.",
            code="shamela_tool_not_found",
            status_code=status.HTTP_502_BAD_GATEWAY,
        )


class ShamelaToolResultError(ShamelaError):
    """Raised when an MCP tool returns isError=true; carries the server's error code."""

    def __init__(self, tool_name: str, details: dict[str, object] | None = None) -> None:
        self.tool_name = tool_name
        self.error_code = str((details or {}).get("error") or "tool_error")
        super().__init__(
            message=f"Shamela MCP tool '{tool_name}' returned an error response ({self.error_code}).",
            code="shamela_tool_error",
            status_code=status.HTTP_502_BAD_GATEWAY,
            details=details,
        )
