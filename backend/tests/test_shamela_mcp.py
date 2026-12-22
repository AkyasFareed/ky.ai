"""Deterministic unit tests for the Shamela MCP connector, discovery, and normalizer."""

import asyncio
from contextlib import asynccontextmanager
from types import SimpleNamespace

import httpx
import pytest

from app.integrations.shamela.adapter import (
    normalize_arabic_search_text,
    normalize_shamela_response,
)
from app.integrations.shamela.client import ShamelaMCPClient
from app.integrations.shamela.config import ShamelaConfig
from app.integrations.shamela.discovery import resolve_open_page_tool, resolve_search_tool
from app.integrations.shamela.exceptions import (
    ShamelaRateLimitError,
    ShamelaTimeoutError,
    ShamelaToolNotFoundError,
    ShamelaUnavailableError,
)
from app.integrations.shamela.tools import ShamelaToolsService


class _FakeSession:
    def __init__(self, *, tools=None, call_result=None, call_error=None):
        self._tools = tools or []
        self._call_result = call_result
        self._call_error = call_error

    async def initialize(self):
        return SimpleNamespace(
            serverInfo=SimpleNamespace(name="shamela", version="8.1.0"),
            protocolVersion="2025-11-25",
        )

    async def list_tools(self):
        return SimpleNamespace(tools=self._tools)

    async def call_tool(self, _name, _arguments):
        if self._call_error is not None:
            raise self._call_error
        return self._call_result


def _make_fake_tools():
    return [
        SimpleNamespace(
            name="custom_search_tool",
            description="Dynamic read-only search tool",
            annotations=SimpleNamespace(readOnlyHint=True),
            inputSchema={
                "type": "object",
                "required": ["keywords"],
                "properties": {
                    "keywords": {"type": "array"},
                    "difficulty": {"type": "string"},
                },
            },
        ),
        SimpleNamespace(
            name="custom_open_tool",
            description="Dynamic read-only page reader",
            annotations=SimpleNamespace(readOnlyHint=True),
            inputSchema={
                "type": "object",
                "required": ["book_id", "page_id"],
                "properties": {
                    "book_id": {"type": "integer"},
                    "page_id": {"type": "integer"},
                    "field": {"type": "string"},
                },
            },
        ),
    ]


def test_mcp_connection_and_dynamic_tool_discovery() -> None:
    @asynccontextmanager
    async def factory():
        yield _FakeSession(tools=_make_fake_tools())

    client = ShamelaMCPClient(
        config=ShamelaConfig(endpoint_url="https://mcp.shamela.ws", max_retries=0),
        session_factory=factory,
    )

    status = asyncio.run(client.check_connection())
    assert status.connected is True
    assert status.server_name == "shamela"
    assert status.tools_count == 2

    discovered = asyncio.run(client.list_tools())
    assert resolve_search_tool(discovered).name == "custom_search_tool"
    assert resolve_open_page_tool(discovered).name == "custom_open_tool"

    with pytest.raises(ShamelaToolNotFoundError):
        resolve_search_tool([])


def test_search_parsing_arabic_preservation_footnotes_and_missing_metadata() -> None:
    exact_arabic = "شُرُوطُ الْوُضُوءِ: الإِسْلَامُ وَالتَّمْيِيزُ"
    footnote = "حاشية: انظر المنهاج القويم"
    payload = {
        "layers": {
            "primary": [
                {
                    "book_id": 9973,
                    "book_title": "المنهاج القويم",
                    "author_name": "ابن حجر الهيتمي",
                }
            ]
        },
        "evidence": {
            "sources": [
                {
                    "book_id": 9973,
                    "page_id": 33,
                    "citation": {
                        "markdown": "[المنهاج القويم (ج ١/ص ٣٣)](https://shamela.ws/book/9973/33)"
                    },
                    "text": f"{exact_arabic}\nــــ\n{footnote}",
                },
                # Duplicate result should be deduplicated cleanly
                {
                    "book_id": 9973,
                    "page_id": 33,
                    "citation": {
                        "markdown": "[المنهاج القويم (ج ١/ص ٣٣)](https://shamela.ws/book/9973/33)"
                    },
                    "text": f"{exact_arabic}\nــــ\n{footnote}",
                },
            ]
        },
    }

    records = normalize_shamela_response(payload, mcp_tool_name="custom_search_tool")
    assert len(records) == 1
    rec = records[0]

    # Exact Arabic preserved byte-for-byte; normalized search text stripped separately
    assert rec.original_arabic_text == exact_arabic
    assert rec.normalized_search_text == normalize_arabic_search_text(exact_arabic)
    assert rec.normalized_search_text != rec.original_arabic_text
    assert rec.footnotes_text == footnote

    # Provided bibliographic metadata preserved; missing fields stay None (never fabricated)
    assert rec.book_title_arabic == "المنهاج القويم"
    assert rec.author_name == "ابن حجر الهيتمي"
    assert rec.volume_number == 1
    assert rec.printed_page_label == "33"
    assert rec.source_url == "https://shamela.ws/book/9973/33"
    assert rec.edition_identifier is None
    assert rec.publisher is None
    assert rec.indonesian_translation is None
    assert rec.mcp_tool_name == "custom_search_tool"
    assert rec.retrieved_at is not None


def test_timeout_rate_limit_and_unavailable_handling() -> None:
    # 1. Timeout
    @asynccontextmanager
    async def timeout_factory():
        yield _FakeSession(tools=_make_fake_tools(), call_error=TimeoutError())

    timeout_client = ShamelaMCPClient(
        config=ShamelaConfig(
            endpoint_url="https://mcp.shamela.ws",
            max_retries=0,
            retry_backoff_sec=0.0,
        ),
        session_factory=timeout_factory,
    )
    with pytest.raises(ShamelaTimeoutError):
        asyncio.run(timeout_client.call_tool("custom_search_tool", {"keywords": ["الوضوء"]}))

    # 2. HTTP 429 rate limit
    req = httpx.Request("POST", "https://mcp.shamela.ws")
    resp_429 = httpx.Response(429, headers={"Retry-After": "10"}, request=req)
    http_429 = httpx.HTTPStatusError("Too many requests", request=req, response=resp_429)

    @asynccontextmanager
    async def rate_limit_factory():
        yield _FakeSession(tools=_make_fake_tools(), call_error=http_429)

    rl_client = ShamelaMCPClient(
        config=ShamelaConfig(
            endpoint_url="https://mcp.shamela.ws",
            max_retries=0,
            retry_backoff_sec=0.0,
        ),
        session_factory=rate_limit_factory,
    )
    with pytest.raises(ShamelaRateLimitError):
        asyncio.run(rl_client.call_tool("custom_search_tool", {"keywords": ["الوضوء"]}))

    # 3. Disabled / unavailable fallback
    disabled_client = ShamelaMCPClient(
        config=ShamelaConfig(endpoint_url="https://mcp.shamela.ws", enabled=False)
    )
    status = asyncio.run(disabled_client.check_connection())
    assert status.connected is False
    assert status.error is not None
    with pytest.raises(ShamelaUnavailableError):
        asyncio.run(disabled_client.list_tools())


def test_tools_service_executes_discovered_search() -> None:
    call_res = SimpleNamespace(
        isError=False,
        structuredContent={
            "evidence": {
                "sources": [
                    {
                        "book_id": 100,
                        "page_id": 5,
                        "citation": {"markdown": "[كتاب الطهارة (ص ٥)](https://shamela.ws/book/100/5)"},
                        "text": "باب المياه",
                    }
                ]
            }
        },
    )

    @asynccontextmanager
    async def factory():
        yield _FakeSession(tools=_make_fake_tools(), call_result=call_res)

    client = ShamelaMCPClient(
        config=ShamelaConfig(endpoint_url="https://mcp.shamela.ws", max_retries=0),
        session_factory=factory,
    )
    tools_service = ShamelaToolsService(client=client)
    tool_name, records = asyncio.run(tools_service.search_books(keywords=["باب المياه"]))
    assert tool_name == "custom_search_tool"
    assert len(records) == 1
    assert records[0].printed_page_label == "5"
