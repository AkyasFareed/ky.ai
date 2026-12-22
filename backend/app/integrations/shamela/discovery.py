"""Dynamic capability resolution for Shamela MCP tools.

Never hardcodes assumed tool names; inspects dynamically discovered tool
metadata and input schemas to resolve read-only search and page-reading tools.
"""

from app.integrations.shamela.exceptions import ShamelaToolNotFoundError
from app.integrations.shamela.schemas import DiscoveredToolInfo


def _is_read_only_compatible(tool: DiscoveredToolInfo) -> bool:
    """Permit tools explicitly marked read-only or with unspecified hint (never destructive)."""
    return tool.read_only_hint is not False


def resolve_search_tool(tools: list[DiscoveredToolInfo]) -> DiscoveredToolInfo:
    """Locate the primary read-only search tool from discovered MCP tools."""
    # Prefer tool requiring `keywords` (general search entry point)
    for tool in tools:
        if not _is_read_only_compatible(tool):
            continue
        props = tool.input_schema.get("properties", {})
        required = tool.input_schema.get("required") or []
        if "keywords" in props and "keywords" in required:
            return tool

    # Secondary fallback: any read-only tool accepting query/keywords
    for tool in tools:
        if not _is_read_only_compatible(tool):
            continue
        props = tool.input_schema.get("properties", {})
        if "keywords" in props or "query" in props:
            return tool

    raise ShamelaToolNotFoundError("search")


def resolve_open_page_tool(tools: list[DiscoveredToolInfo]) -> DiscoveredToolInfo:
    """Locate the read-only single-page reading tool from discovered MCP tools."""
    for tool in tools:
        if not _is_read_only_compatible(tool):
            continue
        props = tool.input_schema.get("properties", {})
        required = tool.input_schema.get("required") or []
        if "book_id" in required and "page_id" in required and "book_id" in props:
            return tool

    raise ShamelaToolNotFoundError("open_page")
