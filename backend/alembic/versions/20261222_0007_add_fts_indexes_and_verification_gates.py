"""Add granular passage verification gates and PostgreSQL FTS GIN indexes.

Preserves `text_transcription_verified` and `scholarly_attribution_verified`
independently from `passages.verification_status` after staging import.
Adds native PostgreSQL GIN indexes for:
- Exact Arabic matching (`simple` on `original_arabic_text`)
- Broad normalized Arabic matching (`simple` and `arabic` on `normalized_search_text`)
- Indonesian matching (`indonesian` on verified `indonesian_translation` only)

Intentionally does NOT create any embedding table or vector dimension
(deferred until Checkpoint 3 embedding model evaluation).

Revision ID: 20261222_0007
Revises: 20261220_0006
Create Date: 2026-12-22 14:55:00+00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "20261222_0007"
down_revision: str | None = "20261220_0006"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    bind = op.get_bind()

    with op.batch_alter_table("passages") as batch_op:
        batch_op.add_column(
            sa.Column(
                "text_transcription_verified",
                sa.Boolean(),
                nullable=False,
                server_default=sa.false(),
            )
        )
        batch_op.add_column(
            sa.Column(
                "scholarly_attribution_verified",
                sa.Boolean(),
                nullable=False,
                server_default=sa.false(),
            )
        )

    # Non-destructive backfill for previously verified rows
    op.execute(
        sa.text(
            "UPDATE passages "
            "SET text_transcription_verified = true, scholarly_attribution_verified = true "
            "WHERE verification_status = 'verified'"
        )
    )

    if bind.dialect.name == "postgresql":
        op.execute(
            "CREATE INDEX ix_passages_fts_ar_orig_simple ON passages "
            "USING GIN (to_tsvector('simple', original_arabic_text))"
        )
        op.execute(
            "CREATE INDEX ix_passages_fts_ar_norm_simple ON passages "
            "USING GIN (to_tsvector('simple', normalized_search_text))"
        )
        op.execute(
            "CREATE INDEX ix_passages_fts_ar_norm_arabic ON passages "
            "USING GIN (to_tsvector('arabic', normalized_search_text))"
        )
        op.execute(
            "CREATE INDEX ix_passages_fts_id_verified ON passages "
            "USING GIN (to_tsvector('indonesian', "
            "CASE WHEN translation_verification_status = 'verified' "
            "THEN COALESCE(indonesian_translation, '') ELSE '' END))"
        )


def downgrade() -> None:
    bind = op.get_bind()

    if bind.dialect.name == "postgresql":
        op.execute("DROP INDEX IF EXISTS ix_passages_fts_id_verified")
        op.execute("DROP INDEX IF EXISTS ix_passages_fts_ar_norm_arabic")
        op.execute("DROP INDEX IF EXISTS ix_passages_fts_ar_norm_simple")
        op.execute("DROP INDEX IF EXISTS ix_passages_fts_ar_orig_simple")

    with op.batch_alter_table("passages") as batch_op:
        batch_op.drop_column("scholarly_attribution_verified")
        batch_op.drop_column("text_transcription_verified")
