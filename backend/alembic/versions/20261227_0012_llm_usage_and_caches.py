"""Gemini usage tracking and DB-backed answer / query-embedding caches.

Adds ``llm_usage_events`` (one row per Gemini call; no prompts, no PII, no keys),
``llm_answer_cache`` and ``llm_query_embedding_cache`` (serverless-safe caches).

Revision ID: 20261227_0012
Revises: 20261227_0011
Create Date: 2026-12-27 12:00:00+00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "20261227_0012"
down_revision: str | None = "20261227_0011"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "llm_usage_events",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("model", sa.String(length=128), nullable=False),
        sa.Column("model_version", sa.String(length=128), nullable=True),
        sa.Column("purpose", sa.String(length=48), nullable=False),
        sa.Column("prompt_version", sa.String(length=96), nullable=True),
        sa.Column("input_tokens", sa.Integer(), nullable=True),
        sa.Column("output_tokens", sa.Integer(), nullable=True),
        sa.Column("thoughts_tokens", sa.Integer(), nullable=True),
        sa.Column("latency_ms", sa.Float(), nullable=True),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("cache_hit", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.PrimaryKeyConstraint("id", name="pk_llm_usage_events"),
    )
    op.create_index("ix_llm_usage_events_created_at", "llm_usage_events", ["created_at"])
    op.create_index(
        "ix_llm_usage_events_created_at_model", "llm_usage_events", ["created_at", "model"]
    )

    op.create_table(
        "llm_answer_cache",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("cache_key", sa.String(length=64), nullable=False),
        sa.Column("answer_mode", sa.String(length=32), nullable=False),
        sa.Column("model", sa.String(length=128), nullable=False),
        sa.Column("prompt_version", sa.String(length=96), nullable=False),
        sa.Column("corpus_fingerprint", sa.String(length=64), nullable=False),
        sa.Column("response_json", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("hit_count", sa.Integer(), nullable=False, server_default="0"),
        sa.PrimaryKeyConstraint("id", name="pk_llm_answer_cache"),
        sa.UniqueConstraint("cache_key", name="uq_llm_answer_cache_cache_key"),
    )
    op.create_index("ix_llm_answer_cache_expires_at", "llm_answer_cache", ["expires_at"])

    op.create_table(
        "llm_query_embedding_cache",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("cache_key", sa.String(length=64), nullable=False),
        sa.Column("model_name", sa.String(length=128), nullable=False),
        sa.Column("model_version", sa.String(length=64), nullable=False),
        sa.Column("dimensions", sa.Integer(), nullable=False),
        sa.Column("vector", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("hit_count", sa.Integer(), nullable=False, server_default="0"),
        sa.PrimaryKeyConstraint("id", name="pk_llm_query_embedding_cache"),
        sa.UniqueConstraint("cache_key", name="uq_llm_query_embedding_cache_cache_key"),
    )
    op.create_index(
        "ix_llm_query_embedding_cache_expires_at", "llm_query_embedding_cache", ["expires_at"]
    )


def downgrade() -> None:
    op.drop_index("ix_llm_query_embedding_cache_expires_at", table_name="llm_query_embedding_cache")
    op.drop_table("llm_query_embedding_cache")
    op.drop_index("ix_llm_answer_cache_expires_at", table_name="llm_answer_cache")
    op.drop_table("llm_answer_cache")
    op.drop_index("ix_llm_usage_events_created_at_model", table_name="llm_usage_events")
    op.drop_index("ix_llm_usage_events_created_at", table_name="llm_usage_events")
    op.drop_table("llm_usage_events")
