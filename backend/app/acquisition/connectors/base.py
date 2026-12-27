"""Shared contract every knowledge-source connector implements.

A connector only *acquires* data. It never decides licensing approval or public
eligibility: those are decided by the curation policy in ``app.acquisition``.
Connectors must use official APIs, MCP servers, or other permitted access paths,
respect robots.txt and rate limits, and never fabricate metadata. A field the
source does not supply stays ``None``.
"""

from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Literal, Protocol, runtime_checkable

from app.models.enums import SourceType

# What the connector knows about redistribution rights. A hint, never an approval.
LicenseHint = Literal[
    "unknown",
    "copyrighted_restricted",  # e.g. a site with an explicit copyright notice
    "classical_text_digital_edition",  # pre-modern work; digital edition rights unclear
    "explicit_open_license",  # source states an open licence (record the evidence)
]


@dataclass(frozen=True)
class SubjectQuery:
    """A subject the discovery engine wants coverage for (e.g. 'wudhu')."""

    key: str
    label_id: str
    keywords_ar: tuple[str, ...] = ()
    keywords_id: tuple[str, ...] = ()
    category_hints: tuple[str, ...] = ()


@dataclass(frozen=True)
class KitabCitation:
    """A kitab reference found inside acquired text (used to drive further discovery)."""

    kitab_title: str
    author: str | None = None
    volume: str | None = None
    page: str | None = None
    arabic_excerpt: str | None = None


@dataclass(frozen=True)
class DiscoveredRef:
    """A pointer to something worth fetching. Cheap to produce; no full text required."""

    connector: str
    external_id: str
    title: str | None = None
    url: str | None = None
    updated_at: datetime | None = None
    snippet: str | None = None
    # Additive (backward-compatible) fields used by the acquisition pipeline.
    # Book-level grouping key, as supplied by the source (e.g. Shamela book_id).
    book_external_id: str | None = None
    author_name: str | None = None
    madhhab_hint: str | None = None
    raw_metadata: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class DiscoveryPage:
    items: list[DiscoveredRef]
    next_cursor: str | None = None


@dataclass(frozen=True)
class AcquiredItem:
    """Full content for one unit (a kitab page, a Q&A post, a fatwa)."""

    connector: str
    source_type: SourceType
    external_id: str
    # Exact text as supplied by the source. Never normalized or rewritten here.
    original_text: str
    license_hint: LicenseHint = "unknown"
    title: str | None = None
    author_name: str | None = None
    author_death_year_hijri: int | None = None
    book_title_arabic: str | None = None
    book_title_latin: str | None = None
    publisher: str | None = None
    edition_identifier: str | None = None
    volume_number: int | None = None
    printed_page_label: str | None = None
    page_numbers: tuple[int, ...] = ()
    footnotes_text: str | None = None
    source_url: str | None = None
    published_at: datetime | None = None
    updated_at: datetime | None = None
    categories: tuple[str, ...] = ()
    madhhab_hint: str | None = None
    cited_kitab: tuple[KitabCitation, ...] = ()
    raw_metadata: dict[str, Any] = field(default_factory=dict)


@runtime_checkable
class SourceConnector(Protocol):
    """Interface implemented by Shamela, PISS-KTB, and future connectors."""

    name: str

    async def discover(
        self, subject: SubjectQuery, *, cursor: str | None = None, limit: int = 20
    ) -> DiscoveryPage: ...

    async def fetch(self, external_id: str) -> AcquiredItem: ...
