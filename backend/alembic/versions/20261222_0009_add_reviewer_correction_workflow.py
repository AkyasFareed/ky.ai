"""Add reviewer correction_requested status and correction_notes column.

Revision ID: 20261222_0009
Revises: 20261222_0008
Create Date: 2026-12-22 16:00:00+00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "20261222_0009"
down_revision: str | None = "20261222_0008"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

CHECK_NAME = "ck_ingestion_staging_records_staging_status_valid"
OLD_STAGING_STATUSES = "'pending', 'processing', 'approved', 'rejected'"
NEW_STAGING_STATUSES = "'pending', 'processing', 'correction_requested', 'approved', 'rejected'"


def upgrade() -> None:
    bind = op.get_bind()
    is_pg = bind.dialect.name == "postgresql"

    if is_pg:
        op.add_column(
            "ingestion_staging_records",
            sa.Column("correction_notes", sa.Text(), nullable=True),
        )
        op.drop_constraint(CHECK_NAME, "ingestion_staging_records", type_="check")
        op.create_check_constraint(
            CHECK_NAME,
            "ingestion_staging_records",
            f"staging_status IN ({NEW_STAGING_STATUSES})",
        )
    else:
        with op.batch_alter_table("ingestion_staging_records", recreate="always") as batch_op:
            batch_op.add_column(sa.Column("correction_notes", sa.Text(), nullable=True))
            batch_op.drop_constraint(CHECK_NAME, type_="check")
            batch_op.create_check_constraint(
                CHECK_NAME,
                f"staging_status IN ({NEW_STAGING_STATUSES})",
            )


def downgrade() -> None:
    bind = op.get_bind()
    is_pg = bind.dialect.name == "postgresql"

    # Normalize any correction_requested rows before restoring narrower CHECK constraint.
    op.execute(
        "UPDATE ingestion_staging_records "
        "SET staging_status = 'pending' "
        "WHERE staging_status = 'correction_requested'"
    )

    if is_pg:
        op.drop_constraint(CHECK_NAME, "ingestion_staging_records", type_="check")
        op.create_check_constraint(
            CHECK_NAME,
            "ingestion_staging_records",
            f"staging_status IN ({OLD_STAGING_STATUSES})",
        )
        op.drop_column("ingestion_staging_records", "correction_notes")
    else:
        with op.batch_alter_table("ingestion_staging_records", recreate="always") as batch_op:
            batch_op.drop_constraint(CHECK_NAME, type_="check")
            batch_op.create_check_constraint(
                CHECK_NAME,
                f"staging_status IN ({OLD_STAGING_STATUSES})",
            )
            batch_op.drop_column("correction_notes")
