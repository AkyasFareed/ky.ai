"""Create passage_embeddings table with pgvector(1536) and HNSW cosine index.

Selected model & dimension based on Sprint 5 Batch A live evaluation:
- Model: `models/gemini-embedding-2` (8192 token limit)
- Dimensions: `1536` (Matryoshka `outputDimensionality=1536`, compatible with
  pgvector HNSW `vector_cosine_ops` <= 2000-dim limit)

Revision ID: 20261222_0008
Revises: 20261222_0007
Create Date: 2026-12-22 15:05:00+00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from pgvector.sqlalchemy import Vector

from alembic import op

revision: str = "20261222_0008"
down_revision: str | None = "20261222_0007"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

EMBEDDING_DIM = 1536


def upgrade() -> None:
    bind = op.get_bind()
    is_pg = bind.dialect.name == "postgresql"

    if is_pg:
        op.execute("CREATE EXTENSION IF NOT EXISTS vector")

    embedding_col_type = Vector(EMBEDDING_DIM) if is_pg else sa.JSON()

    op.create_table(
        "passage_embeddings",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("passage_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("model_name", sa.String(length=128), nullable=False),
        sa.Column("model_version", sa.String(length=64), nullable=False),
        sa.Column("dimensions", sa.Integer(), nullable=False),
        sa.Column(
            "embedded_text_scope",
            sa.String(length=32),
            nullable=False,
            server_default="arabic_and_verified_id",
        ),
        sa.Column("content_hash", sa.String(length=64), nullable=False),
        sa.Column("embedding", embedding_col_type, nullable=False),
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
        sa.PrimaryKeyConstraint("id", name="pk_passage_embeddings"),
        sa.ForeignKeyConstraint(
            ["passage_id"],
            ["passages.id"],
            name="fk_passage_embeddings_passage_id_passages",
            ondelete="CASCADE",
        ),
        sa.UniqueConstraint(
            "passage_id",
            "model_name",
            "model_version",
            name="uq_passage_embeddings_passage_model_ver",
        ),
        sa.CheckConstraint(
            "dimensions > 0 AND dimensions <= 2000",
            name="ck_passage_embeddings_dimensions_valid",
        ),
    )
    op.create_index(
        "ix_passage_embeddings_passage_id",
        "passage_embeddings",
        ["passage_id"],
        unique=False,
    )
    op.create_index(
        "ix_passage_embeddings_content_hash",
        "passage_embeddings",
        ["content_hash"],
        unique=False,
    )
    op.create_index(
        "ix_passage_embeddings_model_ver_dim",
        "passage_embeddings",
        ["model_name", "model_version", "dimensions"],
        unique=False,
    )

    if is_pg:
        op.execute(
            "CREATE INDEX ix_passage_embeddings_hnsw_cosine ON passage_embeddings "
            "USING hnsw (embedding vector_cosine_ops)"
        )


def downgrade() -> None:
    bind = op.get_bind()
    if bind.dialect.name == "postgresql":
        op.execute("DROP INDEX IF EXISTS ix_passage_embeddings_hnsw_cosine")

    op.drop_index("ix_passage_embeddings_model_ver_dim", table_name="passage_embeddings")
    op.drop_index("ix_passage_embeddings_content_hash", table_name="passage_embeddings")
    op.drop_index("ix_passage_embeddings_passage_id", table_name="passage_embeddings")
    op.drop_table("passage_embeddings")
