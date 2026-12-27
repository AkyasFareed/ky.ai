"""PISS-KTB MCP server: tool registration and calls via the SDK in-memory client."""

import asyncio
import json
import sys
from pathlib import Path

from mcp.shared.memory import create_connected_server_and_client_session

from tests.test_piss_ktb_client import make_client
from tests.test_piss_ktb_support import FakeSite

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "mcp_servers" / "piss_ktb"))

from piss_ktb_mcp.server import TOOL_NAMES, build_server


def _server():
    site = FakeSite()
    client, _ = make_client(site, MIN_REQUEST_INTERVAL_SEC=0)
    return build_server(client), site


def test_tools_registered_read_only() -> None:
    server, _ = _server()

    async def run():
        async with create_connected_server_and_client_session(server) as session:
            return await session.list_tools()

    tools = asyncio.run(run()).tools
    assert {t.name for t in tools} == set(TOOL_NAMES)
    for tool in tools:
        assert tool.annotations is not None and tool.annotations.readOnlyHint is True
        assert tool.annotations.destructiveHint is False


def test_tool_calls_return_pointer_only_payloads() -> None:
    server, site = _server()

    async def run():
        async with create_connected_server_and_client_session(server) as session:
            labels = await session.call_tool("piss_list_labels", {})
            search = await session.call_tool("piss_search", {"query": "niat", "max_results": 50})
            post = await session.call_tool(
                "piss_open_post", {"post_id_or_url": "1111111111111111111"}
            )
            refs = await session.call_tool(
                "piss_extract_kitab_refs",
                {"post_id_or_url": "https://www.piss-ktb.com/2026/01/9001.html"},
            )
            bad = await session.call_tool(
                "piss_open_post", {"post_id_or_url": "https://www.piss-ktb.com/search?q=x"}
            )
            return labels, search, post, refs, bad

    labels, search, post, refs, bad = asyncio.run(run())
    assert "Fiqih Shalat" in labels.structuredContent["labels"]
    assert search.structuredContent["results"][0]["post_id"]
    assert site.requests[2].url.params["max-results"] == "25"
    opened = post.structuredContent["post"]
    assert opened["url"].endswith("/2026/01/9001.html")
    assert "answer" not in opened and "question" not in opened  # no full text
    assert "Budi" not in json.dumps(post.structuredContent)
    assert post.structuredContent["usage_policy"].startswith("pointer_only")
    assert any(r["kitab_title"] == "Fathul Qorib" for r in refs.structuredContent["kitab_refs"])
    assert bad.isError
