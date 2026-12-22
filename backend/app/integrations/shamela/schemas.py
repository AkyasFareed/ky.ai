"""Internal Pydantic schemas for Shamela MCP discovery and normalized outputs."""

from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field


class DiscoveredToolInfo(BaseModel):
    """Metadata for a single tool discovered dynamically via MCP list_tools."""

    name: str
    description: str | None = None
    input_schema: dict[str, Any] = Field(default_factory=dict)
    read_only_hint: bool | None = None


class ShamelaConnectionStatus(BaseModel):
    """Live connectivity and capability snapshot for the Shamela MCP server."""

    connected: bool
    endpoint: str
    transport: str = "streamable_http"
    server_name: str | None = None
    server_version: str | None = None
    protocol_version: str | None = None
    tools_count: int = 0
    checked_at: datetime
    error: str | None = None


class NormalizedShamelaRecord(BaseModel):
    """Normalized read-only record parsed from a Shamela MCP tool response.

    Missing bibliographic fields remain None and are never fabricated.
    Original Arabic text is preserved verbatim separately from normalized_search_text.
    """

    original_arabic_text: str
    normalized_search_text: str
    footnotes_text: str | None = None
    indonesian_translation: str | None = None

    book_title_arabic: str | None = None
    author_name: str | None = None
    edition_identifier: str | None = None
    publisher: str | None = None
    volume_number: int | None = None
    printed_page_label: str | None = None

    external_book_id: int | None = None
    external_page_id: int | None = None
    source_url: str | None = None
    citation_markdown: str | None = None

    content_hash: str
    dedup_key: str
    mcp_tool_name: str
    retrieved_at: datetime
    raw_payload: dict[str, Any] | None = None
