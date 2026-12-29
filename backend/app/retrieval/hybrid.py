"""Hybrid candidate fusion (RRF), explainable reranking, context & abstention.

Combines Checkpoint 2 lexical retrieval (PostgreSQL FTS) with Checkpoint 3
semantic retrieval (pgvector cosine similarity) using Reciprocal Rank Fusion
(RRF), followed by an explainable, configurable metadata-aware reranker and
honest confidence/abstention assessment.

Design decision on reranking:
We use a deterministic, calibrated multi-signal reranker rather than an
unverified neural cross-encoder because:
1. Popular English/multilingual cross-encoders are not validated for classical
   Arabic fiqh + Indonesian cross-lingual precision and require heavy PyTorch
   runtime dependencies.
2. Every ranking signal (RRF fusion, exact phrase match, madhhab alignment,
   verification completeness, bibliographic completeness) is auditable and
   explainable per result.
"""

import time
import uuid
from dataclasses import dataclass, field
from typing import Literal

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models.book import Book, Edition, Volume
from app.models.knowledge import Page, Passage, PassagePage
from app.models.source import Source
from app.retrieval.eligibility import verified_translation_or_none
from app.retrieval.embeddings import EmbeddingProvider
from app.retrieval.lexical import LexicalRetriever, LexicalSearchResult
from app.retrieval.query_processor import ProcessedQuery, process_query
from app.retrieval.semantic import SemanticRetriever, SemanticSearchResult

EvidenceStatus = Literal["sufficient", "low_confidence", "insufficient_evidence"]


@dataclass(frozen=True)
class HybridRankingConfig:
    """Versioned, configurable weights for RRF fusion, reranking, and abstention."""

    config_version: str = "hybrid-v1"
    rrf_k: int = 60
    lexical_weight: float = 1.0
    semantic_weight: float = 1.0

    # Calibrated reranking adjustments (applied on top of normalized RRF score)
    exact_phrase_boost: float = 0.008
    dual_method_boost: float = 0.004
    verified_translation_boost: float = 0.002
    bibliographic_completeness_boost: float = 0.002
    madhhab_exact_match_boost: float = 0.003

    # Semantic minimum threshold & abstention gates (calibrated for Gemini Embedding 2)
    semantic_min_similarity: float = 0.55
    min_sufficient_score: float = 0.014
    min_low_confidence_score: float = 0.005


@dataclass(frozen=True)
class HybridEvidenceItem:
    """Final ranked, explainable evidence candidate linked to Living References."""

    passage_id: uuid.UUID
    final_score: float
    rrf_score: float
    lexical_score: float | None
    lexical_rank: int | None
    semantic_similarity: float | None
    semantic_rank: int | None
    retrieval_methods: tuple[str, ...]
    lexical_match_types: tuple[str, ...]
    rerank_signals: dict[str, float]

    original_arabic_text: str
    indonesian_translation: str | None
    translation_verified: bool
    text_transcription_verified: bool
    scholarly_attribution_verified: bool
    madhhab: str | None

    # Provenance & context relationships (reusing Sprint 2/4 schema)
    source_id: uuid.UUID
    source_name: str | None
    source_type: str | None
    book_id: uuid.UUID | None
    book_title_arabic: str | None
    book_title_latin: str | None
    edition_id: uuid.UUID | None
    edition_identifier: str | None
    volume_number: int | None
    chapter_id: uuid.UUID | None
    page_ids: tuple[uuid.UUID, ...]
    printed_page_labels: tuple[str, ...]
    locator_type: str | None
    locator_value: str | None
    previous_passage_id: uuid.UUID | None
    next_passage_id: uuid.UUID | None
    living_reference_path: str
    institution_or_publisher: str | None = None
    author_arabic: str | None = None
    author_latin: str | None = None
    publisher: str | None = None
    publication_year: int | None = None
    volume_id: uuid.UUID | None = None
    # "scholar_reviewed" (human gates) | "auto_checked" (automated checks only) | "unreviewed"
    review_level: str | None = None
    risk_level: str | None = None


@dataclass(frozen=True)
class HybridSearchResponse:
    """Complete hybrid retrieval response with stage timings and abstention status."""

    query: ProcessedQuery
    madhhab_filter: str | None
    include_all_madhhabs: bool
    evidence_status: EvidenceStatus
    config_version: str
    results: list[HybridEvidenceItem] = field(default_factory=list)
    stage_timings_ms: dict[str, float] = field(default_factory=dict)


class HybridRetrievalEngine:
    """Coordinates lexical + semantic retrieval, RRF fusion, reranking, and context."""

    def __init__(
        self,
        db: Session,
        *,
        embedding_provider: EmbeddingProvider | None = None,
        config: HybridRankingConfig | None = None,
    ) -> None:
        self._db = db
        self._config = config or HybridRankingConfig()
        self._lexical = LexicalRetriever(db)
        self._semantic = SemanticRetriever(db, provider=embedding_provider)

    def search(
        self,
        raw_query: str,
        *,
        madhhab: str | None = None,
        include_all_madhhabs: bool = False,
        limit: int = 10,
        offset: int = 0,
        candidate_pool_size: int = 30,
        use_semantic: bool = True,
    ) -> HybridSearchResponse:
        timings: dict[str, float] = {}
        t_start = time.perf_counter()

        pq = process_query(raw_query)
        effective_madhhab = (
            None
            if (include_all_madhhabs or madhhab == "all")
            else (madhhab or get_settings().DEFAULT_MADHHAB)
        )
        effective_pool = max(candidate_pool_size, offset + limit + 10)

        # 1. Lexical retrieval
        t0 = time.perf_counter()
        lexical_hits = self._lexical.search(
            raw_query,
            madhhab=effective_madhhab,
            include_all_madhhabs=effective_madhhab is None,
            limit=effective_pool,
        )
        timings["lexical_ms"] = round((time.perf_counter() - t0) * 1000, 2)

        # 2. Semantic retrieval (gracefully degrades to [] if unavailable)
        t1 = time.perf_counter()
        semantic_hits: list[SemanticSearchResult] = []
        if use_semantic:
            semantic_hits = self._semantic.search(
                raw_query,
                madhhab=effective_madhhab,
                include_all_madhhabs=effective_madhhab is None,
                limit=effective_pool,
                min_similarity=self._config.semantic_min_similarity,
            )
        timings["semantic_ms"] = round((time.perf_counter() - t1) * 1000, 2)

        # 3. Reciprocal Rank Fusion (RRF) + Deduplication by passage_id
        t2 = time.perf_counter()
        ranked_all = self._fuse_and_rerank(
            lexical_hits=lexical_hits,
            semantic_hits=semantic_hits,
            target_madhhab=effective_madhhab,
            limit=offset + limit,
        )
        fused = ranked_all[offset : offset + limit]
        timings["fusion_rerank_ms"] = round((time.perf_counter() - t2) * 1000, 2)
        timings["total_ms"] = round((time.perf_counter() - t_start) * 1000, 2)

        evidence_status = self._assess_evidence_status(ranked_all)
        return HybridSearchResponse(
            query=pq,
            madhhab_filter=effective_madhhab,
            include_all_madhhabs=effective_madhhab is None,
            evidence_status=evidence_status,
            config_version=self._config.config_version,
            results=fused,
            stage_timings_ms=timings,
        )

    def _load_by_id(self, model, ids: set) -> dict:
        if not ids:
            return {}
        return {row.id: row for row in self._db.scalars(select(model).where(model.id.in_(ids))).all()}

    def _fuse_and_rerank(
        self,
        *,
        lexical_hits: list[LexicalSearchResult],
        semantic_hits: list[SemanticSearchResult],
        target_madhhab: str | None,
        limit: int,
    ) -> list[HybridEvidenceItem]:
        cfg = self._config
        lex_by_id: dict[uuid.UUID, tuple[int, LexicalSearchResult]] = {
            hit.passage_id: (rank, hit) for rank, hit in enumerate(lexical_hits, start=1)
        }
        sem_by_id: dict[uuid.UUID, tuple[int, SemanticSearchResult]] = {
            hit.passage_id: (rank, hit) for rank, hit in enumerate(semantic_hits, start=1)
        }
        all_ids = list(dict.fromkeys([*lex_by_id.keys(), *sem_by_id.keys()]))
        if not all_ids:
            return []

        # Load every row the loop needs in a few IN queries. Per-candidate lookups cost
        # ~6 round trips each, which on a remote database (Vercel -> Neon) took ~40 s.
        passages = {
            p.id: p for p in self._db.scalars(select(Passage).where(Passage.id.in_(all_ids))).all()
        }
        source_ids = {p.source_id for p in passages.values() if p.source_id}
        edition_ids = {p.edition_id for p in passages.values() if p.edition_id}
        volume_ids = {p.volume_id for p in passages.values() if p.volume_id}
        sources = self._load_by_id(Source, source_ids)
        editions = self._load_by_id(Edition, edition_ids)
        books = self._load_by_id(Book, {e.book_id for e in editions.values() if e.book_id})
        volumes = self._load_by_id(Volume, volume_ids)
        pages_by_passage: dict[uuid.UUID, list[Page]] = {}
        for passage_id, page in self._db.execute(
            select(PassagePage.passage_id, Page)
            .join(Page, PassagePage.page_id == Page.id)
            .where(PassagePage.passage_id.in_(list(passages)))
            .order_by(PassagePage.passage_id, PassagePage.page_order.asc())
        ).all():
            pages_by_passage.setdefault(passage_id, []).append(page)

        items: list[HybridEvidenceItem] = []
        for pid in all_ids:
            lex_entry = lex_by_id.get(pid)
            sem_entry = sem_by_id.get(pid)

            rrf_score = 0.0
            methods: list[str] = []
            lex_score: float | None = None
            lex_rank: int | None = None
            lex_types: tuple[str, ...] = ()
            sem_sim: float | None = None
            sem_rank: int | None = None

            if lex_entry is not None:
                lex_rank, lex_hit = lex_entry
                lex_score = lex_hit.score
                lex_types = lex_hit.match_types
                rrf_score += cfg.lexical_weight / (cfg.rrf_k + lex_rank)
                methods.append("lexical")

            if sem_entry is not None:
                sem_rank, sem_hit = sem_entry
                sem_sim = sem_hit.similarity
                rrf_score += cfg.semantic_weight / (cfg.rrf_k + sem_rank)
                methods.append("semantic")

            passage = passages.get(pid)
            if passage is None:
                continue

            # Enrich provenance & multi-page/context relationships
            source = sources.get(passage.source_id)
            edition = editions.get(passage.edition_id) if passage.edition_id else None
            book = books.get(edition.book_id) if edition else None
            volume = volumes.get(passage.volume_id) if passage.volume_id else None
            eff_madhhab = (
                passage.madhhab
                or (book.madhhab if book else None)
                or (source.madhhab if source else None)
            )
            translation, trans_verified = verified_translation_or_none(passage)

            page_rows = pages_by_passage.get(passage.id, [])
            page_ids = tuple(p.id for p in page_rows)
            printed_labels = tuple(p.printed_page_label or str(p.page_number) for p in page_rows)

            # Explainable reranking signals
            signals: dict[str, float] = {"rrf_base": round(rrf_score, 6)}
            bonus = 0.0

            if any("exact" in mt for mt in lex_types):
                signals["exact_phrase_boost"] = cfg.exact_phrase_boost
                bonus += cfg.exact_phrase_boost
            if len(methods) == 2:
                signals["dual_method_boost"] = cfg.dual_method_boost
                bonus += cfg.dual_method_boost
            if trans_verified:
                signals["verified_translation_boost"] = cfg.verified_translation_boost
                bonus += cfg.verified_translation_boost
            if target_madhhab and eff_madhhab == target_madhhab:
                signals["madhhab_exact_match_boost"] = cfg.madhhab_exact_match_boost
                bonus += cfg.madhhab_exact_match_boost
            has_bib = bool(
                (book is not None and edition is not None and page_ids)
                or (passage.locator_type and passage.locator_value)
            )
            if has_bib:
                signals["bibliographic_completeness_boost"] = cfg.bibliographic_completeness_boost
                bonus += cfg.bibliographic_completeness_boost

            final_score = round(rrf_score + bonus, 6)
            items.append(
                HybridEvidenceItem(
                    passage_id=passage.id,
                    final_score=final_score,
                    rrf_score=round(rrf_score, 6),
                    lexical_score=lex_score,
                    lexical_rank=lex_rank,
                    semantic_similarity=sem_sim,
                    semantic_rank=sem_rank,
                    retrieval_methods=tuple(methods),
                    lexical_match_types=lex_types,
                    rerank_signals=signals,
                    original_arabic_text=passage.original_arabic_text,
                    indonesian_translation=translation,
                    translation_verified=trans_verified,
                    text_transcription_verified=passage.text_transcription_verified,
                    scholarly_attribution_verified=passage.scholarly_attribution_verified,
                    madhhab=eff_madhhab,
                    source_id=passage.source_id,
                    source_name=source.name if source else None,
                    source_type=source.source_type if source else None,
                    book_id=book.id if book else None,
                    book_title_arabic=book.title_arabic if book else None,
                    book_title_latin=book.title_latin if book else None,
                    edition_id=edition.id if edition else None,
                    edition_identifier=edition.edition_identifier if edition else None,
                    volume_number=volume.volume_number if volume else None,
                    chapter_id=passage.chapter_id,
                    page_ids=page_ids,
                    printed_page_labels=printed_labels,
                    locator_type=passage.locator_type,
                    locator_value=passage.locator_value,
                    previous_passage_id=passage.previous_passage_id,
                    next_passage_id=passage.next_passage_id,
                    living_reference_path=f"/references/{passage.id}",
                    review_level=passage.review_level,
                    risk_level=passage.risk_level,
                    institution_or_publisher=(
                        source.institution_or_publisher if source else None
                    ),
                    author_arabic=book.author_arabic if book else None,
                    author_latin=(
                        book.author_latin
                        if book
                        else (source.author_or_organization if source else None)
                    ),
                    publisher=(
                        edition.publisher
                        if edition
                        else (source.institution_or_publisher if source else None)
                    ),
                    publication_year=edition.publication_year if edition else None,
                    volume_id=volume.id if volume else None,
                )
            )

        items.sort(key=lambda i: (-i.final_score, str(i.passage_id)))
        return items[:limit]

    def _assess_evidence_status(self, items: list[HybridEvidenceItem]) -> EvidenceStatus:
        if not items:
            return "insufficient_evidence"
        top_score = items[0].final_score
        if top_score >= self._config.min_sufficient_score:
            return "sufficient"
        if top_score >= self._config.min_low_confidence_score:
            return "low_confidence"
        return "insufficient_evidence"
