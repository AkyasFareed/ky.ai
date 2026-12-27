"""Normalization and provenance adapter for Shamela MCP payloads.

All external MCP content is treated as untrusted data. Original Arabic text is
preserved verbatim; search normalization writes only to `normalized_search_text`.
Missing bibliographic fields are kept as None and never fabricated.
"""

import hashlib
import re
from datetime import UTC, datetime
from typing import Any

from app.integrations.shamela.schemas import NormalizedShamelaRecord
from app.retrieval.normalization import normalize_arabic_search_text

_WHITESPACE_RE = re.compile(r"\s+")
_MARKDOWN_LINK_RE = re.compile(r"\[([^\]]+)\]\((https?://[^)\s]+)\)")
# Matches "(ص ١٥)", "(ج ٢/ ص ١٥)" and the live Shamela volume form "(١/ ٣١٧)" at label end.
_CITATION_VOL_PAGE_RE = re.compile(
    r"\((?:(?:ج\s*)?([٠-٩0-9]+)\s*[/،,]\s*)?(?:ص\s*)?([٠-٩0-9]+)\)\s*$"
)
_FOOTNOTE_SPLIT_RE = re.compile(r"\n\s*[ـ\-=_]{3,}\s*\n")

_ARABIC_INDIC_DIGITS = str.maketrans("٠١٢٣٤٥٦٧٨٩", "0123456789")


def compute_content_hash(original_arabic_text: str) -> str:
    """Compute a deterministic SHA-256 hash of exact original Arabic text."""
    return hashlib.sha256(original_arabic_text.encode("utf-8")).hexdigest()


def compute_dedup_key(
    *,
    provider: str,
    content_hash: str,
    external_book_id: int | None = None,
    external_page_id: int | None = None,
    locator_value: str | None = None,
) -> str:
    """Compute a stable deduplication key combining provenance and content hash."""
    parts = [
        provider,
        str(external_book_id or ""),
        str(external_page_id or ""),
        (locator_value or "").strip(),
        content_hash,
    ]
    return hashlib.sha256("|".join(parts).encode("utf-8")).hexdigest()


def _parse_citation_markdown(
    markdown: str | None,
) -> tuple[str | None, int | None, str | None, str | None]:
    """Extract (book_title, volume_number, printed_page_label, source_url) if present."""
    if not markdown or not isinstance(markdown, str):
        return None, None, None, None

    match = _MARKDOWN_LINK_RE.search(markdown)
    if not match:
        return None, None, None, None

    label = match.group(1).strip()
    url = match.group(2).strip()
    volume_num: int | None = None
    page_label: str | None = None

    vp_match = _CITATION_VOL_PAGE_RE.search(label)
    if vp_match:
        if vp_match.group(1):
            volume_num = int(vp_match.group(1).translate(_ARABIC_INDIC_DIGITS))
        if vp_match.group(2):
            page_label = vp_match.group(2).translate(_ARABIC_INDIC_DIGITS)
        title = label[: vp_match.start()].strip() or None
    else:
        title = label or None

    return title, volume_num, page_label, url


def _split_main_and_footnotes(raw_text: str, field_hint: str | None) -> tuple[str, str | None]:
    """Separate main text and footnotes when explicitly exposed by the MCP payload."""
    if field_hint == "footnotes":
        return raw_text, raw_text

    parts = _FOOTNOTE_SPLIT_RE.split(raw_text, maxsplit=1)
    if len(parts) == 2 and parts[0].strip() and parts[1].strip():
        return parts[0], parts[1]
    return raw_text, None


def _extract_book_meta_map(structured_payload: dict[str, Any]) -> dict[int, dict[str, Any]]:
    """Collect optional per-book metadata from `layers` if returned by Shamela MCP."""
    meta_by_book: dict[int, dict[str, Any]] = {}
    layers = structured_payload.get("layers")
    entry_lists: list[object] = []
    if isinstance(layers, dict):
        entry_lists.extend(layers.values())
    elif isinstance(layers, list):
        # Live shamela_find (v8.x): layers = [{"key": "main", "results": [...]}, ...]
        for layer in layers:
            if isinstance(layer, dict):
                entry_lists.append(layer.get("results"))
    # shamela_find_scoped returns a flat "results" list
    entry_lists.append(structured_payload.get("results"))
    for entries in entry_lists:
        if not isinstance(entries, list):
            continue
        for item in entries:
            if isinstance(item, dict) and isinstance(item.get("book_id"), int):
                meta_by_book.setdefault(item["book_id"], item)
    return meta_by_book


def normalize_shamela_response(
    structured_payload: dict[str, Any],
    *,
    mcp_tool_name: str,
    retrieved_at: datetime | None = None,
    include_raw_payload: bool = True,
) -> list[NormalizedShamelaRecord]:
    """Normalize a raw Shamela MCP search/open response into internal records."""
    timestamp = retrieved_at or datetime.now(UTC)
    book_meta_map = _extract_book_meta_map(structured_payload)

    raw_sources: list[dict[str, Any]] = []
    evidence = structured_payload.get("evidence")
    if isinstance(evidence, dict) and isinstance(evidence.get("sources"), list):
        raw_sources = [s for s in evidence["sources"] if isinstance(s, dict)]
    elif isinstance(structured_payload.get("sources"), list):
        raw_sources = [s for s in structured_payload["sources"] if isinstance(s, dict)]
    elif isinstance(structured_payload.get("text"), str):
        raw_sources = [structured_payload]

    normalized_records: list[NormalizedShamelaRecord] = []
    seen_dedup_keys: set[str] = set()

    for item in raw_sources:
        raw_text = item.get("text")
        if not isinstance(raw_text, str) or not raw_text.strip():
            continue

        field_hint = item.get("field") if isinstance(item.get("field"), str) else None
        main_text, footnotes_text = _split_main_and_footnotes(raw_text, field_hint)

        citation = item.get("citation")
        citation_md = (
            citation.get("markdown")
            if isinstance(citation, dict) and isinstance(citation.get("markdown"), str)
            else None
        )
        parsed_title, parsed_vol, parsed_page, parsed_url = _parse_citation_markdown(citation_md)

        book_id = item.get("book_id") if isinstance(item.get("book_id"), int) else None
        page_id = item.get("page_id") if isinstance(item.get("page_id"), int) else None
        book_meta = book_meta_map.get(book_id, {}) if book_id is not None else {}

        book_title = (
            book_meta.get("book_title")
            or book_meta.get("title")
            or parsed_title
        )
        author_name = book_meta.get("author_name") or book_meta.get("author")
        edition_identifier = book_meta.get("edition")
        publisher = book_meta.get("publisher")

        content_hash = compute_content_hash(main_text)
        dedup_key = compute_dedup_key(
            provider="shamela_mcp",
            content_hash=content_hash,
            external_book_id=book_id,
            external_page_id=page_id,
            locator_value=parsed_page,
        )
        if dedup_key in seen_dedup_keys:
            continue
        seen_dedup_keys.add(dedup_key)

        normalized_records.append(
            NormalizedShamelaRecord(
                original_arabic_text=main_text,
                normalized_search_text=normalize_arabic_search_text(main_text),
                footnotes_text=footnotes_text,
                indonesian_translation=None,
                book_title_arabic=str(book_title) if book_title else None,
                author_name=str(author_name) if author_name else None,
                edition_identifier=str(edition_identifier) if edition_identifier else None,
                publisher=str(publisher) if publisher else None,
                volume_number=parsed_vol,
                printed_page_label=parsed_page,
                external_book_id=book_id,
                external_page_id=page_id,
                source_url=parsed_url,
                citation_markdown=citation_md,
                content_hash=content_hash,
                dedup_key=dedup_key,
                mcp_tool_name=mcp_tool_name,
                retrieved_at=timestamp,
                raw_payload=item if include_raw_payload else None,
            )
        )

    return normalized_records
