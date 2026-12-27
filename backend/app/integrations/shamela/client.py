"""Official MCP Python SDK Streamable HTTP client for Maktabah al-Shamela."""

import asyncio
import json
import logging
from collections.abc import AsyncIterator, Callable
from contextlib import asynccontextmanager
from datetime import UTC, datetime
from typing import Any

import httpx
from mcp import ClientSession
from mcp.client.streamable_http import streamablehttp_client

from app.integrations.shamela.config import ShamelaConfig
from app.integrations.shamela.exceptions import (
    ShamelaError,
    ShamelaRateLimitError,
    ShamelaTimeoutError,
    ShamelaToolResultError,
    ShamelaUnavailableError,
)
from app.integrations.shamela.schemas import DiscoveredToolInfo, ShamelaConnectionStatus

logger = logging.getLogger(__name__)


def _first_leaf_exception(exc: BaseException) -> BaseException:
    """Return the first non-group exception inside (possibly nested) exception groups."""
    while isinstance(exc, BaseExceptionGroup) and exc.exceptions:
        exc = exc.exceptions[0]
    return exc


def _tool_error_details(result: Any) -> dict[str, Any]:
    """Extract the server's structured error ({"error": code, "message": ...}) if present."""
    for block in getattr(result, "content", None) or []:
        text = getattr(block, "text", None)
        if isinstance(text, str) and text.strip():
            try:
                parsed = json.loads(text)
            except ValueError:
                return {"message": text[:500]}
            if isinstance(parsed, dict):
                return {k: parsed.get(k) for k in ("error", "message") if k in parsed}
    return {}


class ShamelaMCPClient:
    """Resilient read-only MCP client using official Streamable HTTP transport."""

    def __init__(
        self,
        config: ShamelaConfig | None = None,
        session_factory: Callable[[], Any] | None = None,
    ) -> None:
        self._config = config or ShamelaConfig.from_settings()
        self._session_factory = session_factory

    @property
    def config(self) -> ShamelaConfig:
        return self._config

    @asynccontextmanager
    async def _open_session(self) -> AsyncIterator[Any]:
        if not self._config.enabled:
            raise ShamelaUnavailableError("Shamela MCP integration is disabled by configuration.")

        if self._session_factory is not None:
            async with self._session_factory() as session:
                yield session
            return

        async with (
            streamablehttp_client(
                self._config.endpoint_url,
                timeout=self._config.connect_timeout_sec,
                sse_read_timeout=self._config.request_timeout_sec,
            ) as (read_stream, write_stream, _),
            ClientSession(read_stream, write_stream) as session,
        ):
            yield session

    async def _execute_with_retry(self, operation_name: str, coro_fn: Callable[[], Any]) -> Any:
        last_exc: Exception | None = None
        attempts = self._config.max_retries + 1

        for attempt in range(1, attempts + 1):
            try:
                return await asyncio.wait_for(
                    coro_fn(),
                    timeout=self._config.request_timeout_sec,
                )
            except TimeoutError as exc:
                last_exc = ShamelaTimeoutError(
                    f"Shamela MCP '{operation_name}' timed out after "
                    f"{self._config.request_timeout_sec}s."
                )
                logger.warning(
                    "Shamela MCP timeout on %s (attempt %s/%s)",
                    operation_name,
                    attempt,
                    attempts,
                )
                if attempt < attempts:
                    await asyncio.sleep(self._config.retry_backoff_sec * attempt)
                    continue
                raise last_exc from exc
            except httpx.HTTPStatusError as exc:
                status_code = exc.response.status_code
                if status_code == 429:
                    retry_after = exc.response.headers.get("Retry-After")
                    retry_sec = float(retry_after) if retry_after and retry_after.isdigit() else None
                    last_exc = ShamelaRateLimitError(retry_after_sec=retry_sec)
                    logger.warning(
                        "Shamela MCP rate limited (429) on %s (attempt %s/%s)",
                        operation_name,
                        attempt,
                        attempts,
                    )
                    if attempt < attempts:
                        delay = retry_sec if retry_sec is not None else self._config.retry_backoff_sec * attempt
                        await asyncio.sleep(min(delay, 5.0))
                        continue
                    raise last_exc from exc
                if status_code >= 500:
                    last_exc = ShamelaUnavailableError(
                        f"Shamela MCP returned HTTP {status_code} during '{operation_name}'."
                    )
                    if attempt < attempts:
                        await asyncio.sleep(self._config.retry_backoff_sec * attempt)
                        continue
                    raise last_exc from exc
                raise ShamelaError(
                    f"Shamela MCP HTTP error {status_code} during '{operation_name}'."
                ) from exc
            except (httpx.ConnectError, httpx.NetworkError, OSError) as exc:
                last_exc = ShamelaUnavailableError(
                    f"Unable to reach Shamela MCP endpoint during '{operation_name}'."
                )
                logger.warning(
                    "Shamela MCP connection error on %s (attempt %s/%s): %s",
                    operation_name,
                    attempt,
                    attempts,
                    type(exc).__name__,
                )
                if attempt < attempts:
                    await asyncio.sleep(self._config.retry_backoff_sec * attempt)
                    continue
                raise last_exc from exc
            except ShamelaError:
                raise
            except BaseExceptionGroup as group:
                # anyio task groups inside the MCP SDK wrap errors raised in the session.
                leaf = _first_leaf_exception(group)
                if isinstance(leaf, ShamelaError):
                    raise leaf from group
                if isinstance(leaf, httpx.HTTPStatusError) and leaf.response.status_code == 429:
                    last_exc = ShamelaRateLimitError()
                    if attempt < attempts:
                        await asyncio.sleep(min(self._config.retry_backoff_sec * attempt, 5.0))
                        continue
                    raise last_exc from group
                if isinstance(leaf, (httpx.ConnectError, httpx.NetworkError, OSError, TimeoutError)):
                    last_exc = ShamelaUnavailableError(
                        f"Unable to reach Shamela MCP endpoint during '{operation_name}'."
                    )
                    if attempt < attempts:
                        await asyncio.sleep(self._config.retry_backoff_sec * attempt)
                        continue
                    raise last_exc from group
                logger.error(
                    "Unexpected Shamela MCP error on %s: %s",
                    operation_name,
                    type(leaf).__name__,
                )
                raise ShamelaUnavailableError(
                    f"Shamela MCP operation '{operation_name}' failed: {type(leaf).__name__}."
                ) from group
            except Exception as exc:
                logger.error(
                    "Unexpected Shamela MCP error on %s: %s",
                    operation_name,
                    type(exc).__name__,
                )
                raise ShamelaUnavailableError(
                    f"Shamela MCP operation '{operation_name}' failed: {type(exc).__name__}."
                ) from exc

        if last_exc is not None:
            raise last_exc
        raise ShamelaUnavailableError()

    async def check_connection(self) -> ShamelaConnectionStatus:
        """Verify MCP handshake and count dynamically discovered tools."""
        checked_at = datetime.now(UTC)
        try:
            async def _probe() -> ShamelaConnectionStatus:
                async with self._open_session() as session:
                    init_result = await session.initialize()
                    tools_result = await session.list_tools()
                    server_info = getattr(init_result, "serverInfo", None)
                    return ShamelaConnectionStatus(
                        connected=True,
                        endpoint=self._config.endpoint_url,
                        transport="streamable_http",
                        server_name=getattr(server_info, "name", None),
                        server_version=getattr(server_info, "version", None),
                        protocol_version=getattr(init_result, "protocolVersion", None),
                        tools_count=len(getattr(tools_result, "tools", [])),
                        checked_at=checked_at,
                    )

            return await self._execute_with_retry("check_connection", _probe)
        except ShamelaError as exc:
            return ShamelaConnectionStatus(
                connected=False,
                endpoint=self._config.endpoint_url,
                transport="streamable_http",
                checked_at=checked_at,
                error=exc.message,
            )

    async def list_tools(self) -> list[DiscoveredToolInfo]:
        """Discover available MCP tools dynamically via list_tools()."""
        async def _discover() -> list[DiscoveredToolInfo]:
            async with self._open_session() as session:
                await session.initialize()
                tools_result = await session.list_tools()
                discovered: list[DiscoveredToolInfo] = []
                for tool in getattr(tools_result, "tools", []):
                    annotations = getattr(tool, "annotations", None)
                    read_only = getattr(annotations, "readOnlyHint", None) if annotations else None
                    discovered.append(
                        DiscoveredToolInfo(
                            name=tool.name,
                            description=getattr(tool, "description", None),
                            input_schema=dict(getattr(tool, "inputSchema", {}) or {}),
                            read_only_hint=read_only,
                        )
                    )
                return discovered

        return await self._execute_with_retry("list_tools", _discover)

    async def call_tool(self, tool_name: str, arguments: dict[str, Any]) -> dict[str, Any]:
        """Invoke a discovered read-only MCP tool and return its structured payload."""
        async def _invoke() -> dict[str, Any]:
            async with self._open_session() as session:
                await session.initialize()
                result = await session.call_tool(tool_name, arguments)
                if getattr(result, "isError", False):
                    raise ShamelaToolResultError(tool_name, _tool_error_details(result))

                structured = getattr(result, "structuredContent", None)
                if isinstance(structured, dict):
                    return structured

                # Fallback: parse JSON text content block if structuredContent is absent
                content = getattr(result, "content", None) or []
                for block in content:
                    block_text = getattr(block, "text", None)
                    if isinstance(block_text, str) and block_text.strip():
                        return {"text": block_text}
                return {}

        return await self._execute_with_retry(f"call_tool:{tool_name}", _invoke)
