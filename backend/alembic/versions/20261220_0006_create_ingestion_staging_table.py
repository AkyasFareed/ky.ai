"""Create ingestion_staging_records table for controlled knowledge ingestion.

Revision ID: 20261220_0006
Revises: 20261220_0005
Create Date: 2026-12-20 12:15:00+00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "20261220_0006"
down_revision: str | None = "20261220_0005"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

SOURCE_TYPES = (
    "'classical_book', 'institutional_fatwa', 'bahtsul_masail', "
    "'scholarly_article', 'research_publication', 'other_approved'"
)
STAGING_STATUSES = "'pending', 'processing', 'approved', 'rejected'"
LICENSE_STATUSES = "'pending', 'approved', 'restricted', 'rejected'"
MADHHABS = "'hanafi', 'maliki', 'shafii', 'hanbali', 'comparative', 'general'"
LOCATOR_TYPES = (
    "'printed_page', 'pdf_page', 'section', 'paragraph', "
    "'fatwa_number', 'decision_number', 'article_section'"
)


def upgrade() -> None:
    op.create_table(
        "ingestion_staging_records",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("provider", sa.String(length=64), nullable=False),
        sa.Column("source_type", sa.String(length=50), nullable=False),
        sa.Column("staging_status", sa.String(length=32), nullable=False, server_default="pending"),
        sa.Column(
            "source_metadata_verified",
            sa.Boolean(),
            nullable=False,
            server_default=sa.false(),
        ),
        sa.Column(
            "text_transcription_verified",
            sa.Boolean(),
            nullable=False,
            server_default=sa.false(),
        ),
        sa.Column(
            "translation_verified",
            sa.Boolean(),
            nullable=False,
            server_default=sa.false(),
        ),
        sa.Column(
            "scholarly_attribution_verified",
            sa.Boolean(),
            nullable=False,
            server_default=sa.false(),
        ),
        sa.Column("license_status", sa.String(length=32), nullable=False, server_default="pending"),
        sa.Column("license_evidence", sa.Text(), nullable=True),
        sa.Column("metadata_only", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("original_arabic_text", sa.Text(), nullable=False),
        sa.Column("normalized_search_text", sa.Text(), nullable=False),
        sa.Column("footnotes_text", sa.Text(), nullable=True),
        sa.Column("indonesian_translation", sa.Text(), nullable=True),
        sa.Column("book_title_arabic", sa.String(length=500), nullable=True),
        sa.Column("book_title_latin", sa.String(length=500), nullable=True),
        sa.Column("author_name", sa.String(length=255), nullable=True),
        sa.Column("edition_identifier", sa.String(length=128), nullable=True),
        sa.Column("publisher", sa.String(length=255), nullable=True),
        sa.Column("publication_year", sa.Integer(), nullable=True),
        sa.Column("volume_number", sa.Integer(), nullable=True),
        sa.Column("printed_page_label", sa.String(length=64), nullable=True),
        sa.Column("page_numbers_json", sa.JSON(), nullable=True),
        sa.Column("document_storage_uri", sa.Text(), nullable=True),
        sa.Column("document_mime_type", sa.String(length=100), nullable=True),
        sa.Column("document_checksum_sha256", sa.String(length=64), nullable=True),
        sa.Column("locator_type", sa.String(length=32), nullable=True),
        sa.Column("locator_value", sa.String(length=255), nullable=True),
        sa.Column("madhhab", sa.String(length=32), nullable=True),
        sa.Column("external_source_url", sa.Text(), nullable=True),
        sa.Column("external_reference_id", sa.String(length=128), nullable=True),
        sa.Column("mcp_tool_name", sa.String(length=128), nullable=True),
        sa.Column("retrieved_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("content_hash", sa.String(length=64), nullable=False),
        sa.Column("dedup_key", sa.String(length=128), nullable=False),
        sa.Column("raw_payload_json", sa.JSON(), nullable=True),
        sa.Column("validation_errors_json", sa.JSON(), nullable=True),
        sa.Column("last_error", sa.Text(), nullable=True),
        sa.Column("retry_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("imported_passage_id", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column("imported_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id", name="pk_ingestion_staging_records"),
        sa.ForeignKeyConstraint(
            ["imported_passage_id"],
            ["passages.id"],
            name="fk_ingestion_staging_records_imported_passage_id_passages",
            ondelete="SET NULL",
        ),
        sa.UniqueConstraint("dedup_key", name="uq_ingestion_staging_dedup_key"),
        sa.CheckConstraint(
            f"source_type IN ({SOURCE_TYPES})",
            name="ck_ingestion_staging_records_source_type_valid",
        ),
        sa.CheckConstraint(
            f"staging_status IN ({STAGING_STATUSES})",
            name="ck_ingestion_staging_records_staging_status_valid",
        ),
        sa.CheckConstraint(
            f"license_status IN ({LICENSE_STATUSES})",
            name="ck_ingestion_staging_records_license_status_valid",
        ),
        sa.CheckConstraint(
            f"madhhab IS NULL OR madhhab IN ({MADHHABS})",
            name="ck_ingestion_staging_records_madhhab_valid",
        ),
        sa.CheckConstraint(
            f"locator_type IS NULL OR locator_type IN ({LOCATOR_TYPES})",
            name="ck_ingestion_staging_records_locator_type_valid",
        ),
        sa.CheckConstraint(
            "length(trim(original_arabic_text)) > 0",
            name="ck_ingestion_staging_records_arabic_text_non_empty",
        ),
        sa.CheckConstraint(
            "retry_count >= 0",
            name="ck_ingestion_staging_records_retry_count_non_negative",
        ),
        sa.CheckConstraint(
            "volume_number IS NULL OR volume_number >= 1",
            name="ck_ingestion_staging_records_volume_number_positive",
        ),
        sa.CheckConstraint(
            "publication_year IS NULL OR (publication_year >= 1 AND publication_year <= 3000)",
            name="ck_ingestion_staging_records_publication_year_range",
        ),
    )
    op.create_index(
        "ix_ingestion_staging_records_provider",
        "ingestion_staging_records",
        ["provider"],
        unique=False,
    )
    op.create_index(
        "ix_ingestion_staging_records_source_type",
        "ingestion_staging_records",
        ["source_type"],
        unique=False,
    )
    op.create_index(
        "ix_ingestion_staging_records_staging_status",
        "ingestion_staging_records",
        ["staging_status"],
        unique=False,
    )
    op.create_index(
        "ix_ingestion_staging_records_license_status",
        "ingestion_staging_records",
        ["license_status"],
        unique=False,
    )
    op.create_index(
        "ix_ingestion_staging_records_madhhab",
        "ingestion_staging_records",
        ["madhhab"],
        unique=False,
    )
    op.create_index(
        "ix_ingestion_staging_records_content_hash",
        "ingestion_staging_records",
        ["content_hash"],
        unique=False,
    )
    op.create_index(
        "ix_ingestion_staging_records_imported_passage_id",
        "ingestion_staging_records",
        ["imported_passage_id"],
        unique=False,
    )
    op.create_index(
        "ix_ingestion_staging_status_license",
        "ingestion_staging_records",
        ["staging_status", "license_status"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index("ix_ingestion_staging_status_license", table_name="ingestion_staging_records")
    op.drop_index(
        "ix_ingestion_staging_records_imported_passage_id",
        table_name="ingestion_staging_records",
    )
    op.drop_index(
        "ix_ingestion_staging_records_content_hash",
        table_name="ingestion_staging_records",
    )
    op.drop_index("ix_ingestion_staging_records_madhhab", table_name="ingestion_staging_records")
    op.drop_index(
        "ix_ingestion_staging_records_license_status",
        table_name="ingestion_staging_records",
    )
    op.drop_index(
        "ix_ingestion_staging_records_staging_status",
        table_name="ingestion_staging_records",
    )
    op.drop_index(
        "ix_ingestion_staging_records_source_type",
        table_name="ingestion_staging_records",
    )
    op.drop_index("ix_ingestion_staging_records_provider", table_name="ingestion_staging_records")
    op.drop_table("ingestion_staging_records")
