"""Durable, serverless-safe knowledge acquisition tables (migration 20261227_0011).

Nothing here is public. These tables drive the bounded acquisition runs (jobs with
leases and exponential backoff), the global emergency stop, per-connector daily
budgets, the discovered-book registry carrying book-level licence decisions, the
subject taxonomy, and the per-record automated check report.
"""

import uuid
from datetime import date, datetime

from sqlalchemy import (
    JSON,
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    false,
    true,
)
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy.types import Uuid

from app.db.base import Base, TimestampMixin, UUIDPrimaryKeyMixin

JOB_STATUSES = ("queued", "running", "succeeded", "failed", "skipped")
BOOK_LICENSE_STATUSES = ("pending", "approved", "restricted", "rejected")


def _in(values: tuple[str, ...]) -> str:
    return ", ".join(f"'{v}'" for v in values)


class AcquisitionControl(TimestampMixin, Base):
    """Single-row (id = 1) global emergency stop and run bookkeeping."""

    __tablename__ = "acquisition_control"
    __table_args__ = (CheckConstraint("id = 1", name="single_row"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, default=1)
    paused: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default=false())
    paused_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    paused_by: Mapped[str | None] = mapped_column(String(255), nullable=True)
    paused_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_run_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_run_summary: Mapped[dict[str, object] | None] = mapped_column(JSON, nullable=True)


class AcquisitionSubject(TimestampMixin, Base):
    """Subject taxonomy row, seeded from ``app.acquisition.subjects``."""

    __tablename__ = "acquisition_subjects"

    key: Mapped[str] = mapped_column(String(64), primary_key=True)
    label_id: Mapped[str] = mapped_column(String(255), nullable=False)
    label_ar: Mapped[str | None] = mapped_column(String(255), nullable=True)
    keywords_ar: Mapped[list[str]] = mapped_column(JSON, nullable=False)
    keywords_id: Mapped[list[str] | None] = mapped_column(JSON, nullable=True)
    risk_level: Mapped[str] = mapped_column(String(16), nullable=False, default="normal", server_default="normal")
    priority: Mapped[int] = mapped_column(Integer, nullable=False, default=100, server_default="100")
    enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True, server_default=true())
    last_discovered_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class AcquisitionBook(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """A book discovered through a connector, with its book-level licence decision.

    Title/author/death year are stored exactly as supplied by the connector; a
    field the source did not supply stays NULL (never inferred by an LLM).
    """

    __tablename__ = "acquisition_books"
    __table_args__ = (
        UniqueConstraint("connector", "external_book_id", name="uq_acquisition_books_connector_external"),
        CheckConstraint(f"license_status IN ({_in(BOOK_LICENSE_STATUSES)})", name="license_status_valid"),
        Index("ix_acquisition_books_license_status", "license_status"),
    )

    connector: Mapped[str] = mapped_column(String(64), nullable=False)
    external_book_id: Mapped[str] = mapped_column(String(128), nullable=False)
    title: Mapped[str | None] = mapped_column(String(500), nullable=True)
    author_name: Mapped[str | None] = mapped_column(String(255), nullable=True)
    author_death_year_hijri: Mapped[int | None] = mapped_column(Integer, nullable=True)
    death_year_source: Mapped[str | None] = mapped_column(Text, nullable=True)
    # Upper bound attested by the source catalog (e.g. Shamela's date_to filter), not an exact year.
    author_death_year_upper_bound_hijri: Mapped[int | None] = mapped_column(Integer, nullable=True)
    madhhab: Mapped[str | None] = mapped_column(String(32), nullable=True)
    category: Mapped[str | None] = mapped_column(String(255), nullable=True)
    license_status: Mapped[str] = mapped_column(String(32), nullable=False, default="pending", server_default="pending")
    license_evidence: Mapped[str | None] = mapped_column(Text, nullable=True)
    license_decided_by: Mapped[str | None] = mapped_column(String(255), nullable=True)
    license_decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="discovered", server_default="discovered")
    metadata_json: Mapped[dict[str, object] | None] = mapped_column(JSON, nullable=True)
    last_acquired_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class AcquisitionJob(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Durable job with lease (locked_until), exponential backoff and idempotency key."""

    __tablename__ = "acquisition_jobs"
    __table_args__ = (
        UniqueConstraint("idempotency_key", name="uq_acquisition_jobs_idempotency_key"),
        CheckConstraint(f"status IN ({_in(JOB_STATUSES)})", name="status_valid"),
        CheckConstraint("attempts >= 0", name="attempts_non_negative"),
        Index("ix_acquisition_jobs_claim", "status", "next_attempt_at", "priority"),
        Index("ix_acquisition_jobs_subject_key", "subject_key"),
    )

    job_type: Mapped[str] = mapped_column(String(64), nullable=False)
    connector: Mapped[str] = mapped_column(String(64), nullable=False)
    subject_key: Mapped[str | None] = mapped_column(String(64), nullable=True)
    external_id: Mapped[str | None] = mapped_column(String(255), nullable=True)
    payload: Mapped[dict[str, object] | None] = mapped_column(JSON, nullable=True)
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="queued", server_default="queued")
    priority: Mapped[int] = mapped_column(Integer, nullable=False, default=100, server_default="100")
    attempts: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    max_attempts: Mapped[int] = mapped_column(Integer, nullable=False, default=5, server_default="5")
    next_attempt_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    locked_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    locked_by: Mapped[str | None] = mapped_column(String(128), nullable=True)
    last_error: Mapped[str | None] = mapped_column(Text, nullable=True)
    result: Mapped[dict[str, object] | None] = mapped_column(JSON, nullable=True)
    idempotency_key: Mapped[str] = mapped_column(String(255), nullable=False)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class AcquisitionBudget(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Daily per-connector quota counter (kind: 'mcp_calls' | 'embeddings')."""

    __tablename__ = "acquisition_budgets"
    __table_args__ = (
        UniqueConstraint("connector", "kind", "day", name="uq_acquisition_budgets_connector_kind_day"),
        CheckConstraint("used >= 0", name="used_non_negative"),
    )

    connector: Mapped[str] = mapped_column(String(64), nullable=False)
    kind: Mapped[str] = mapped_column(String(32), nullable=False)
    day: Mapped[date] = mapped_column(Date, nullable=False)
    daily_limit: Mapped[int] = mapped_column(Integer, nullable=False)
    used: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")


class AcquisitionRecordCheck(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Independent automated checks recorded per staged record, with plain-language reasons.

    outcome: 'quarantined' | 'awaiting_license' | 'license_restricted' | 'imported'
    """

    __tablename__ = "acquisition_record_checks"
    __table_args__ = (
        UniqueConstraint("staging_record_id", name="uq_acquisition_record_checks_staging_record_id"),
        Index("ix_acquisition_record_checks_outcome", "outcome"),
        Index("ix_acquisition_record_checks_book_id", "book_id"),
        Index("ix_acquisition_record_checks_subject_key", "subject_key"),
    )

    staging_record_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("ingestion_staging_records.id", ondelete="CASCADE"),
        nullable=False,
    )
    book_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("acquisition_books.id", ondelete="SET NULL"), nullable=True
    )
    connector: Mapped[str] = mapped_column(String(64), nullable=False)
    subject_key: Mapped[str | None] = mapped_column(String(64), nullable=True)
    external_id: Mapped[str | None] = mapped_column(String(255), nullable=True)
    checks: Mapped[dict[str, object]] = mapped_column(JSON, nullable=False)
    reasons: Mapped[list[str]] = mapped_column(JSON, nullable=False)
    integrity_passed: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default=false())
    risk_level: Mapped[str] = mapped_column(String(16), nullable=False, default="normal", server_default="normal")
    outcome: Mapped[str] = mapped_column(String(32), nullable=False)
    passage_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("passages.id", ondelete="SET NULL"), nullable=True
    )
    embedded: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default=false())
