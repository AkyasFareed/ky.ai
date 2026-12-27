"""Pydantic schemas for Shamela MCP admin search, staging, curation, and import."""

import uuid
from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.integrations.shamela.schemas import DiscoveredToolInfo, NormalizedShamelaRecord
from app.models.enums import (
    LicenseStatus,
    LocatorType,
    Madhhab,
    SourceType,
    StagingStatus,
)


class ShamelaToolsResponse(BaseModel):
    """Response for dynamic Shamela MCP tool discovery."""

    endpoint: str
    tools: list[DiscoveredToolInfo]


class ShamelaSearchRequest(BaseModel):
    """Admin request to search Maktabah al-Shamela via MCP (read-only)."""

    keywords: list[str] = Field(..., min_length=1, max_length=8)
    book_queries: list[str] | None = Field(default=None, max_length=5)
    author_queries: list[str] | None = Field(default=None, max_length=5)
    difficulty: Literal["easy", "medium", "hard"] = "easy"
    field: Literal["body", "footnotes"] | None = None
    stage_results: bool = Field(
        default=False,
        description="If true, persist normalized results into ingestion_staging_records as pending.",
    )
    store_raw_payload: bool = Field(
        default=False,
        description="Store raw MCP payload in staging only when permitted by licensing rules.",
    )


class ShamelaSearchResponse(BaseModel):
    """Admin search response with normalized records and optional staging summary."""

    discovered_tool: str
    results_count: int
    staged_new_count: int = 0
    staged_duplicate_count: int = 0
    records: list[NormalizedShamelaRecord]
    staged_record_ids: list[uuid.UUID] = Field(default_factory=list)


class ShamelaOpenPageRequest(BaseModel):
    """Admin request to open a specific Shamela book page (read-only) with optional staging."""

    book_id: int = Field(..., ge=1)
    page_id: int = Field(..., ge=1)
    field: Literal["body", "footnotes"] = "body"
    stage_results: bool = Field(
        default=False,
        description="If true, persist normalized page into ingestion_staging_records as pending.",
    )
    store_raw_payload: bool = Field(
        default=False,
        description="Store raw MCP payload in staging only when permitted by licensing rules.",
    )


class EmbeddingSyncRequest(BaseModel):
    """Admin request to generate/refresh semantic embeddings for verified public passages."""

    passage_ids: list[uuid.UUID] | None = None
    force: bool = False
    limit: int = Field(default=50, ge=1, le=200)


class EmbeddingSyncResponse(BaseModel):
    """Summary of batch semantic embedding synchronization."""

    model_name: str
    model_version: str
    dimensions: int
    updated_count: int
    skipped_count: int
    failed_count: int


class StagingRecordCreate(BaseModel):
    """Admin payload to manually stage a book or non-book knowledge candidate."""

    provider: str = Field(default="manual_curation", min_length=2, max_length=64)
    source_type: SourceType
    original_arabic_text: str = Field(..., min_length=1)
    footnotes_text: str | None = None
    indonesian_translation: str | None = None

    book_title_arabic: str | None = Field(default=None, max_length=500)
    book_title_latin: str | None = Field(default=None, max_length=500)
    author_name: str | None = Field(default=None, max_length=255)
    edition_identifier: str | None = Field(default=None, max_length=128)
    publisher: str | None = Field(default=None, max_length=255)
    publication_year: int | None = Field(default=None, ge=1, le=3000)
    volume_number: int | None = Field(default=None, ge=1)
    printed_page_label: str | None = Field(default=None, max_length=64)
    page_numbers: list[int] | None = None

    document_storage_uri: str | None = None
    document_mime_type: str | None = Field(default=None, max_length=100)
    document_checksum_sha256: str | None = Field(default=None, pattern=r"^[a-fA-F0-9]{64}$")
    locator_type: LocatorType | None = None
    locator_value: str | None = Field(default=None, max_length=255)
    madhhab: Madhhab | None = None

    external_source_url: str | None = None
    external_reference_id: str | None = Field(default=None, max_length=128)
    license_status: LicenseStatus = LicenseStatus.PENDING
    license_evidence: str | None = None
    metadata_only: bool = False

    @field_validator("original_arabic_text")
    @classmethod
    def validate_arabic_non_blank(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("original_arabic_text must not be blank.")
        return value

    @field_validator("page_numbers")
    @classmethod
    def validate_page_numbers(cls, value: list[int] | None) -> list[int] | None:
        if value is None:
            return None
        if not value or any(p < 1 for p in value):
            raise ValueError("page_numbers must contain positive page integers.")
        if len(set(value)) != len(value):
            raise ValueError("page_numbers must not contain duplicates.")
        return value


class StagingValidationUpdate(BaseModel):
    """Partial update for distinct curation verification flags, licensing, and metadata.

    Notice: `original_arabic_text` is intentionally excluded and extra fields are
    forbidden so normalization or metadata edits can never silently overwrite
    exact source text.
    """

    model_config = ConfigDict(extra="forbid")

    source_metadata_verified: bool | None = None
    text_transcription_verified: bool | None = None
    translation_verified: bool | None = None
    scholarly_attribution_verified: bool | None = None

    license_status: LicenseStatus | None = None
    license_evidence: str | None = None
    metadata_only: bool | None = None

    indonesian_translation: str | None = None
    book_title_arabic: str | None = Field(default=None, max_length=500)
    book_title_latin: str | None = Field(default=None, max_length=500)
    author_name: str | None = Field(default=None, max_length=255)
    edition_identifier: str | None = Field(default=None, max_length=128)
    publisher: str | None = Field(default=None, max_length=255)
    publication_year: int | None = Field(default=None, ge=1, le=3000)
    volume_number: int | None = Field(default=None, ge=1)
    printed_page_label: str | None = Field(default=None, max_length=64)
    page_numbers: list[int] | None = None
    locator_type: LocatorType | None = None
    locator_value: str | None = Field(default=None, max_length=255)
    madhhab: Madhhab | None = None


class StagingDecisionRequest(BaseModel):
    """Explicit curator/reviewer approval or rejection transition."""

    decision: StagingStatus
    notes: str | None = Field(default=None, max_length=2000)


class StagingRecordRead(BaseModel):
    """Administrative representation of an ingestion staging record."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    provider: str
    source_type: SourceType
    staging_status: StagingStatus

    source_metadata_verified: bool
    text_transcription_verified: bool
    translation_verified: bool
    scholarly_attribution_verified: bool
    source_metadata_verified_by: str | None = None
    text_transcription_verified_by: str | None = None
    translation_verified_by: str | None = None
    scholarly_attribution_verified_by: str | None = None
    approved_by: str | None = None

    license_status: LicenseStatus
    license_evidence: str | None
    metadata_only: bool

    original_arabic_text: str
    normalized_search_text: str
    footnotes_text: str | None
    indonesian_translation: str | None

    book_title_arabic: str | None
    book_title_latin: str | None
    author_name: str | None
    edition_identifier: str | None
    publisher: str | None
    publication_year: int | None
    volume_number: int | None
    printed_page_label: str | None
    page_numbers_json: list[int] | None

    document_storage_uri: str | None
    document_mime_type: str | None
    document_checksum_sha256: str | None
    locator_type: LocatorType | None
    locator_value: str | None
    madhhab: Madhhab | None

    external_source_url: str | None
    external_reference_id: str | None
    mcp_tool_name: str | None
    retrieved_at: datetime | None
    content_hash: str
    dedup_key: str
    validation_errors_json: list[str] | None
    correction_notes: str | None = None
    last_error: str | None
    retry_count: int
    imported_passage_id: uuid.UUID | None
    imported_at: datetime | None
    created_at: datetime
    updated_at: datetime


class StagingRecordListResponse(BaseModel):
    """Paginated list of staging records."""

    items: list[StagingRecordRead]
    total: int
    limit: int
    offset: int


class ImportResultResponse(BaseModel):
    """Structured result from controlled knowledge base import."""

    staging_record_id: uuid.UUID
    source_id: uuid.UUID
    book_id: uuid.UUID | None = None
    edition_id: uuid.UUID | None = None
    volume_id: uuid.UUID | None = None
    page_ids: list[uuid.UUID] = Field(default_factory=list)
    document_id: uuid.UUID | None = None
    passage_id: uuid.UUID
    metadata_only: bool = False
    audit_event_type: str = "ingestion.imported"
    details: dict[str, Any] = Field(default_factory=dict)


class AuditEventRead(BaseModel):
    """Chronological immutable audit event entry for reviewer traceability."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    event_type: str
    actor_type: str
    actor_id: str | None = None
    resource_type: str | None = None
    resource_id: str | None = None
    request_id: str | None = None
    payload: dict[str, Any] | None = None
    created_at: datetime


class StagingAuditHistoryResponse(BaseModel):
    """Chronological audit trail for a staging record and its imported passage."""

    staging_record_id: uuid.UUID
    imported_passage_id: uuid.UUID | None = None
    items: list[AuditEventRead] = Field(default_factory=list)
