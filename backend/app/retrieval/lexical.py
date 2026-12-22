"""PostgreSQL Full-Text Search (FTS) baseline lexical retriever.

Separates exact phrase matching from normalized/stemmed lexical matching:
- Exact Arabic matching: `phraseto_tsquery('simple', ...)` against
  `original_arabic_text` and conservative exact containment (preserves `ة`/`ه`,
  `ى`/`ي`, and hamza forms).
- Broad Arabic matching: `plainto_tsquery('simple', ...)` and
  `plainto_tsquery('arabic', ...)` against `normalized_search_text`.
- Indonesian matching: `plainto_tsquery('indonesian', ...)` and
  `phraseto_tsquery('indonesian', ...)` strictly against VERIFIED
  `indonesian_translation` rows only.

On SQLite (unit tests without PostgreSQL), a deterministic fallback is used
and explicitly labeled with `sqlite_fallback_*` match types.
"""

import uuid
from dataclasses import dataclass, field

from sqlalchemy import String, case, cast, func, literal, literal_column, or_, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models.book import Book
from app.models.enums import Madhhab, VerificationStatus
from app.models.knowledge import Passage
from app.models.source import Source
from app.retrieval.eligibility import (
    apply_public_passage_eligibility,
    verified_translation_or_none,
)
from app.retrieval.normalization import (
    normalize_arabic_exact,
    normalize_indonesian_search_text,
)
from app.retrieval.query_processor import ProcessedQuery, process_query


@dataclass(frozen=True)
class LexicalSearchResult:
    """Single ranked lexical retrieval candidate with explainable match provenance."""

    passage_id: uuid.UUID
    score: float
    match_types: tuple[str, ...] = field(default_factory=tuple)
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


class LexicalRetriever:
    """Executes public-eligible lexical search over curated Ky.ai passages."""

    def __init__(self, db: Session) -> None:
        self._db = db

    @property
    def _is_postgresql(self) -> bool:
        bind = self._db.get_bind()
        return bind.dialect.name == "postgresql"

    def _resolve_madhhab_filter(self, madhhab: str | None, include_all_madhhabs: bool) -> str | None:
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
    ) -> list[LexicalSearchResult]:
        """Run lexical retrieval and return scored, publicly eligible passages."""
        pq = process_query(raw_query)
        target_madhhab = self._resolve_madhhab_filter(madhhab, include_all_madhhabs)

        if self._is_postgresql:
            return self._search_postgresql(pq, target_madhhab=target_madhhab, limit=limit)
        return self._search_sqlite_fallback(pq, target_madhhab=target_madhhab, limit=limit)

    def _apply_madhhab_filter(self, stmt, target_madhhab: str | None):
        if target_madhhab is None:
            return stmt
        # Use passage.madhhab if explicitly set, otherwise fall back to book/source madhhab.
        # Do NOT silently pull passages attributed to a different madhhab.
        effective_madhhab = func.coalesce(Passage.madhhab, Book.madhhab, Source.madhhab)
        allowed = [target_madhhab]
        if target_madhhab in (
            Madhhab.HANAFI.value,
            Madhhab.MALIKI.value,
            Madhhab.SHAFII.value,
            Madhhab.HANBALI.value,
        ):
            # Include general/comparative only if explicitly attributed as such
            pass
        return stmt.where(effective_madhhab.in_(allowed))

    def _search_postgresql(
        self,
        pq: ProcessedQuery,
        *,
        target_madhhab: str | None,
        limit: int,
    ) -> list[LexicalSearchResult]:
        match_conditions = []
        score_terms = []

        # Expressions matching the indexed PostgreSQL GIN expression indexes (explicit regconfig)
        cfg_simple = literal_column("'simple'::regconfig")
        cfg_arabic = literal_column("'arabic'::regconfig")
        cfg_indonesian = literal_column("'indonesian'::regconfig")

        ar_orig_vec = func.to_tsvector(cfg_simple, Passage.original_arabic_text)
        ar_norm_simple_vec = func.to_tsvector(cfg_simple, Passage.normalized_search_text)
        ar_norm_stem_vec = func.to_tsvector(cfg_arabic, Passage.normalized_search_text)
        verified_id_text = case(
            (
                Passage.translation_verification_status == VerificationStatus.VERIFIED.value,
                func.coalesce(Passage.indonesian_translation, ""),
            ),
            else_="",
        )
        id_vec = func.to_tsvector(cfg_indonesian, verified_id_text)

        if pq.exact_arabic:
            # 1. Exact phrase matching against original_arabic_text (NO aggressive folding)
            exact_tsq = func.phraseto_tsquery(cfg_simple, pq.exact_arabic)
            exact_ts_cond = ar_orig_vec.op("@@")(exact_tsq)
            exact_sub_cond = Passage.original_arabic_text.contains(pq.unquoted_query)
            match_conditions.append(exact_ts_cond)
            match_conditions.append(exact_sub_cond)
            score_terms.append(
                case((exact_sub_cond, literal(2.0)), else_=literal(0.0))
                + case(
                    (exact_ts_cond, func.ts_rank_cd(ar_orig_vec, exact_tsq) * literal(1.5)),
                    else_=literal(0.0),
                )
            )

        if pq.normalized_arabic and not pq.is_exact_phrase:
            # 2. Broad normalized Arabic search (simple + arabic Snowball stemmer)
            norm_simple_tsq = func.plainto_tsquery(cfg_simple, pq.normalized_arabic)
            norm_stem_tsq = func.plainto_tsquery(cfg_arabic, pq.normalized_arabic)
            norm_simple_cond = ar_norm_simple_vec.op("@@")(norm_simple_tsq)
            norm_stem_cond = ar_norm_stem_vec.op("@@")(norm_stem_tsq)
            match_conditions.append(norm_simple_cond)
            match_conditions.append(norm_stem_cond)
            score_terms.append(
                case(
                    (
                        norm_simple_cond,
                        func.ts_rank_cd(ar_norm_simple_vec, norm_simple_tsq) * literal(1.0),
                    ),
                    else_=literal(0.0),
                )
                + case(
                    (
                        norm_stem_cond,
                        func.ts_rank_cd(ar_norm_stem_vec, norm_stem_tsq) * literal(0.6),
                    ),
                    else_=literal(0.0),
                )
            )

        if pq.normalized_indonesian:
            # 3. Indonesian search strictly against verified translations
            if pq.is_exact_phrase:
                id_tsq = func.phraseto_tsquery(cfg_indonesian, pq.normalized_indonesian)
                id_cond = id_vec.op("@@")(id_tsq)
                match_conditions.append(id_cond)
                score_terms.append(
                    case(
                        (id_cond, func.ts_rank_cd(id_vec, id_tsq) * literal(1.5)),
                        else_=literal(0.0),
                    )
                )
            else:
                id_tsq = func.plainto_tsquery(cfg_indonesian, pq.normalized_indonesian)
                id_cond = id_vec.op("@@")(id_tsq)
                match_conditions.append(id_cond)
                score_terms.append(
                    case(
                        (id_cond, func.ts_rank_cd(id_vec, id_tsq) * literal(1.0)),
                        else_=literal(0.0),
                    )
                )

        if not match_conditions:
            return []

        total_score = score_terms[0]
        for term in score_terms[1:]:
            total_score = total_score + term

        stmt = select(
            Passage,
            cast(total_score, String).label("_score_str"),
            func.coalesce(Passage.madhhab, Book.madhhab, Source.madhhab).label("_eff_madhhab"),
        )
        stmt = apply_public_passage_eligibility(stmt)
        stmt = self._apply_madhhab_filter(stmt, target_madhhab)
        stmt = stmt.where(or_(*match_conditions))
        stmt = stmt.order_by(total_score.desc(), Passage.created_at.desc()).limit(limit)

        rows = self._db.execute(stmt).all()
        results: list[LexicalSearchResult] = []
        for passage, score_str, eff_madhhab in rows:
            score = round(float(score_str or 0.0), 6)
            match_types = self._classify_match_types(pq, passage, is_pg=True)
            translation, trans_verified = verified_translation_or_none(passage)
            results.append(
                LexicalSearchResult(
                    passage_id=passage.id,
                    score=score,
                    match_types=match_types,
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
        pq: ProcessedQuery,
        *,
        target_madhhab: str | None,
        limit: int,
    ) -> list[LexicalSearchResult]:
        """Minimal SQLite fallback strictly for local unit tests without PostgreSQL."""
        stmt = select(
            Passage,
            func.coalesce(Passage.madhhab, Book.madhhab, Source.madhhab).label("_eff_madhhab"),
        )
        stmt = apply_public_passage_eligibility(stmt)
        stmt = self._apply_madhhab_filter(stmt, target_madhhab)
        rows = self._db.execute(stmt).all()

        scored: list[LexicalSearchResult] = []
        for passage, eff_madhhab in rows:
            score = 0.0
            match_types: list[str] = []
            exact_doc_ar = normalize_arabic_exact(passage.original_arabic_text)
            translation, trans_verified = verified_translation_or_none(passage)
            norm_id_doc = (
                normalize_indonesian_search_text(translation) if trans_verified and translation else ""
            )

            if pq.exact_arabic and pq.exact_arabic in exact_doc_ar:
                score += 2.0
                match_types.append("sqlite_fallback_exact_arabic")
            elif pq.normalized_arabic and not pq.is_exact_phrase:
                if pq.normalized_arabic in passage.normalized_search_text:
                    score += 1.0
                    match_types.append("sqlite_fallback_normalized_arabic")
                else:
                    tokens = pq.normalized_arabic.split()
                    hits = sum(1 for t in tokens if t in passage.normalized_search_text.split())
                    if hits > 0:
                        score += 0.5 * (hits / len(tokens))
                        match_types.append("sqlite_fallback_normalized_arabic_tokens")

            if pq.normalized_indonesian and norm_id_doc:
                if pq.normalized_indonesian in norm_id_doc:
                    score += 1.5 if pq.is_exact_phrase else 1.0
                    match_types.append("sqlite_fallback_indonesian_phrase")
                elif not pq.is_exact_phrase:
                    tokens = pq.normalized_indonesian.split()
                    hits = sum(1 for t in tokens if t in norm_id_doc.split())
                    if hits > 0:
                        score += 0.5 * (hits / len(tokens))
                        match_types.append("sqlite_fallback_indonesian_tokens")

            if score > 0.0:
                scored.append(
                    LexicalSearchResult(
                        passage_id=passage.id,
                        score=round(score, 6),
                        match_types=tuple(match_types),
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

        scored.sort(key=lambda r: r.score, reverse=True)
        return scored[:limit]

    @staticmethod
    def _classify_match_types(
        pq: ProcessedQuery,
        passage: Passage,
        *,
        is_pg: bool,
    ) -> tuple[str, ...]:
        types: list[str] = []
        if not is_pg:
            return tuple(types)
        if pq.exact_arabic:
            if pq.unquoted_query in passage.original_arabic_text:
                types.append("exact_arabic_phrase")
            elif pq.exact_arabic in normalize_arabic_exact(passage.original_arabic_text):
                types.append("exact_arabic_diacritics_stripped")
        if pq.normalized_arabic and not pq.is_exact_phrase:
            if pq.normalized_arabic in passage.normalized_search_text:
                types.append("normalized_arabic_phrase")
            else:
                types.append("normalized_arabic_fts")
        translation, trans_verified = verified_translation_or_none(passage)
        if pq.normalized_indonesian and trans_verified and translation:
            types.append("indonesian_fts")
        return tuple(types) or ("lexical_fts",)
