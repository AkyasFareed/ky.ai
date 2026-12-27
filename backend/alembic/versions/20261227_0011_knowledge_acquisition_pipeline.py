"""Autonomous knowledge acquisition pipeline and risk-based automated curation.

Adds durable, serverless-safe acquisition tables (jobs with leases and backoff,
a single-row emergency-stop control table, daily per-connector budgets, a
discovered-book registry carrying book-level licence decisions, a subject
taxonomy, per-record automated check reports) and passage review columns:

- ``passages.review_level``: ``unreviewed`` | ``auto_checked`` | ``scholar_reviewed``
- ``passages.auto_checks_passed`` / ``auto_check_report`` / ``risk_level``

Existing passages whose human transcription AND scholarly-attribution flags are
both set are migrated to ``review_level='scholar_reviewed'``.

Revision ID: 20261227_0011
Revises: 20261227_0010
Create Date: 2026-12-27 12:00:00+00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "20261227_0011"
down_revision: str | None = "20261227_0010"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_REVIEW_LEVELS = "'unreviewed', 'auto_checked', 'scholar_reviewed'"
_JOB_STATUSES = "'queued', 'running', 'succeeded', 'failed', 'skipped'"
_BOOK_LICENSE = "'pending', 'approved', 'restricted', 'rejected'"


def _timestamps() -> list[sa.Column]:
    return [
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
    ]


def upgrade() -> None:
    # --- Passage review columns -------------------------------------------------
    with op.batch_alter_table("passages") as batch_op:
        batch_op.add_column(
            sa.Column(
                "review_level",
                sa.String(length=32),
                nullable=False,
                server_default="unreviewed",
            )
        )
        batch_op.add_column(
            sa.Column(
                "auto_checks_passed", sa.Boolean(), nullable=False, server_default=sa.false()
            )
        )
        batch_op.add_column(sa.Column("auto_check_report", sa.JSON(), nullable=True))
        batch_op.add_column(sa.Column("risk_level", sa.String(length=16), nullable=True))
        batch_op.create_check_constraint(
            "review_level_valid", f"review_level IN ({_REVIEW_LEVELS})"
        )
        batch_op.create_index("ix_passages_review_level", ["review_level"])

    op.execute(
        "UPDATE passages SET review_level = 'scholar_reviewed' "
        "WHERE text_transcription_verified = true AND scholarly_attribution_verified = true"
    )

    # --- Global emergency stop (single row, id = 1) ------------------------------
    op.create_table(
        "acquisition_control",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("paused", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("paused_reason", sa.Text(), nullable=True),
        sa.Column("paused_by", sa.String(length=255), nullable=True),
        sa.Column("paused_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_run_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_run_summary", sa.JSON(), nullable=True),
        *_timestamps(),
        sa.CheckConstraint("id = 1", name=op.f("ck_acquisition_control_single_row")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_acquisition_control")),
    )

    # --- Subject taxonomy (seeded from code) ------------------------------------
    op.create_table(
        "acquisition_subjects",
        sa.Column("key", sa.String(length=64), nullable=False),
        sa.Column("label_id", sa.String(length=255), nullable=False),
        sa.Column("label_ar", sa.String(length=255), nullable=True),
        sa.Column("keywords_ar", sa.JSON(), nullable=False),
        sa.Column("keywords_id", sa.JSON(), nullable=True),
        sa.Column("risk_level", sa.String(length=16), nullable=False, server_default="normal"),
        sa.Column("priority", sa.Integer(), nullable=False, server_default="100"),
        sa.Column("enabled", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("last_discovered_at", sa.DateTime(timezone=True), nullable=True),
        *_timestamps(),
        sa.PrimaryKeyConstraint("key", name=op.f("pk_acquisition_subjects")),
    )

    # --- Discovered-book registry with book-level licence decisions -------------
    op.create_table(
        "acquisition_books",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("connector", sa.String(length=64), nullable=False),
        sa.Column("external_book_id", sa.String(length=128), nullable=False),
        sa.Column("title", sa.String(length=500), nullable=True),
        sa.Column("author_name", sa.String(length=255), nullable=True),
        sa.Column("author_death_year_hijri", sa.Integer(), nullable=True),
        sa.Column("death_year_source", sa.Text(), nullable=True),
        sa.Column("author_death_year_upper_bound_hijri", sa.Integer(), nullable=True),
        sa.Column("madhhab", sa.String(length=32), nullable=True),
        sa.Column("category", sa.String(length=255), nullable=True),
        sa.Column("license_status", sa.String(length=32), nullable=False, server_default="pending"),
        sa.Column("license_evidence", sa.Text(), nullable=True),
        sa.Column("license_decided_by", sa.String(length=255), nullable=True),
        sa.Column("license_decided_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("status", sa.String(length=32), nullable=False, server_default="discovered"),
        sa.Column("metadata_json", sa.JSON(), nullable=True),
        sa.Column("last_acquired_at", sa.DateTime(timezone=True), nullable=True),
        *_timestamps(),
        sa.CheckConstraint(
            f"license_status IN ({_BOOK_LICENSE})",
            name=op.f("ck_acquisition_books_license_status_valid"),
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_acquisition_books")),
        sa.UniqueConstraint(
            "connector", "external_book_id", name="uq_acquisition_books_connector_external"
        ),
    )
    op.create_index(
        "ix_acquisition_books_license_status", "acquisition_books", ["license_status"]
    )

    # --- Durable job queue -------------------------------------------------------
    op.create_table(
        "acquisition_jobs",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("job_type", sa.String(length=64), nullable=False),
        sa.Column("connector", sa.String(length=64), nullable=False),
        sa.Column("subject_key", sa.String(length=64), nullable=True),
        sa.Column("external_id", sa.String(length=255), nullable=True),
        sa.Column("payload", sa.JSON(), nullable=True),
        sa.Column("status", sa.String(length=16), nullable=False, server_default="queued"),
        sa.Column("priority", sa.Integer(), nullable=False, server_default="100"),
        sa.Column("attempts", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("max_attempts", sa.Integer(), nullable=False, server_default="5"),
        sa.Column("next_attempt_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("locked_until", sa.DateTime(timezone=True), nullable=True),
        sa.Column("locked_by", sa.String(length=128), nullable=True),
        sa.Column("last_error", sa.Text(), nullable=True),
        sa.Column("result", sa.JSON(), nullable=True),
        sa.Column("idempotency_key", sa.String(length=255), nullable=False),
        sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True),
        *_timestamps(),
        sa.CheckConstraint(
            f"status IN ({_JOB_STATUSES})", name=op.f("ck_acquisition_jobs_status_valid")
        ),
        sa.CheckConstraint("attempts >= 0", name=op.f("ck_acquisition_jobs_attempts_non_negative")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_acquisition_jobs")),
        sa.UniqueConstraint("idempotency_key", name="uq_acquisition_jobs_idempotency_key"),
    )
    op.create_index(
        "ix_acquisition_jobs_claim",
        "acquisition_jobs",
        ["status", "next_attempt_at", "priority"],
    )
    op.create_index("ix_acquisition_jobs_subject_key", "acquisition_jobs", ["subject_key"])

    # --- Daily budgets / quotas per connector -----------------------------------
    op.create_table(
        "acquisition_budgets",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("connector", sa.String(length=64), nullable=False),
        sa.Column("kind", sa.String(length=32), nullable=False),
        sa.Column("day", sa.Date(), nullable=False),
        sa.Column("daily_limit", sa.Integer(), nullable=False),
        sa.Column("used", sa.Integer(), nullable=False, server_default="0"),
        *_timestamps(),
        sa.CheckConstraint("used >= 0", name=op.f("ck_acquisition_budgets_used_non_negative")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_acquisition_budgets")),
        sa.UniqueConstraint(
            "connector", "kind", "day", name="uq_acquisition_budgets_connector_kind_day"
        ),
    )

    # --- Per-record automated curation report -----------------------------------
    op.create_table(
        "acquisition_record_checks",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("staging_record_id", sa.Uuid(), nullable=False),
        sa.Column("book_id", sa.Uuid(), nullable=True),
        sa.Column("connector", sa.String(length=64), nullable=False),
        sa.Column("subject_key", sa.String(length=64), nullable=True),
        sa.Column("external_id", sa.String(length=255), nullable=True),
        sa.Column("checks", sa.JSON(), nullable=False),
        sa.Column("reasons", sa.JSON(), nullable=False),
        sa.Column("integrity_passed", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("risk_level", sa.String(length=16), nullable=False, server_default="normal"),
        sa.Column("outcome", sa.String(length=32), nullable=False),
        sa.Column("passage_id", sa.Uuid(), nullable=True),
        sa.Column("embedded", sa.Boolean(), nullable=False, server_default=sa.false()),
        *_timestamps(),
        sa.ForeignKeyConstraint(
            ["staging_record_id"],
            ["ingestion_staging_records.id"],
            name=op.f("fk_acquisition_record_checks_staging_record_id_ingestion_staging_records"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["book_id"],
            ["acquisition_books.id"],
            name=op.f("fk_acquisition_record_checks_book_id_acquisition_books"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["passage_id"],
            ["passages.id"],
            name=op.f("fk_acquisition_record_checks_passage_id_passages"),
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_acquisition_record_checks")),
        sa.UniqueConstraint(
            "staging_record_id", name="uq_acquisition_record_checks_staging_record_id"
        ),
    )
    op.create_index(
        "ix_acquisition_record_checks_outcome", "acquisition_record_checks", ["outcome"]
    )
    op.create_index(
        "ix_acquisition_record_checks_book_id", "acquisition_record_checks", ["book_id"]
    )
    op.create_index(
        "ix_acquisition_record_checks_subject_key", "acquisition_record_checks", ["subject_key"]
    )


def downgrade() -> None:
    op.drop_index("ix_acquisition_record_checks_subject_key", "acquisition_record_checks")
    op.drop_index("ix_acquisition_record_checks_book_id", "acquisition_record_checks")
    op.drop_index("ix_acquisition_record_checks_outcome", "acquisition_record_checks")
    op.drop_table("acquisition_record_checks")
    op.drop_table("acquisition_budgets")
    op.drop_index("ix_acquisition_jobs_subject_key", "acquisition_jobs")
    op.drop_index("ix_acquisition_jobs_claim", "acquisition_jobs")
    op.drop_table("acquisition_jobs")
    op.drop_index("ix_acquisition_books_license_status", "acquisition_books")
    op.drop_table("acquisition_books")
    op.drop_table("acquisition_subjects")
    op.drop_table("acquisition_control")
    with op.batch_alter_table("passages") as batch_op:
        batch_op.drop_index("ix_passages_review_level")
        batch_op.drop_constraint("review_level_valid", type_="check")
        batch_op.drop_column("risk_level")
        batch_op.drop_column("auto_check_report")
        batch_op.drop_column("auto_checks_passed")
        batch_op.drop_column("review_level")
