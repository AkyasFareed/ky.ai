"""Public-safe Pydantic schemas for POST /api/v1/retrieval/search."""

import re
import uuid
from typing import Literal

from pydantic import BaseModel, Field, field_validator

from app.schemas.reference import BibliographicMetadataRead, VerificationBreakdown

RetrievalMadhhabParam = Literal["shafii", "hanafi", "maliki", "hanbali", "all"]
LanguagePreferenceParam = Literal["auto", "ar", "id"]
DetectedLanguageType = Literal["ar", "id", "mixed"]
EvidenceStatusType = Literal["sufficient", "low_confidence", "insufficient_evidence"]

_QUOTED_PHRASE_RE = re.compile(r'^\s*["«“](.+?)["»”]\s*$')


class RetrievalSearchRequest(BaseModel):
    """Public hybrid retrieval search request."""

    query: str = Field(..., min_length=1, max_length=1000)
    madhhab: RetrievalMadhhabParam | None = None
    include_all_madhhabs: bool = False
    language_preference: LanguagePreferenceParam = "auto"
    limit: int = Field(default=10, ge=1, le=50)
    offset: int = Field(default=0, ge=0)
    use_semantic: bool = True

    @field_validator("query")
    @classmethod
    def validate_query_not_blank(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Search query must not be empty or whitespace-only.")
        match = _QUOTED_PHRASE_RE.match(cleaned)
        if match is not None and not match.group(1).strip():
            raise ValueError("Quoted search query must not be empty.")
        if cleaned in {'""', "«»", "“”"}:
            raise ValueError("Quoted search query must not be empty.")
        return cleaned


class RetrievalQueryMetadata(BaseModel):
    """Normalized metadata about how the query was interpreted."""

    raw_query: str
    detected_language: DetectedLanguageType
    is_exact_phrase: bool
    language_preference: LanguagePreferenceParam = "auto"


class RetrievalEvidenceItemRead(BaseModel):
    """Public-safe ranked evidence item linked to Living References.

    Never exposes admin notes, internal storage URIs, staging records,
    or unverified Indonesian translations.
    """

    passage_id: uuid.UUID
    final_score: float
    rrf_score: float
    lexical_score: float | None = None
    lexical_rank: int | None = None
    semantic_similarity: float | None = None
    semantic_rank: int | None = None
    retrieval_methods: list[str] = Field(default_factory=list)
    lexical_match_types: list[str] = Field(default_factory=list)
    rerank_signals: dict[str, float] = Field(default_factory=dict)

    original_arabic_text: str
    indonesian_translation: str | None = None
    verification: VerificationBreakdown
    madhhab: str | None = None

    bibliographic: BibliographicMetadataRead
    source_id: uuid.UUID
    source_name: str | None = None
    source_type: str | None = None
    book_id: uuid.UUID | None = None
    book_title_arabic: str | None = None
    book_title_latin: str | None = None
    edition_id: uuid.UUID | None = None
    edition_identifier: str | None = None
    volume_number: int | None = None
    chapter_id: uuid.UUID | None = None
    printed_page_labels: list[str] = Field(default_factory=list)
    page_ids: list[uuid.UUID] = Field(default_factory=list)
    locator_type: str | None = None
    locator_value: str | None = None
    previous_passage_id: uuid.UUID | None = None
    next_passage_id: uuid.UUID | None = None
    living_reference_path: str
    # "scholar_reviewed" | "auto_checked" ("dicek otomatis, belum diperiksa ulama") | "unreviewed"
    review_level: str | None = None
    risk_level: str | None = None


class RetrievalSearchResponse(BaseModel):
    """Public hybrid retrieval response with explainability and abstention status."""

    query: RetrievalQueryMetadata
    madhhab_filter: str | None = None
    include_all_madhhabs: bool
    evidence_status: EvidenceStatusType
    config_version: str
    total_returned: int
    results: list[RetrievalEvidenceItemRead] = Field(default_factory=list)
    stage_timings_ms: dict[str, float] = Field(default_factory=dict)
    no_evidence_message: str | None = None
