"""High-level read-only Shamela MCP operations backed by dynamic tool discovery."""

from datetime import UTC, datetime
from typing import Any

from app.integrations.shamela.adapter import normalize_shamela_response
from app.integrations.shamela.client import ShamelaMCPClient
from app.integrations.shamela.discovery import resolve_open_page_tool, resolve_search_tool
from app.integrations.shamela.schemas import NormalizedShamelaRecord


class ShamelaToolsService:
    """Executes read-only search and page retrieval via dynamically discovered MCP tools."""

    def __init__(self, client: ShamelaMCPClient | None = None) -> None:
        self._client = client or ShamelaMCPClient()

    async def search_books(
        self,
        *,
        keywords: list[str],
        book_queries: list[str] | None = None,
        author_queries: list[str] | None = None,
        difficulty: str = "easy",
        field: str | None = None,
        include_raw_payload: bool = True,
    ) -> tuple[str, list[NormalizedShamelaRecord]]:
        """Discover the search tool dynamically, execute search, and normalize results."""
        discovered_tools = await self._client.list_tools()
        search_tool = resolve_search_tool(discovered_tools)
        props = search_tool.input_schema.get("properties", {})

        arguments: dict[str, Any] = {}
        if "keywords" in props:
            arguments["keywords"] = keywords
        elif "query" in props:
            arguments["query"] = " ".join(keywords)

        if book_queries and "book_queries" in props:
            arguments["book_queries"] = book_queries
        if author_queries and "author_queries" in props:
            arguments["author_queries"] = author_queries
        if difficulty and "difficulty" in props:
            arguments["difficulty"] = difficulty
        if field and "field" in props:
            arguments["field"] = field

        retrieved_at = datetime.now(UTC)
        payload = await self._client.call_tool(search_tool.name, arguments)
        records = normalize_shamela_response(
            payload,
            mcp_tool_name=search_tool.name,
            retrieved_at=retrieved_at,
            include_raw_payload=include_raw_payload,
        )
        return search_tool.name, records

    async def read_page(
        self,
        *,
        book_id: int,
        page_id: int,
        field: str = "body",
        include_raw_payload: bool = True,
    ) -> tuple[str, list[NormalizedShamelaRecord]]:
        """Discover the page-reading tool dynamically and normalize retrieved page text."""
        discovered_tools = await self._client.list_tools()
        open_tool = resolve_open_page_tool(discovered_tools)
        props = open_tool.input_schema.get("properties", {})

        arguments: dict[str, Any] = {"book_id": book_id, "page_id": page_id}
        if field and "field" in props:
            arguments["field"] = field

        retrieved_at = datetime.now(UTC)
        payload = await self._client.call_tool(open_tool.name, arguments)
        records = normalize_shamela_response(
            payload,
            mcp_tool_name=open_tool.name,
            retrieved_at=retrieved_at,
            include_raw_payload=include_raw_payload,
        )
        return open_tool.name, records
