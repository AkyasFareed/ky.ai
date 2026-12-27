"""Ingestion staging ORM model separated from published knowledge base tables."""

import uuid
from datetime import datetime

from sqlalchemy import (
    JSON,
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy.types import Uuid

from app.db.base import Base, TimestampMixin, UUIDPrimaryKeyMixin
from app.models.enums import (
    LicenseStatus,
    LocatorType,
    Madhhab,
    SourceType,
    StagingStatus,
    sql_enum_values,
)


class IngestionStagingRecord(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Staged external or curated candidate record awaiting verification and licensing approval.

    Records in this table are strictly separated from published sources, books,
    and passages and must never be exposed through public APIs.
    """

    __tablename__ = "ingestion_staging_records"
    __table_args__ = (
        UniqueConstraint("dedup_key", name="uq_ingestion_staging_dedup_key"),
        CheckConstraint(
            f"source_type IN ({sql_enum_values(SourceType)})",
            name="source_type_valid",
        ),
        CheckConstraint(
            f"staging_status IN ({sql_enum_values(StagingStatus)})",
            name="staging_status_valid",
        ),
        CheckConstraint(
            f"license_status IN ({sql_enum_values(LicenseStatus)})",
            name="license_status_valid",
        ),
        CheckConstraint(
            f"madhhab IS NULL OR madhhab IN ({sql_enum_values(Madhhab)})",
            name="madhhab_valid",
        ),
        CheckConstraint(
            f"locator_type IS NULL OR locator_type IN ({sql_enum_values(LocatorType)})",
            name="locator_type_valid",
        ),
        CheckConstraint("length(trim(original_arabic_text)) > 0", name="arabic_text_non_empty"),
        CheckConstraint("retry_count >= 0", name="retry_count_non_negative"),
        CheckConstraint(
            "volume_number IS NULL OR volume_number >= 1",
            name="volume_number_positive",
        ),
        CheckConstraint(
            "publication_year IS NULL OR (publication_year >= 1 AND publication_year <= 3000)",
            name="publication_year_range",
        ),
        Index("ix_ingestion_staging_status_license", "staging_status", "license_status"),
    )

    provider: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    source_type: Mapped[str] = mapped_column(String(50), nullable=False, index=True)
    staging_status: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        default=StagingStatus.PENDING.value,
        index=True,
    )

    # Distinct, non-interchangeable curation verification flags
    source_metadata_verified: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    text_transcription_verified: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=False,
    )
    translation_verified: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    scholarly_attribution_verified: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=False,
    )

    # Accountability: which actor set each gate (actor_id, e.g. "reviewer:<uuid>").
    # Enforces the four-eyes rule: transcription and scholarly attribution must be
    # verified by different people, and the approver must differ from the transcriber.
    source_metadata_verified_by: Mapped[str | None] = mapped_column(String(255), nullable=True)
    text_transcription_verified_by: Mapped[str | None] = mapped_column(
        String(255), nullable=True
    )
    translation_verified_by: Mapped[str | None] = mapped_column(String(255), nullable=True)
    scholarly_attribution_verified_by: Mapped[str | None] = mapped_column(
        String(255), nullable=True
    )
    approved_by: Mapped[str | None] = mapped_column(String(255), nullable=True)

    # Explicit licensing governance (defaults to pending; never assumed redistributable)
    license_status: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        default=LicenseStatus.PENDING.value,
        index=True,
    )
    license_evidence: Mapped[str | None] = mapped_column(Text, nullable=True)
    metadata_only: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)

    # Three separate text representations (original Arabic is never overwritten)
    original_arabic_text: Mapped[str] = mapped_column(Text, nullable=False)
    normalized_search_text: Mapped[str] = mapped_column(Text, nullable=False)
    footnotes_text: Mapped[str | None] = mapped_column(Text, nullable=True)
    indonesian_translation: Mapped[str | None] = mapped_column(Text, nullable=True)

    # Bibliographic metadata (nullable; never fabricated when missing)
    book_title_arabic: Mapped[str | None] = mapped_column(String(500), nullable=True)
    book_title_latin: Mapped[str | None] = mapped_column(String(500), nullable=True)
    author_name: Mapped[str | None] = mapped_column(String(255), nullable=True)
    edition_identifier: Mapped[str | None] = mapped_column(String(128), nullable=True)
    publisher: Mapped[str | None] = mapped_column(String(255), nullable=True)
    publication_year: Mapped[int | None] = mapped_column(Integer, nullable=True)
    volume_number: Mapped[int | None] = mapped_column(Integer, nullable=True)
    printed_page_label: Mapped[str | None] = mapped_column(String(64), nullable=True)
    page_numbers_json: Mapped[list[int] | None] = mapped_column(JSON, nullable=True)

    # Non-book / digital document locator metadata
    document_storage_uri: Mapped[str | None] = mapped_column(Text, nullable=True)
    document_mime_type: Mapped[str | None] = mapped_column(String(100), nullable=True)
    document_checksum_sha256: Mapped[str | None] = mapped_column(String(64), nullable=True)
    locator_type: Mapped[str | None] = mapped_column(String(32), nullable=True)
    locator_value: Mapped[str | None] = mapped_column(String(255), nullable=True)
    madhhab: Mapped[str | None] = mapped_column(String(32), nullable=True, index=True)

    # Provenance, deduplication, error/retry tracking
    external_source_url: Mapped[str | None] = mapped_column(Text, nullable=True)
    external_reference_id: Mapped[str | None] = mapped_column(String(128), nullable=True)
    mcp_tool_name: Mapped[str | None] = mapped_column(String(128), nullable=True)
    retrieved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    content_hash: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    dedup_key: Mapped[str] = mapped_column(String(128), nullable=False)
    raw_payload_json: Mapped[dict[str, object] | None] = mapped_column(JSON, nullable=True)

    validation_errors_json: Mapped[list[str] | None] = mapped_column(JSON, nullable=True)
    correction_notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    last_error: Mapped[str | None] = mapped_column(Text, nullable=True)
    retry_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)

    # Controlled import linkage (prevents duplicate imports)
    imported_passage_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("passages.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    imported_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
