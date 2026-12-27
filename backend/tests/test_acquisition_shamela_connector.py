"""ShamelaConnector parsing tests with a mocked MCP client.

Payload *shapes* mirror the live Shamela MCP (v8.x); all titles, authors and
texts are SYNTHETIC.
"""

import asyncio

from app.acquisition.connectors.base import SubjectQuery
from app.acquisition.connectors.shamela import ShamelaConnector
from app.integrations.shamela.exceptions import ShamelaToolResultError
from app.integrations.shamela.schemas import DiscoveredToolInfo

TOOLS = [
    DiscoveredToolInfo(name="shamela_find", read_only_hint=True, input_schema={
        "properties": {"keywords": {}, "book_queries": {}, "author_queries": {}, "category_ids": {}},
        "required": ["keywords"]}),
    DiscoveredToolInfo(name="shamela_find_scoped", read_only_hint=True, input_schema={
        "properties": {"query": {}, "queries": {}, "book_ids": {}, "category_ids": {}, "date_to": {}, "limit": {}},
        "required": []}),
    DiscoveredToolInfo(name="shamela_open_many", read_only_hint=True, input_schema={
        "properties": {"pages": {}, "context": {}}, "required": ["pages"]}),
]


class FakeClient:
    def __init__(self, responses):
        self.responses = responses
        self.calls = []

    async def list_tools(self):
        return TOOLS

    async def call_tool(self, name, args):
        self.calls.append((name, args))
        value = self.responses[name]
        if isinstance(value, Exception):
            raise value
        return value


def test_discover_tags_madhhab_only_for_strict_single_madhhab_category():
    payload = {
        "results": [{"author": "SYNTHETIC مؤلف", "book_id": 11, "page_id": 3, "title": "SYNTHETIC كتاب"}],
        "evidence": {"sources": [{"book_id": 11, "page_id": 2, "text": "x",
                                  "citation": {"markdown": "[SYNTHETIC كتاب (١/ ٩٥)](https://shamela.ws/book/11/2)"}}]},
        "next_cursor": "c1",
    }
    client = FakeClient({"shamela_find_scoped": payload})
    conn = ShamelaConnector(client, discovery_date_to=1350)
    page = asyncio.run(conn.discover(SubjectQuery(key="wudhu", label_id="Wudhu", keywords_ar=("SYNTHETIC",),
                                                  category_hints=("16",)), limit=5))
    assert [r.external_id for r in page.items] == ["11:2", "11:3"]
    assert all(r.madhhab_hint == "shafii" and r.author_name == "SYNTHETIC مؤلف" for r in page.items)
    assert page.items[0].raw_metadata["date_to"] == 1350
    assert client.calls[0][1]["date_to"] == 1350 and client.calls[0][1]["category_ids"] == [16]
    assert page.next_cursor == "c1"

    general = asyncio.run(conn.discover(SubjectQuery(key="aqidah", label_id="Aqidah", keywords_ar=("SYNTHETIC",),
                                                     category_hints=("1",)), limit=5))
    assert all(r.madhhab_hint is None for r in general.items)


def test_fetch_many_separates_footnotes_and_parses_volume_page():
    payload = {"sources": [
        {"book_id": 11, "page_id": 2, "text": "SYNTHETIC نص المتن",
         "citation": {"markdown": "[SYNTHETIC كتاب (٢/ ٣١٧)](https://shamela.ws/book/11/2)"},
         "navigation": {"next_page_id": 3, "previous_page_id": 1}},
        {"book_id": 11, "page_id": 2, "field": "footnotes", "text": "(١) SYNTHETIC حاشية",
         "citation": {"markdown": "[SYNTHETIC كتاب (٢/ ٣١٧)](https://shamela.ws/book/11/2)"}},
    ]}
    client = FakeClient({"shamela_open_many": payload})
    conn = ShamelaConnector(client)
    items = asyncio.run(conn.fetch_many(["11:2", "11:9", "bad"]))
    item = items["11:2"]
    assert item.original_text == "SYNTHETIC نص المتن"
    assert item.footnotes_text == "(١) SYNTHETIC حاشية"
    assert item.volume_number == 2 and item.printed_page_label == "317" and item.page_numbers == (317,)
    assert item.book_title_arabic == "SYNTHETIC كتاب"
    assert item.author_death_year_hijri is None and item.publisher is None
    assert isinstance(items["11:9"], Exception) and isinstance(items["bad"], ValueError)
    sent = client.calls[0][1]["pages"]
    assert {"book_id": 11, "page_id": 2, "field": "footnotes"} in sent


def test_probe_death_year_bound_uses_scope_conflict():
    conn = ShamelaConnector(FakeClient({"shamela_find_scoped": {"results": []}}))
    assert asyncio.run(conn.probe_death_year_bound("11", 1350)) is True
    err = ShamelaToolResultError("shamela_find_scoped", {"error": "scope_conflict", "message": "SYNTHETIC"})
    conn = ShamelaConnector(FakeClient({"shamela_find_scoped": err}))
    assert asyncio.run(conn.probe_death_year_bound("11", 1350)) is False
