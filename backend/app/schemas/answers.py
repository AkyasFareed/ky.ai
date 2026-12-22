"""Public-safe Pydantic schemas for POST /api/v1/answers/ask."""

import uuid
from typing import Literal

from pydantic import BaseModel, Field, field_validator

AnswerMadhhabParam = Literal["shafii", "hanafi", "maliki", "hanbali", "all"]
AnswerLanguagePref = Literal["auto", "id", "ar"]
AnswerStatusType = Literal["answered", "abstained", "low_confidence"]
ConfidenceLevelType = Literal["high", "medium", "low", "none"]
DetectedLanguageType = Literal["ar", "id", "mixed"]


class AnswerAskRequest(BaseModel):
    """Public grounded fiqh Q&A request."""

    question: str = Field(..., min_length=1, max_length=1500)
    madhhab: AnswerMadhhabParam | None = None
    include_all_madhhabs: bool = False
    language_preference: AnswerLanguagePref = "auto"
    max_sources: int = Field(default=5, ge=1, le=10)
    use_semantic: bool = True

    @field_validator("question")
    @classmethod
    def validate_question_not_blank(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Question must not be empty or whitespace-only.")
        return cleaned


class VerifiedClaimRead(BaseModel):
    """Single claim verified against retrieved eligible passage IDs."""

    statement: str
    cited_passage_ids: list[uuid.UUID] = Field(default_factory=list)
    madhhab: str | None = None
    verified: bool


class AnswerCitationRead(BaseModel):
    """100% database-sourced citation card linked to Living References.

    Never populated from LLM-generated bibliographic strings or Arabic quotes.
    """

    passage_id: uuid.UUID
    original_arabic_text: str
    indonesian_translation: str | None = None
    translation_verified: bool = False
    madhhab: str | None = None
    source_name: str | None = None
    book_title_arabic: str | None = None
    book_title_latin: str | None = None
    edition_identifier: str | None = None
    volume_number: int | None = None
    printed_page_labels: list[str] = Field(default_factory=list)
    locator_value: str | None = None
    living_reference_path: str


class AnswerAskResponse(BaseModel):
    """Grounded AI answer response with citation integrity, ikhtilaf, and safety metadata."""

    question: str
    detected_language: DetectedLanguageType
    madhhab_filter: str | None = None
    include_all_madhhabs: bool
    status: AnswerStatusType
    confidence_level: ConfidenceLevelType
    answer_indonesian: str | None = None
    answer_arabic: str | None = None
    claims: list[VerifiedClaimRead] = Field(default_factory=list)
    citations: list[AnswerCitationRead] = Field(default_factory=list)
    ikhtilaf_detected: bool = False
    madhhabs_represented: list[str] = Field(default_factory=list)
    citation_coverage: float = 0.0
    requires_scholar_escalation: bool = False
    escalation_notice: str | None = None
    disclaimer: str
    abstention_reason: str | None = None
    stage_timings_ms: dict[str, float] = Field(default_factory=dict)
