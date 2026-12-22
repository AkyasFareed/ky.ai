"""Reproducible IR evaluation metrics, harness, and provisional synthetic suite.

IMPORTANT DISCLAIMER:
The provisional evaluation fixtures in this module are strictly SYNTHETIC
placeholder passages created for deterministic software testing and pipeline
regression checks. They do NOT represent real classical fiqh scholarship and
must NEVER be cited as real fiqh retrieval quality benchmarks.
"""

import hashlib
import math
import uuid
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from typing import Literal

from sqlalchemy.orm import Session

from app.models.book import Book, Edition, Volume
from app.models.enums import LicenseStatus, Madhhab, SourceType, VerificationStatus
from app.models.knowledge import Page, Passage, PassagePage
from app.models.source import Source
from app.retrieval.hybrid import EvidenceStatus, HybridRetrievalEngine
from app.retrieval.normalization import normalize_arabic_search_text

QueryCategory = Literal[
    "indonesian",
    "arabic",
    "id_to_ar",
    "ar_to_id",
    "exact_quote",
    "technical_fiqh_term",
    "shafii_specific",
    "cross_madhhab",
    "ambiguous",
    "insufficient_evidence",
]

ALL_QUERY_CATEGORIES: tuple[QueryCategory, ...] = (
    "indonesian",
    "arabic",
    "id_to_ar",
    "ar_to_id",
    "exact_quote",
    "technical_fiqh_term",
    "shafii_specific",
    "cross_madhhab",
    "ambiguous",
    "insufficient_evidence",
)

SYNTHETIC_EVAL_DISCLAIMER = (
    "PROVISIONAL SYNTHETIC EVALUATION ONLY: Metrics are computed over synthetic "
    "placeholder passages to verify retrieval pipeline mechanics and must NOT "
    "be interpreted as real classical fiqh retrieval accuracy."
)


# ---------------------------------------------------------------------------
# Pure, deterministic IR metric functions
# ---------------------------------------------------------------------------


def recall_at_k[T](
    retrieved_ids: Sequence[T],
    relevant_ids: set[T] | frozenset[T],
    k: int,
) -> float:
    """Fraction of relevant items found in the top-k retrieved results."""
    if k <= 0 or not relevant_ids:
        return 0.0
    top_k = set(retrieved_ids[:k])
    hits = len(top_k.intersection(relevant_ids))
    return round(hits / len(relevant_ids), 6)


def precision_at_k[T](
    retrieved_ids: Sequence[T],
    relevant_ids: set[T] | frozenset[T],
    k: int,
) -> float:
    """Fraction of the top-k retrieved slots that are relevant."""
    if k <= 0:
        return 0.0
    top_k = list(retrieved_ids[:k])
    if not top_k:
        return 0.0
    hits = sum(1 for item in top_k if item in relevant_ids)
    return round(hits / k, 6)


def mrr_at_k[T](
    retrieved_ids: Sequence[T],
    relevant_ids: set[T] | frozenset[T],
    k: int,
) -> float:
    """Mean Reciprocal Rank (single-query RR@k) of the first relevant result."""
    if k <= 0 or not relevant_ids:
        return 0.0
    for rank, item in enumerate(retrieved_ids[:k], start=1):
        if item in relevant_ids:
            return round(1.0 / rank, 6)
    return 0.0


def ndcg_at_k[T](
    retrieved_ids: Sequence[T],
    relevance: Mapping[T, float] | set[T] | frozenset[T],
    k: int,
) -> float:
    """Normalized Discounted Cumulative Gain at rank k (supports binary or graded relevance)."""
    if k <= 0:
        return 0.0
    grades: dict[T, float] = (
        {item: float(score) for item, score in relevance.items() if score > 0}
        if isinstance(relevance, Mapping)
        else {item: 1.0 for item in relevance}
    )
    if not grades:
        return 0.0

    dcg = 0.0
    for rank, item in enumerate(retrieved_ids[:k], start=1):
        rel = grades.get(item, 0.0)
        if rel > 0.0:
            dcg += (2.0**rel - 1.0) / math.log2(rank + 1)

    ideal_rels = sorted(grades.values(), reverse=True)[:k]
    idcg = sum(
        (2.0**rel - 1.0) / math.log2(rank + 1)
        for rank, rel in enumerate(ideal_rels, start=1)
    )
    if idcg == 0.0:
        return 0.0
    return round(dcg / idcg, 6)


def compute_abstention_accuracy(
    expected_abstentions: Sequence[bool],
    actual_abstentions: Sequence[bool],
) -> float:
    """Fraction of queries where abstention decision matched ground truth."""
    if not expected_abstentions or len(expected_abstentions) != len(actual_abstentions):
        return 0.0
    correct = sum(
        1
        for exp, act in zip(expected_abstentions, actual_abstentions, strict=True)
        if exp == act
    )
    return round(correct / len(expected_abstentions), 6)


# ---------------------------------------------------------------------------
# Evaluation harness structures & runner
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class EvaluationCase:
    """Single labeled evaluation query with expected relevant passages or abstention."""

    case_id: str
    category: QueryCategory
    query: str
    relevant_passage_ids: frozenset[uuid.UUID] = field(default_factory=frozenset)
    relevance_grades: dict[uuid.UUID, float] = field(default_factory=dict)
    madhhab: str | None = None
    include_all_madhhabs: bool = False
    expect_abstention: bool = False
    notes: str = ""


@dataclass(frozen=True)
class CaseEvaluationResult:
    """Evaluation outcome for a single query case."""

    case_id: str
    category: QueryCategory
    query: str
    evidence_status: EvidenceStatus
    expected_abstention: bool
    actual_abstention: bool
    abstention_correct: bool
    recall_at_5: float | None
    recall_at_10: float | None
    precision_at_5: float | None
    mrr_at_10: float | None
    ndcg_at_10: float | None
    stage_timings_ms: dict[str, float]
    retrieved_passage_ids: tuple[uuid.UUID, ...]


@dataclass(frozen=True)
class EvaluationReport:
    """Aggregated reproducible evaluation report across a query suite."""

    suite_name: str
    is_synthetic: bool
    disclaimer: str
    config_version: str
    total_cases: int
    answerable_cases: int
    abstention_cases: int
    mean_recall_at_5: float
    mean_recall_at_10: float
    mean_precision_at_5: float
    mean_mrr_at_10: float
    mean_ndcg_at_10: float
    abstention_accuracy: float
    mean_stage_timings_ms: dict[str, float]
    per_category_summary: dict[str, dict[str, float | int]]
    case_results: list[CaseEvaluationResult]


class RetrievalEvaluator:
    """Runs an evaluation suite against HybridRetrievalEngine and aggregates IR metrics."""

    def evaluate(
        self,
        engine: HybridRetrievalEngine,
        cases: Sequence[EvaluationCase],
        *,
        suite_name: str = "provisional-synthetic-suite-v1",
        is_synthetic: bool = True,
        use_semantic: bool = True,
        limit: int = 10,
    ) -> EvaluationReport:
        case_results: list[CaseEvaluationResult] = []
        config_version = "unknown"

        for case in cases:
            resp = engine.search(
                case.query,
                madhhab=case.madhhab,
                include_all_madhhabs=case.include_all_madhhabs,
                limit=limit,
                use_semantic=use_semantic,
            )
            config_version = resp.config_version
            retrieved_ids = tuple(item.passage_id for item in resp.results)
            actual_abstention = resp.evidence_status == "insufficient_evidence"
            abstention_ok = actual_abstention == case.expect_abstention

            if case.expect_abstention or not case.relevant_passage_ids:
                r5 = r10 = p5 = mrr10 = ndcg10 = None
            else:
                grades: Mapping[uuid.UUID, float] | frozenset[uuid.UUID] = (
                    case.relevance_grades if case.relevance_grades else case.relevant_passage_ids
                )
                r5 = recall_at_k(retrieved_ids, case.relevant_passage_ids, 5)
                r10 = recall_at_k(retrieved_ids, case.relevant_passage_ids, 10)
                p5 = precision_at_k(retrieved_ids, case.relevant_passage_ids, 5)
                mrr10 = mrr_at_k(retrieved_ids, case.relevant_passage_ids, 10)
                ndcg10 = ndcg_at_k(retrieved_ids, grades, 10)

            case_results.append(
                CaseEvaluationResult(
                    case_id=case.case_id,
                    category=case.category,
                    query=case.query,
                    evidence_status=resp.evidence_status,
                    expected_abstention=case.expect_abstention,
                    actual_abstention=actual_abstention,
                    abstention_correct=abstention_ok,
                    recall_at_5=r5,
                    recall_at_10=r10,
                    precision_at_5=p5,
                    mrr_at_10=mrr10,
                    ndcg_at_10=ndcg10,
                    stage_timings_ms=dict(resp.stage_timings_ms),
                    retrieved_passage_ids=retrieved_ids,
                )
            )

        answerable = [r for r in case_results if r.recall_at_5 is not None]
        abstention_only = [r for r in case_results if r.expected_abstention]

        def _mean(values: Sequence[float | None]) -> float:
            present = [v for v in values if v is not None]
            if not present:
                return 0.0
            return round(sum(present) / len(present), 6)

        # Aggregate mean stage latencies across all evaluated queries
        stage_totals: dict[str, list[float]] = {}
        for r in case_results:
            for stage, ms in r.stage_timings_ms.items():
                stage_totals.setdefault(stage, []).append(ms)
        mean_timings = {
            stage: round(sum(vals) / len(vals), 3) for stage, vals in stage_totals.items()
        }

        # Per-category summary
        by_cat: dict[str, list[CaseEvaluationResult]] = {}
        for r in case_results:
            by_cat.setdefault(r.category, []).append(r)

        per_category: dict[str, dict[str, float | int]] = {}
        for cat, items in by_cat.items():
            per_category[cat] = {
                "count": len(items),
                "mean_recall_at_5": _mean([i.recall_at_5 for i in items]),
                "mean_recall_at_10": _mean([i.recall_at_10 for i in items]),
                "mean_precision_at_5": _mean([i.precision_at_5 for i in items]),
                "mean_mrr_at_10": _mean([i.mrr_at_10 for i in items]),
                "mean_ndcg_at_10": _mean([i.ndcg_at_10 for i in items]),
                "abstention_accuracy": compute_abstention_accuracy(
                    [i.expected_abstention for i in items],
                    [i.actual_abstention for i in items],
                ),
            }

        return EvaluationReport(
            suite_name=suite_name,
            is_synthetic=is_synthetic,
            disclaimer=SYNTHETIC_EVAL_DISCLAIMER if is_synthetic else "",
            config_version=config_version,
            total_cases=len(case_results),
            answerable_cases=len(answerable),
            abstention_cases=len(abstention_only),
            mean_recall_at_5=_mean([r.recall_at_5 for r in answerable]),
            mean_recall_at_10=_mean([r.recall_at_10 for r in answerable]),
            mean_precision_at_5=_mean([r.precision_at_5 for r in answerable]),
            mean_mrr_at_10=_mean([r.mrr_at_10 for r in answerable]),
            mean_ndcg_at_10=_mean([r.ndcg_at_10 for r in answerable]),
            abstention_accuracy=compute_abstention_accuracy(
                [r.expected_abstention for r in case_results],
                [r.actual_abstention for r in case_results],
            ),
            mean_stage_timings_ms=mean_timings,
            per_category_summary=per_category,
            case_results=case_results,
        )


# ---------------------------------------------------------------------------
# Provisional SYNTHETIC evaluation corpus & 10-category query suite
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class SyntheticEvalCorpus:
    """IDs of seeded SYNTHETIC passages for the provisional 10-category evaluation suite."""

    wudhu_shafii_id: uuid.UUID
    wudhu_hanafi_id: uuid.UUID
    tayammum_shafii_id: uuid.UUID
    istihadhah_shafii_id: uuid.UUID
    zakat_gold_shafii_id: uuid.UUID
    qunut_shafii_id: uuid.UUID
    all_passage_ids: tuple[uuid.UUID, ...]


def seed_provisional_synthetic_eval_corpus(db: Session) -> SyntheticEvalCorpus:
    """Seed clearly labeled SYNTHETIC passages for deterministic pipeline evaluation.

    WARNING: These records are synthetic placeholders and NOT real kitab passages.
    """
    src = Source(
        name="SYNTHETIC-PROVISIONAL-EVAL-SOURCE",
        source_type=SourceType.CLASSICAL_BOOK.value,
        institution_or_publisher="SYNTHETIC-TEST-PUBLISHER",
        license_status=LicenseStatus.APPROVED.value,
        verification_status=VerificationStatus.VERIFIED.value,
    )
    db.add(src)
    db.flush()

    book_s = Book(
        source_id=src.id,
        title_arabic="كتاب فقه شافعي اصطناعي للتقييم",
        title_latin="SYNTHETIC Shafi'i Eval Kitab",
        author_latin="SYNTHETIC Author",
        madhhab=Madhhab.SHAFII.value,
        verification_status=VerificationStatus.VERIFIED.value,
    )
    book_h = Book(
        source_id=src.id,
        title_arabic="كتاب فقه حنفي اصطناعي للتقييم",
        title_latin="SYNTHETIC Hanafi Eval Kitab",
        author_latin="SYNTHETIC Author",
        madhhab=Madhhab.HANAFI.value,
        verification_status=VerificationStatus.VERIFIED.value,
    )
    db.add_all([book_s, book_h])
    db.flush()

    ed_s = Edition(
        book_id=book_s.id,
        edition_identifier="synthetic-eval-ed-shafii",
        edition_fingerprint=hashlib.sha256(b"synthetic-eval-ed-shafii").hexdigest(),
        publisher="SYNTHETIC Press",
        license_status=LicenseStatus.APPROVED.value,
        verification_status=VerificationStatus.VERIFIED.value,
    )
    ed_h = Edition(
        book_id=book_h.id,
        edition_identifier="synthetic-eval-ed-hanafi",
        edition_fingerprint=hashlib.sha256(b"synthetic-eval-ed-hanafi").hexdigest(),
        publisher="SYNTHETIC Press",
        license_status=LicenseStatus.APPROVED.value,
        verification_status=VerificationStatus.VERIFIED.value,
    )
    db.add_all([ed_s, ed_h])
    db.flush()

    vol_s = Volume(edition_id=ed_s.id, volume_number=1)
    vol_h = Volume(edition_id=ed_h.id, volume_number=1)
    db.add_all([vol_s, vol_h])
    db.flush()

    pg_s1 = Page(edition_id=ed_s.id, volume_id=vol_s.id, page_number=1, printed_page_label="1")
    pg_h1 = Page(edition_id=ed_h.id, volume_id=vol_h.id, page_number=1, printed_page_label="1")
    db.add_all([pg_s1, pg_h1])
    db.flush()

    def _make_passage(
        *,
        key: str,
        edition_id: uuid.UUID,
        volume_id: uuid.UUID,
        page_id: uuid.UUID,
        arabic: str,
        indonesian: str | None,
        madhhab: str,
    ) -> Passage:
        return Passage(
            source_id=src.id,
            edition_id=edition_id,
            volume_id=volume_id,
            page_id=page_id,
            original_arabic_text=arabic,
            normalized_search_text=normalize_arabic_search_text(arabic),
            indonesian_translation=indonesian,
            translation_verification_status=(
                VerificationStatus.VERIFIED.value if indonesian else VerificationStatus.PENDING.value
            ),
            text_transcription_verified=True,
            scholarly_attribution_verified=True,
            verification_status=VerificationStatus.VERIFIED.value,
            madhhab=madhhab,
            content_hash=hashlib.sha256(f"synthetic-eval-{key}".encode()).hexdigest(),
        )

    p_wudhu_s = _make_passage(
        key="wudhu-shafii",
        edition_id=ed_s.id,
        volume_id=vol_s.id,
        page_id=pg_s1.id,
        arabic="SYNTHETIC: شُرُوطُ الْوُضُوءِ الإِسْلَامُ وَالتَّمْيِيزُ وَالْمَاءُ الطَّهُورُ",
        indonesian="SYNTHETIC: Syarat wudhu meliputi Islam, tamyiz, dan air yang suci menyucikan.",
        madhhab=Madhhab.SHAFII.value,
    )
    p_wudhu_h = _make_passage(
        key="wudhu-hanafi",
        edition_id=ed_h.id,
        volume_id=vol_h.id,
        page_id=pg_h1.id,
        arabic="SYNTHETIC: شروط الوضوء عند الحنفية غسل الأعضاء الأربعة",
        indonesian="SYNTHETIC: Syarat wudhu menurut mazhab Hanafi mencakup membasuh empat anggota.",
        madhhab=Madhhab.HANAFI.value,
    )
    p_tayammum_s = _make_passage(
        key="tayammum-shafii",
        edition_id=ed_s.id,
        volume_id=vol_s.id,
        page_id=pg_s1.id,
        arabic="SYNTHETIC: التَّيَمُّمُ بِالتُّرَابِ الطَّاهِرِ عِنْدَ فَقْدِ الْمَاءِ",
        indonesian="SYNTHETIC: Tayammum dilakukan dengan debu suci ketika tidak ada air.",
        madhhab=Madhhab.SHAFII.value,
    )
    p_istihadhah_s = _make_passage(
        key="istihadhah-shafii",
        edition_id=ed_s.id,
        volume_id=vol_s.id,
        page_id=pg_s1.id,
        arabic="SYNTHETIC: الْمُسْتَحَاضَةُ تَتَوَضَّأُ لِكُلِّ فَرِيضَةٍ بَعْدَ دُخُولِ الْوَقْتِ",
        indonesian=(
            "SYNTHETIC: Wanita istihadhah berwudhu untuk setiap shalat fardhu "
            "setelah masuk waktu."
        ),
        madhhab=Madhhab.SHAFII.value,
    )
    p_zakat_s = _make_passage(
        key="zakat-gold-shafii",
        edition_id=ed_s.id,
        volume_id=vol_s.id,
        page_id=pg_s1.id,
        arabic="SYNTHETIC: نِصَابُ الذَّهَبِ عِشْرُونَ مِثْقَالاً وَفِيهِ رُبْعُ الْعُشْرِ",
        indonesian="SYNTHETIC: Nishab zakat emas dua puluh mitsqal dengan kadar seperempat puluh.",
        madhhab=Madhhab.SHAFII.value,
    )
    p_qunut_s = _make_passage(
        key="qunut-shafii",
        edition_id=ed_s.id,
        volume_id=vol_s.id,
        page_id=pg_s1.id,
        arabic="SYNTHETIC: يُسَنُّ الْقُنُوتُ فِي اعْتِدَالِ الرَّكْعَةِ الثَّانِيَةِ مِنَ الصُّبْحِ",
        indonesian=(
            "SYNTHETIC: Qunut subuh disunnahkan pada iktidal rakaat kedua "
            "menurut mazhab Syafii."
        ),
        madhhab=Madhhab.SHAFII.value,
    )

    passages = [
        p_wudhu_s,
        p_wudhu_h,
        p_tayammum_s,
        p_istihadhah_s,
        p_zakat_s,
        p_qunut_s,
    ]
    db.add_all(passages)
    db.flush()

    for idx, passage in enumerate(passages, start=1):
        db.add(
            PassagePage(
                passage_id=passage.id,
                page_id=passage.page_id,
                edition_id=passage.edition_id,
                volume_id=passage.volume_id,
                page_order=1,
                sequence_on_page=idx,
            )
        )

    db.commit()
    return SyntheticEvalCorpus(
        wudhu_shafii_id=p_wudhu_s.id,
        wudhu_hanafi_id=p_wudhu_h.id,
        tayammum_shafii_id=p_tayammum_s.id,
        istihadhah_shafii_id=p_istihadhah_s.id,
        zakat_gold_shafii_id=p_zakat_s.id,
        qunut_shafii_id=p_qunut_s.id,
        all_passage_ids=tuple(p.id for p in passages),
    )


def build_provisional_synthetic_eval_cases(
    corpus: SyntheticEvalCorpus,
) -> list[EvaluationCase]:
    """Build provisional SYNTHETIC evaluation cases covering all 10 query categories."""
    return [
        EvaluationCase(
            case_id="syn-01-indonesian",
            category="indonesian",
            query="syarat wudhu air suci",
            relevant_passage_ids=frozenset({corpus.wudhu_shafii_id}),
            notes="SYNTHETIC Indonesian query",
        ),
        EvaluationCase(
            case_id="syn-02-arabic",
            category="arabic",
            query="التيمم بالتراب الطاهر",
            relevant_passage_ids=frozenset({corpus.tayammum_shafii_id}),
            notes="SYNTHETIC Arabic query",
        ),
        EvaluationCase(
            case_id="syn-03-id-to-ar",
            category="id_to_ar",
            query="nishab zakat emas dua puluh mitsqal",
            relevant_passage_ids=frozenset({corpus.zakat_gold_shafii_id}),
            notes="SYNTHETIC Indonesian query targeting Arabic+verified ID passage",
        ),
        EvaluationCase(
            case_id="syn-04-ar-to-id",
            category="ar_to_id",
            query="نصاب الذهب",
            relevant_passage_ids=frozenset({corpus.zakat_gold_shafii_id}),
            notes="SYNTHETIC Arabic query retrieving passage with verified Indonesian translation",
        ),
        EvaluationCase(
            case_id="syn-05-exact-quote",
            category="exact_quote",
            query='"شُرُوطُ الْوُضُوءِ الإِسْلَامُ"',
            relevant_passage_ids=frozenset({corpus.wudhu_shafii_id}),
            notes="SYNTHETIC exact quoted Arabic phrase",
        ),
        EvaluationCase(
            case_id="syn-06-technical-fiqh-term",
            category="technical_fiqh_term",
            query="المستحاضة",
            relevant_passage_ids=frozenset({corpus.istihadhah_shafii_id}),
            notes="SYNTHETIC technical fiqh term",
        ),
        EvaluationCase(
            case_id="syn-07-shafii-specific",
            category="shafii_specific",
            query="qunut subuh iktidal rakaat kedua",
            relevant_passage_ids=frozenset({corpus.qunut_shafii_id}),
            madhhab="shafii",
            notes="SYNTHETIC Shafi'i-specific query",
        ),
        EvaluationCase(
            case_id="syn-08-cross-madhhab",
            category="cross_madhhab",
            query="شروط الوضوء",
            relevant_passage_ids=frozenset({corpus.wudhu_shafii_id, corpus.wudhu_hanafi_id}),
            include_all_madhhabs=True,
            notes="SYNTHETIC cross-madhhab comparison query",
        ),
        EvaluationCase(
            case_id="syn-09-ambiguous",
            category="ambiguous",
            query="air",
            relevant_passage_ids=frozenset({corpus.wudhu_shafii_id, corpus.tayammum_shafii_id}),
            notes="SYNTHETIC broad/ambiguous single-token query",
        ),
        EvaluationCase(
            case_id="syn-10-insufficient-evidence",
            category="insufficient_evidence",
            query="hukum derivatif kripto kuantum xyz999",
            relevant_passage_ids=frozenset(),
            expect_abstention=True,
            notes="SYNTHETIC out-of-corpus query expecting honest abstention",
        ),
    ]
