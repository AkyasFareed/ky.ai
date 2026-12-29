"""Public-safe Pydantic schemas for POST /api/v1/answers/ask."""

import uuid
from typing import Literal

from pydantic import BaseModel, Field, field_validator

AnswerMadhhabParam = Literal["shafii", "hanafi", "maliki", "hanbali", "all"]
AnswerLanguagePref = Literal["auto", "id", "ar"]
AnswerStatusType = Literal["answered", "abstained", "low_confidence"]
ConfidenceLevelType = Literal["high", "medium", "low", "none"]
DetectedLanguageType = Literal["ar", "id", "mixed"]
AnswerModeType = Literal["general_explanation", "evidence_grounded", "abstained"]
QuestionTypeLiteral = Literal["general_concept", "ruling", "high_stakes", "out_of_scope"]
EvidenceLevelType = Literal[
    "kitab_diperiksa_ulama", "kitab_cek_otomatis", "penjelasan_umum", "tidak_ada_rujukan"
]
ReviewLevelType = Literal["scholar_reviewed", "auto_checked"]

MAX_HISTORY_TURNS = 10
MAX_HISTORY_TURN_CHARS = 2000


class ConversationTurn(BaseModel):
    """One prior conversation turn. Treated strictly as untrusted data by the LLM layer."""

    role: Literal["user", "assistant"]
    content: str = Field(..., min_length=1, max_length=MAX_HISTORY_TURN_CHARS)


class AnswerAskRequest(BaseModel):
    """Public grounded fiqh Q&A request."""

    question: str = Field(..., min_length=1, max_length=1500)
    madhhab: AnswerMadhhabParam | None = None
    include_all_madhhabs: bool = False
    language_preference: AnswerLanguagePref = "auto"
    max_sources: int = Field(default=5, ge=1, le=10)
    use_semantic: bool = True
    history: list[ConversationTurn] = Field(default_factory=list, max_length=MAX_HISTORY_TURNS)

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
    review_level: ReviewLevelType = "auto_checked"
    review_label: str | None = None
    source_type: str = "other_approved"
    authority_type: str | None = None
    authority_label: str | None = None


class EvidenceLabelRead(BaseModel):
    """Short UI label describing what kind of evidence backs the answer."""

    level: EvidenceLevelType
    text: str


class ModelInfoRead(BaseModel):
    """Traceability card: which model + prompt version produced this answer."""

    answer_model: str
    prompt_version: str
    cached: bool = False
    classifier_model: str | None = None
    classification_source: Literal["model", "keyword"] | None = None


class RelatedDiscussionRead(BaseModel):
    """Pointer to a related external discussion (e.g. PISS-KTB bahtsul masail Q&A).

    Pointer only: title, link and the names of kitab it cites. The discussion text is
    not stored, quoted or summarised; readers open the original site.
    """

    source: Literal["piss_ktb"] = "piss_ktb"
    title: str
    url: str
    published_at: str | None = None
    labels: list[str] = Field(default_factory=list)
    cited_kitab: list[str] = Field(default_factory=list)


class LiveLookupRead(BaseModel):
    """What the question-time source lookup did (transparency for users and reviewers)."""

    shamela_searched: bool = False
    shamela_pages_found: int = 0
    shamela_pages_added: int = 0
    shamela_status: str = "skipped"
    piss_ktb_status: str = "none"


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
    answer_mode: AnswerModeType = "abstained"
    question_type: QuestionTypeLiteral = "ruling"
    evidence_label: EvidenceLabelRead | None = None
    general_context: str | None = None
    standalone_question: str | None = None
    model_info: ModelInfoRead | None = None
    citations_by_madhhab: dict[str, list[uuid.UUID]] = Field(default_factory=dict)
    related_discussions: list[RelatedDiscussionRead] = Field(default_factory=list)
    live_lookup: LiveLookupRead | None = None
