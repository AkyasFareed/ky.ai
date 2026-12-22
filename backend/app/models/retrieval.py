"""Vector embedding ORM model for multilingual semantic retrieval (pgvector).

Selected model (evaluated in Sprint 5 Batch A):
- Primary model: `models/gemini-embedding-2` (8192 token window)
- Selected dimension: `1536` (Matryoshka `outputDimensionality=1536`, within
  pgvector HNSW `vector` 2000-dim limit)
- Model/version metadata is stored on every row with a unique constraint on
  `(passage_id, model_name, model_version)` so incompatible embeddings are
  never silently mixed and side-by-side re-embedding is safe.
"""

import uuid

from pgvector.sqlalchemy import Vector
from sqlalchemy import (
    JSON,
    CheckConstraint,
    ForeignKey,
    Index,
    Integer,
    String,
    TypeDecorator,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy.types import Uuid

from app.db.base import Base, TimestampMixin, UUIDPrimaryKeyMixin

DEFAULT_EMBEDDING_DIMENSIONS = 1536


class EmbeddingVector(TypeDecorator):
    """Uses native PostgreSQL `pgvector` `vector(N)` and JSON fallback on SQLite."""

    impl = JSON
    cache_ok = True

    def __init__(self, dim: int = DEFAULT_EMBEDDING_DIMENSIONS) -> None:
        super().__init__()
        self.dim = dim

    def load_dialect_impl(self, dialect):
        if dialect.name == "postgresql":
            return dialect.type_descriptor(Vector(self.dim))
        return dialect.type_descriptor(JSON())

    def process_bind_param(self, value, dialect):
        if value is None:
            return None
        return [float(x) for x in value]

    def process_result_value(self, value, dialect):
        if value is None:
            return None
        return [float(x) for x in value]


class PassageEmbedding(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Versioned semantic embedding associated with a curated passage."""

    __tablename__ = "passage_embeddings"
    __table_args__ = (
        UniqueConstraint(
            "passage_id",
            "model_name",
            "model_version",
            name="uq_passage_embeddings_passage_model_ver",
        ),
        CheckConstraint("dimensions > 0 AND dimensions <= 2000", name="dimensions_valid"),
        Index("ix_passage_embeddings_model_ver_dim", "model_name", "model_version", "dimensions"),
    )

    passage_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("passages.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    model_name: Mapped[str] = mapped_column(String(128), nullable=False)
    model_version: Mapped[str] = mapped_column(String(64), nullable=False)
    dimensions: Mapped[int] = mapped_column(Integer, nullable=False)
    embedded_text_scope: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        default="arabic_and_verified_id",
    )
    content_hash: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    embedding: Mapped[list[float]] = mapped_column(
        EmbeddingVector(DEFAULT_EMBEDDING_DIMENSIONS),
        nullable=False,
    )
