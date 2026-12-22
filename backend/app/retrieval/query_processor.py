"""Query validation, language detection, and dual-mode (exact vs normalized) processing."""

import re
from dataclasses import dataclass
from typing import Literal

from app.retrieval.normalization import (
    normalize_arabic_exact,
    normalize_arabic_search_text,
    normalize_indonesian_search_text,
)

QueryLanguage = Literal["ar", "id", "mixed"]

_ARABIC_CHAR_RE = re.compile(r"[\u0600-\u06FF\u0750-\u077F\u08A0-\u08FF]")
_LATIN_CHAR_RE = re.compile(r"[A-Za-z]")
_QUOTED_PHRASE_RE = re.compile(r'^\s*["«“](.+?)["»”]\s*$')


@dataclass(frozen=True)
class ProcessedQuery:
    """Structured query representation separating exact and normalized forms."""

    raw_query: str
    unquoted_query: str
    language: QueryLanguage
    is_exact_phrase: bool
    exact_arabic: str | None
    normalized_arabic: str | None
    normalized_indonesian: str | None


def detect_query_language(text: str) -> QueryLanguage:
    """Detect whether a query is predominantly Arabic, Indonesian/Latin, or mixed."""
    ar_count = len(_ARABIC_CHAR_RE.findall(text))
    lat_count = len(_LATIN_CHAR_RE.findall(text))

    if ar_count > 0 and lat_count == 0:
        return "ar"
    if lat_count > 0 and ar_count == 0:
        return "id"
    if ar_count > 0 and lat_count > 0:
        # Mixed Arabic + Indonesian query
        return "mixed"
    return "id"


def process_query(raw_query: str) -> ProcessedQuery:
    """Validate and process a user query without mutating its original representation."""
    if not isinstance(raw_query, str) or not raw_query.strip():
        raise ValueError("Search query must not be empty.")

    cleaned = raw_query.strip()
    quote_match = _QUOTED_PHRASE_RE.match(cleaned)
    is_exact_phrase = quote_match is not None
    unquoted = quote_match.group(1).strip() if quote_match else cleaned
    if not unquoted:
        raise ValueError("Search query must contain non-whitespace characters.")

    language = detect_query_language(unquoted)
    has_arabic = language in ("ar", "mixed")
    has_latin = language in ("id", "mixed")

    return ProcessedQuery(
        raw_query=cleaned,
        unquoted_query=unquoted,
        language=language,
        is_exact_phrase=is_exact_phrase,
        exact_arabic=normalize_arabic_exact(unquoted) if has_arabic else None,
        normalized_arabic=normalize_arabic_search_text(unquoted) if has_arabic else None,
        normalized_indonesian=normalize_indonesian_search_text(unquoted) if has_latin else None,
    )
