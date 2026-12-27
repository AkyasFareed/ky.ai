"""PissKtbConnector contract tests (no network)."""

import asyncio

from app.acquisition.connectors.base import AcquiredItem, SourceConnector, SubjectQuery
from app.acquisition.connectors.piss_ktb import PissKtbConnector, match_labels
from app.models.enums import SourceType
from tests.test_piss_ktb_client import make_client
from tests.test_piss_ktb_support import ARABIC_1, FakeSite


def _connector() -> tuple[PissKtbConnector, FakeSite]:
    site = FakeSite()
    client, _ = make_client(site, MIN_REQUEST_INTERVAL_SEC=0)
    return PissKtbConnector(client), site


def test_implements_source_connector_protocol() -> None:
    connector, _ = _connector()
    assert isinstance(connector, SourceConnector)
    assert connector.name == "piss_ktb"


def test_label_matching_handles_transliteration_variants() -> None:
    labels = ("Fiqih Shalat", "Fiqih Thoharoh", "Fiqih Nikah", "Kajian Kitab", "Aqidah")
    assert match_labels(["thaharah"], labels) == ["Fiqih Thoharoh"]
    assert match_labels(["Fiqh Sholat", "nikah"], labels) == ["Fiqih Shalat", "Fiqih Nikah"]
    assert match_labels(["wudhu"], labels) == []


def test_discover_maps_hints_to_labels_and_keywords_to_q() -> None:
    connector, site = _connector()
    subject = SubjectQuery(
        key="wudhu", label_id="Wudhu", keywords_id=("niat wudhu",), category_hints=("thaharah",)
    )
    page = asyncio.run(connector.discover(subject, limit=5))
    assert [ref.external_id for ref in page.items] == ["1111111111111111111"]
    ref = page.items[0]
    assert ref.connector == "piss_ktb" and ref.url.endswith("/2026/01/9001.html")
    assert ref.snippet and "Budi" not in ref.snippet
    feed_requests = [r for r in site.requests if r.url.path.startswith("/feeds/posts/default")]
    assert feed_requests[0].url.path == "/feeds/posts/default/-/Fiqih Thoharoh"
    assert feed_requests[0].url.params["q"] == "niat wudhu"
    assert any("/-/" not in r.url.path and r.url.params.get("q") for r in feed_requests)
    assert page.next_cursor is None


def test_discover_cursor_roundtrip() -> None:
    connector, _ = _connector()
    subject = SubjectQuery(key="x", label_id="x", keywords_id=("Assalamu", "zzz-none"))
    first = asyncio.run(connector.discover(subject, limit=1))
    assert [r.external_id for r in first.items] == ["1111111111111111111"]
    assert first.next_cursor == "s0:2"
    second = asyncio.run(connector.discover(subject, cursor=first.next_cursor, limit=5))
    assert [r.external_id for r in second.items] == ["2222222222222222222"]
    assert second.next_cursor is None


def test_fetch_returns_acquired_item() -> None:
    connector, _ = _connector()
    item = asyncio.run(connector.fetch("1111111111111111111"))
    assert isinstance(item, AcquiredItem)
    assert item.source_type is SourceType.COMMUNITY_QA
    assert item.license_hint == "copyrighted_restricted"
    assert item.external_id == "1111111111111111111"
    assert item.source_url == "https://www.piss-ktb.com/2026/01/9001.html"
    assert item.categories == ("Fiqih Thoharoh",)
    assert item.madhhab_hint == "shafii"
    assert item.author_name is None
    assert ARABIC_1 in item.original_text and "Budi" not in item.original_text
    titles = {c.kitab_title for c in item.cited_kitab}
    assert "Fathul Qorib" in titles
    assert item.book_title_arabic is None and item.volume_number is None
    assert item.raw_metadata["usage_policy"] == "pointer_only"
    assert item.raw_metadata["public_display"] == "title_and_link_only"
