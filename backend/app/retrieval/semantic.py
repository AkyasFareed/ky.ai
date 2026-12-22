"""Multilingual semantic retrieval backed by PostgreSQL pgvector cosine similarity.

Enforces:
- Strict public eligibility (`apply_public_passage_eligibility`)
- Exact `(model_name, model_version, dimensions)` filtering so embeddings from
  incompatible models are NEVER silently mixed
- Madhhab filtering (default Shafi'i unless explicitly overridden)
- Graceful fallback to empty list when provider is unconfigured or unavailable
"""

import logging
import math
import uuid
from dataclasses import dataclass

from pgvector.sqlalchemy import Vector
from sqlalchemy import Float, bindparam, func, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models.book import Book
from app.models.knowledge import Passage
from app.models.retrieval import PassageEmbedding
from app.models.source import Source
from app.retrieval.eligibility import (
    apply_public_passage_eligibility,
    verified_translation_or_none,
)
from app.retrieval.embeddings import EmbeddingError, EmbeddingProvider, GeminiEmbeddingProvider
from app.retrieval.query_processor import process_query

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class SemanticSearchResult:
    """Single ranked semantic candidate with cosine similarity and model provenance."""

    passage_id: uuid.UUID
    similarity: float
    model_name: str
    model_version: str
    dimensions: int
    source_id: uuid.UUID | None = None
    edition_id: uuid.UUID | None = None
    volume_id: uuid.UUID | None = None
    page_id: uuid.UUID | None = None
    chapter_id: uuid.UUID | None = None
    locator_type: str | None = None
    locator_value: str | None = None
    madhhab: str | None = None
    original_arabic_text: str = ""
    indonesian_translation: str | None = None
    translation_verified: bool = False
    text_transcription_verified: bool = False
    scholarly_attribution_verified: bool = False


def _cosine_similarity(a: list[float], b: list[float]) -> float:
    if len(a) != len(b) or not a:
        return 0.0
    dot = sum(x * y for x, y in zip(a, b, strict=True))
    na = math.sqrt(sum(x * x for x in a))
    nb = math.sqrt(sum(y * y for y in b))
    if na == 0.0 or nb == 0.0:
        return 0.0
    return dot / (na * nb)


class SemanticRetriever:
    """Executes model-version-isolated pgvector semantic search over eligible passages."""

    def __init__(
        self,
        db: Session,
        provider: EmbeddingProvider | None = None,
    ) -> None:
        self._db = db
        self._provider: EmbeddingProvider = provider or GeminiEmbeddingProvider()

    @property
    def _is_postgresql(self) -> bool:
        return self._db.get_bind().dialect.name == "postgresql"

    @staticmethod
    def _resolve_madhhab_filter(madhhab: str | None, include_all_madhhabs: bool) -> str | None:
        if include_all_madhhabs or madhhab == "all":
            return None
        if madhhab is not None:
            return madhhab
        return get_settings().DEFAULT_MADHHAB

    def search(
        self,
        raw_query: str,
        *,
        madhhab: str | None = None,
        include_all_madhhabs: bool = False,
        limit: int = 10,
        min_similarity: float = 0.0,
    ) -> list[SemanticSearchResult]:
        """Embed query and retrieve top-k eligible passages matching the exact model version."""
        pq = process_query(raw_query)
        target_madhhab = self._resolve_madhhab_filter(madhhab, include_all_madhhabs)

        try:
            query_vector = self._provider.embed_text(
                pq.unquoted_query,
                task_type="RETRIEVAL_QUERY",
            )
        except EmbeddingError as exc:
            logger.warning("Semantic retrieval degraded gracefully: %s", exc)
            return []

        spec = self._provider.spec
        if len(query_vector) != spec.dimensions:
            logger.error(
                "Query vector dimension mismatch (%s != %s); aborting semantic search.",
                len(query_vector),
                spec.dimensions,
            )
            return []

        if self._is_postgresql:
            return self._search_postgresql(
                query_vector,
                target_madhhab=target_madhhab,
                limit=limit,
                min_similarity=min_similarity,
            )
        return self._search_sqlite_fallback(
            query_vector,
            target_madhhab=target_madhhab,
            limit=limit,
            min_similarity=min_similarity,
        )

    def _base_stmt(self, target_madhhab: str | None, columns):
        spec = self._provider.spec
        stmt = select(*columns).join(
            PassageEmbedding,
            PassageEmbedding.passage_id == Passage.id,
        )
        stmt = apply_public_passage_eligibility(stmt)
        stmt = stmt.where(
            PassageEmbedding.model_name == spec.model_name,
            PassageEmbedding.model_version == spec.model_version,
            PassageEmbedding.dimensions == spec.dimensions,
        )
        if target_madhhab is not None:
            effective_madhhab = func.coalesce(Passage.madhhab, Book.madhhab, Source.madhhab)
            stmt = stmt.where(effective_madhhab == target_madhhab)
        return stmt

    def _search_postgresql(
        self,
        query_vector: list[float],
        *,
        target_madhhab: str | None,
        limit: int,
        min_similarity: float,
    ) -> list[SemanticSearchResult]:
        spec = self._provider.spec
        qvec_param = bindparam("query_vec", value=query_vector, type_=Vector(spec.dimensions))
        distance_expr = PassageEmbedding.embedding.op("<=>", return_type=Float)(qvec_param)
        eff_madhhab_expr = func.coalesce(Passage.madhhab, Book.madhhab, Source.madhhab)

        stmt = self._base_stmt(
            target_madhhab,
            (Passage, distance_expr.label("_cosine_dist"), eff_madhhab_expr.label("_eff_madhhab")),
        )
        if min_similarity > 0.0:
            stmt = stmt.where(distance_expr <= (1.0 - min_similarity))
        stmt = stmt.order_by(distance_expr.asc(), Passage.created_at.desc()).limit(limit)

        rows = self._db.execute(stmt).all()
        results: list[SemanticSearchResult] = []
        for passage, cosine_dist, eff_madhhab in rows:
            similarity = round(max(0.0, 1.0 - float(cosine_dist or 1.0)), 6)
            translation, trans_verified = verified_translation_or_none(passage)
            results.append(
                SemanticSearchResult(
                    passage_id=passage.id,
                    similarity=similarity,
                    model_name=spec.model_name,
                    model_version=spec.model_version,
                    dimensions=spec.dimensions,
                    source_id=passage.source_id,
                    edition_id=passage.edition_id,
                    volume_id=passage.volume_id,
                    page_id=passage.page_id,
                    chapter_id=passage.chapter_id,
                    locator_type=passage.locator_type,
                    locator_value=passage.locator_value,
                    madhhab=eff_madhhab,
                    original_arabic_text=passage.original_arabic_text,
                    indonesian_translation=translation,
                    translation_verified=trans_verified,
                    text_transcription_verified=passage.text_transcription_verified,
                    scholarly_attribution_verified=passage.scholarly_attribution_verified,
                )
            )
        return results

    def _search_sqlite_fallback(
        self,
        query_vector: list[float],
        *,
        target_madhhab: str | None,
        limit: int,
        min_similarity: float,
    ) -> list[SemanticSearchResult]:
        """Exact cosine similarity in Python strictly for non-PostgreSQL unit tests."""
        spec = self._provider.spec
        eff_madhhab_expr = func.coalesce(Passage.madhhab, Book.madhhab, Source.madhhab)
        stmt = self._base_stmt(
            target_madhhab,
            (Passage, PassageEmbedding.embedding, eff_madhhab_expr.label("_eff_madhhab")),
        )
        rows = self._db.execute(stmt).all()

        scored: list[SemanticSearchResult] = []
        for passage, stored_vec, eff_madhhab in rows:
            if not isinstance(stored_vec, list) or len(stored_vec) != spec.dimensions:
                continue
            sim = round(_cosine_similarity(query_vector, stored_vec), 6)
            if sim < min_similarity:
                continue
            translation, trans_verified = verified_translation_or_none(passage)
            scored.append(
                SemanticSearchResult(
                    passage_id=passage.id,
                    similarity=sim,
                    model_name=spec.model_name,
                    model_version=spec.model_version,
                    dimensions=spec.dimensions,
                    source_id=passage.source_id,
                    edition_id=passage.edition_id,
                    volume_id=passage.volume_id,
                    page_id=passage.page_id,
                    chapter_id=passage.chapter_id,
                    locator_type=passage.locator_type,
                    locator_value=passage.locator_value,
                    madhhab=eff_madhhab,
                    original_arabic_text=passage.original_arabic_text,
                    indonesian_translation=translation,
                    translation_verified=trans_verified,
                    text_transcription_verified=passage.text_transcription_verified,
                    scholarly_attribution_verified=passage.scholarly_attribution_verified,
                )
            )

        scored.sort(key=lambda r: r.similarity, reverse=True)
        return scored[:limit]
