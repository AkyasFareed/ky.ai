"""Create source registry tables (sources, documents).

Revision ID: 20261220_0002
Revises: 20261220_0001
Create Date: 2026-12-20 10:30:00+00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "20261220_0002"
down_revision: str | None = "20261220_0001"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

SOURCE_TYPES = (
    "'classical_book', 'institutional_fatwa', 'bahtsul_masail', "
    "'scholarly_article', 'research_publication', 'other_approved'"
)
LICENSE_STATUSES = "'pending', 'approved', 'restricted', 'rejected'"
VERIFICATION_STATUSES = "'pending', 'verified', 'rejected'"
MADHHABS = "'hanafi', 'maliki', 'shafii', 'hanbali', 'comparative', 'general'"


def upgrade() -> None:
    op.create_table(
        "sources",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("name", sa.String(length=255), nullable=False),
        sa.Column("source_type", sa.String(length=50), nullable=False),
        sa.Column("institution_or_publisher", sa.String(length=255), nullable=True),
        sa.Column("author_or_organization", sa.String(length=255), nullable=True),
        sa.Column("madhhab", sa.String(length=32), nullable=True),
        sa.Column("url_or_storage_ref", sa.Text(), nullable=True),
        sa.Column("license_status", sa.String(length=32), nullable=False, server_default="pending"),
        sa.Column("license_notes", sa.Text(), nullable=True),
        sa.Column(
            "verification_status",
            sa.String(length=32),
            nullable=False,
            server_default="pending",
        ),
        sa.Column("verification_notes", sa.Text(), nullable=True),
        sa.Column("metadata_json", sa.JSON(), nullable=True),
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
        sa.PrimaryKeyConstraint("id", name="pk_sources"),
        sa.CheckConstraint(f"source_type IN ({SOURCE_TYPES})", name="ck_sources_source_type_valid"),
        sa.CheckConstraint(
            f"license_status IN ({LICENSE_STATUSES})",
            name="ck_sources_license_status_valid",
        ),
        sa.CheckConstraint(
            f"verification_status IN ({VERIFICATION_STATUSES})",
            name="ck_sources_verification_status_valid",
        ),
        sa.CheckConstraint(
            f"madhhab IS NULL OR madhhab IN ({MADHHABS})",
            name="ck_sources_madhhab_valid",
        ),
    )
    op.create_index("ix_sources_name", "sources", ["name"], unique=False)
    op.create_index("ix_sources_source_type", "sources", ["source_type"], unique=False)
    op.create_index("ix_sources_madhhab", "sources", ["madhhab"], unique=False)
    op.create_index("ix_sources_license_status", "sources", ["license_status"], unique=False)
    op.create_index(
        "ix_sources_verification_status",
        "sources",
        ["verification_status"],
        unique=False,
    )
    op.create_index(
        "ix_sources_type_license_verif",
        "sources",
        ["source_type", "license_status", "verification_status"],
        unique=False,
    )

    op.create_table(
        "documents",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("source_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("title", sa.String(length=255), nullable=False),
        sa.Column("storage_uri", sa.Text(), nullable=False),
        sa.Column("mime_type", sa.String(length=100), nullable=False),
        sa.Column("file_size_bytes", sa.BigInteger(), nullable=True),
        sa.Column("checksum_sha256", sa.String(length=64), nullable=False),
        sa.Column("original_filename", sa.String(length=255), nullable=True),
        sa.Column("license_status", sa.String(length=32), nullable=False, server_default="pending"),
        sa.Column(
            "verification_status",
            sa.String(length=32),
            nullable=False,
            server_default="pending",
        ),
        sa.Column("metadata_json", sa.JSON(), nullable=True),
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
        sa.PrimaryKeyConstraint("id", name="pk_documents"),
        sa.ForeignKeyConstraint(
            ["source_id"],
            ["sources.id"],
            name="fk_documents_source_id_sources",
            ondelete="RESTRICT",
        ),
        sa.UniqueConstraint("checksum_sha256", name="uq_documents_checksum_sha256"),
        sa.CheckConstraint(
            f"license_status IN ({LICENSE_STATUSES})",
            name="ck_documents_license_status_valid",
        ),
        sa.CheckConstraint(
            f"verification_status IN ({VERIFICATION_STATUSES})",
            name="ck_documents_verification_status_valid",
        ),
        sa.CheckConstraint(
            "file_size_bytes IS NULL OR file_size_bytes > 0",
            name="ck_documents_file_size_positive",
        ),
    )
    op.create_index("ix_documents_source_id", "documents", ["source_id"], unique=False)
    op.create_index("ix_documents_checksum_sha256", "documents", ["checksum_sha256"], unique=True)
    op.create_index("ix_documents_license_status", "documents", ["license_status"], unique=False)
    op.create_index(
        "ix_documents_verification_status",
        "documents",
        ["verification_status"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index("ix_documents_verification_status", table_name="documents")
    op.drop_index("ix_documents_license_status", table_name="documents")
    op.drop_index("ix_documents_checksum_sha256", table_name="documents")
    op.drop_index("ix_documents_source_id", table_name="documents")
    op.drop_table("documents")

    op.drop_index("ix_sources_type_license_verif", table_name="sources")
    op.drop_index("ix_sources_verification_status", table_name="sources")
    op.drop_index("ix_sources_license_status", table_name="sources")
    op.drop_index("ix_sources_madhhab", table_name="sources")
    op.drop_index("ix_sources_source_type", table_name="sources")
    op.drop_index("ix_sources_name", table_name="sources")
    op.drop_table("sources")
