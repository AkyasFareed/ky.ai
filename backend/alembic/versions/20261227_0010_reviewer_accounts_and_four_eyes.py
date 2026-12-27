"""Reviewer accounts and four-eyes verification accountability.

Adds the ``reviewers`` table (named, accountable curators and scholars with
password login) and ``*_verified_by`` / ``approved_by`` columns on
``ingestion_staging_records`` so every verification gate records who set it.

Revision ID: 20261227_0010
Revises: 20261222_0009
Create Date: 2026-12-27 09:00:00+00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "20261227_0010"
down_revision: str | None = "20261222_0009"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_OLD_SOURCE_TYPES = (
    "'classical_book', 'institutional_fatwa', 'bahtsul_masail', 'scholarly_article', "
    "'research_publication', 'other_approved'"
)
_NEW_SOURCE_TYPES = (
    "'classical_book', 'institutional_fatwa', 'bahtsul_masail', 'scholarly_article', "
    "'research_publication', 'community_qa', 'other_approved'"
)
_SOURCE_TYPE_CHECKS = (
    ("sources", "ck_sources_source_type_valid"),
    ("ingestion_staging_records", "ck_ingestion_staging_records_source_type_valid"),
)

_VERIFIER_COLUMNS = (
    "source_metadata_verified_by",
    "text_transcription_verified_by",
    "translation_verified_by",
    "scholarly_attribution_verified_by",
    "approved_by",
)


def upgrade() -> None:
    op.create_table(
        "reviewers",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("email", sa.String(length=255), nullable=False),
        sa.Column("display_name", sa.String(length=255), nullable=False),
        sa.Column("honorific", sa.String(length=64), nullable=True),
        sa.Column("institution", sa.String(length=255), nullable=True),
        sa.Column("expertise", sa.String(length=255), nullable=True),
        sa.Column("role", sa.String(length=32), nullable=False),
        sa.Column("password_hash", sa.Text(), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("conflict_of_interest_statement", sa.Text(), nullable=True),
        sa.Column("last_login_at", sa.DateTime(timezone=True), nullable=True),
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
        sa.CheckConstraint(
            "role IN ('admin', 'curator', 'scholar_reviewer')",
            name="ck_reviewers_role_valid",
        ),
        sa.CheckConstraint(
            "length(trim(display_name)) > 0",
            name="ck_reviewers_display_name_non_empty",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_reviewers"),
        sa.UniqueConstraint("email", name="uq_reviewers_email"),
    )

    with op.batch_alter_table("ingestion_staging_records") as batch_op:
        for column in _VERIFIER_COLUMNS:
            batch_op.add_column(sa.Column(column, sa.String(length=255), nullable=True))

    _replace_source_type_checks(_NEW_SOURCE_TYPES)


def _replace_source_type_checks(allowed: str) -> None:
    is_pg = op.get_bind().dialect.name == "postgresql"
    for table, check_name in _SOURCE_TYPE_CHECKS:
        if is_pg:
            op.drop_constraint(check_name, table, type_="check")
            op.create_check_constraint(check_name, table, f"source_type IN ({allowed})")
        else:
            with op.batch_alter_table(table, recreate="always") as batch_op:
                batch_op.drop_constraint(check_name, type_="check")
                batch_op.create_check_constraint(check_name, f"source_type IN ({allowed})")


def downgrade() -> None:
    op.execute(
        "UPDATE ingestion_staging_records SET source_type = 'other_approved' "
        "WHERE source_type = 'community_qa'"
    )
    op.execute("UPDATE sources SET source_type = 'other_approved' WHERE source_type = 'community_qa'")
    _replace_source_type_checks(_OLD_SOURCE_TYPES)
    with op.batch_alter_table("ingestion_staging_records") as batch_op:
        for column in reversed(_VERIFIER_COLUMNS):
            batch_op.drop_column(column)
    op.drop_table("reviewers")
