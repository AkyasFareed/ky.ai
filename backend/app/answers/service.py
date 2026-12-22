"""Retrieval-first Grounded AI Answer Service with strict citation integrity."""

import time

from sqlalchemy.orm import Session

from app.answers.gemini_client import (
    AnswerGenerationError,
    AnswerGeneratorProvider,
    GeminiAnswerProvider,
)
from app.answers.policy import (
    assess_high_stakes,
    build_grounded_prompt,
    detect_ikhtilaf,
    get_non_mufti_disclaimer,
)
from app.answers.verifier import build_db_citation_card, verify_generated_answer
from app.retrieval.embeddings import EmbeddingProvider
from app.retrieval.hybrid import HybridRetrievalEngine
from app.schemas.answers import AnswerAskRequest, AnswerAskResponse

_ABSTAIN_NO_EVIDENCE_ID = (
    "Tidak ditemukan rujukan yang cukup dari sumber terverifikasi dan berlisensi "
    "untuk menjawab pertanyaan ini secara bertanggung jawab."
)
_ABSTAIN_NO_EVIDENCE_AR = (
    "لم يتم العثور على دليل كافٍ من المصادر الموثّقة والمرخّصة للإجابة عن هذا السؤال بأمانة علمية."
)
_ABSTAIN_UNGROUNDED_ID = (
    "Jawaban yang dihasilkan tidak memiliki dukungan sitasi yang valid dari rujukan "
    "terverifikasi, sehingga sistem memilih untuk tidak menampilkan jawaban."
)
_ABSTAIN_UNGROUNDED_AR = (
    "لم تستوفِ الإجابة شروط التوثيق الصارمة من المصادر المسترجعة، لذا امتنع النظام عن عرضها."
)
_ABSTAIN_PROVIDER_UNAVAILABLE_ID = (
    "Layanan sintesis jawaban AI sedang tidak tersedia. Silakan telaah langsung "
    "rujukan terverifikasi di bawah ini."
)
_ABSTAIN_PROVIDER_UNAVAILABLE_AR = (
    "خدمة صياغة الإجابة غير متاحة حاليًا. يُرجى مراجعة المصادر الموثّقة أدناه مباشرة."
)


def _resolve_display_language(language_preference: str, detected_language: str) -> str:
    if language_preference == "ar":
        return "ar"
    if language_preference == "id":
        return "id"
    return "ar" if detected_language == "ar" else "id"


class GroundedAnswerService:
    """Coordinates retrieval-first grounded answering with post-generation verification."""

    def __init__(
        self,
        db: Session,
        *,
        embedding_provider: EmbeddingProvider | None = None,
        answer_provider: AnswerGeneratorProvider | None = None,
    ) -> None:
        self._db = db
        self._retrieval = HybridRetrievalEngine(db, embedding_provider=embedding_provider)
        self._answer_provider: AnswerGeneratorProvider = (
            answer_provider or GeminiAnswerProvider()
        )

    def ask(self, payload: AnswerAskRequest) -> AnswerAskResponse:
        t_start = time.perf_counter()
        timings: dict[str, float] = {}

        # 1. Retrieval-first (strictly verified + licensed public passages)
        t_ret = time.perf_counter()
        retrieval_resp = self._retrieval.search(
            payload.question,
            madhhab=payload.madhhab,
            include_all_madhhabs=payload.include_all_madhhabs,
            limit=payload.max_sources,
            use_semantic=payload.use_semantic,
        )
        timings["retrieval_ms"] = round((time.perf_counter() - t_ret) * 1000, 2)

        display_lang = _resolve_display_language(
            payload.language_preference,
            retrieval_resp.query.language,
        )
        requires_escalation, escalation_notice, _categories = assess_high_stakes(
            payload.question,
            language=display_lang,
        )
        disclaimer = get_non_mufti_disclaimer(language=display_lang)

        # 2. Strict abstention gate: NEVER call LLM when evidence is missing/insufficient
        if not retrieval_resp.results or retrieval_resp.evidence_status == "insufficient_evidence":
            timings["generation_ms"] = 0.0
            timings["verification_ms"] = 0.0
            timings["total_ms"] = round((time.perf_counter() - t_start) * 1000, 2)
            return AnswerAskResponse(
                question=retrieval_resp.query.raw_query,
                detected_language=retrieval_resp.query.language,
                madhhab_filter=retrieval_resp.madhhab_filter,
                include_all_madhhabs=retrieval_resp.include_all_madhhabs,
                status="abstained",
                confidence_level="none",
                answer_indonesian=None,
                answer_arabic=None,
                claims=[],
                citations=[],
                ikhtilaf_detected=False,
                madhhabs_represented=[],
                citation_coverage=0.0,
                requires_scholar_escalation=requires_escalation,
                escalation_notice=escalation_notice,
                disclaimer=disclaimer,
                abstention_reason=(
                    _ABSTAIN_NO_EVIDENCE_AR if display_lang == "ar" else _ABSTAIN_NO_EVIDENCE_ID
                ),
                stage_timings_ms=timings,
            )

        # 3. Build injection-safe XML prompt & invoke answer generator
        system_instruction, user_prompt = build_grounded_prompt(
            question=payload.question,
            evidence_items=retrieval_resp.results,
            madhhab_filter=retrieval_resp.madhhab_filter,
            include_all_madhhabs=retrieval_resp.include_all_madhhabs,
            language_preference=payload.language_preference,
        )

        t_gen = time.perf_counter()
        try:
            generated = self._answer_provider.generate_answer(
                system_instruction=system_instruction,
                user_prompt=user_prompt,
            )
        except AnswerGenerationError:
            timings["generation_ms"] = round((time.perf_counter() - t_gen) * 1000, 2)
            timings["verification_ms"] = 0.0
            timings["total_ms"] = round((time.perf_counter() - t_start) * 1000, 2)
            ikhtilaf, madhhabs = detect_ikhtilaf(retrieval_resp.results)
            return AnswerAskResponse(
                question=retrieval_resp.query.raw_query,
                detected_language=retrieval_resp.query.language,
                madhhab_filter=retrieval_resp.madhhab_filter,
                include_all_madhhabs=retrieval_resp.include_all_madhhabs,
                status="abstained",
                confidence_level="none",
                answer_indonesian=None,
                answer_arabic=None,
                claims=[],
                citations=[build_db_citation_card(item) for item in retrieval_resp.results],
                ikhtilaf_detected=ikhtilaf,
                madhhabs_represented=madhhabs,
                citation_coverage=0.0,
                requires_scholar_escalation=requires_escalation,
                escalation_notice=escalation_notice,
                disclaimer=disclaimer,
                abstention_reason=(
                    _ABSTAIN_PROVIDER_UNAVAILABLE_AR
                    if display_lang == "ar"
                    else _ABSTAIN_PROVIDER_UNAVAILABLE_ID
                ),
                stage_timings_ms=timings,
            )
        timings["generation_ms"] = round((time.perf_counter() - t_gen) * 1000, 2)

        # 4. Post-generation Citation Integrity Guard
        t_ver = time.perf_counter()
        verification = verify_generated_answer(generated, retrieval_resp.results)
        timings["verification_ms"] = round((time.perf_counter() - t_ver) * 1000, 2)
        timings["total_ms"] = round((time.perf_counter() - t_start) * 1000, 2)

        cited_ids = {c.passage_id for c in verification.citations}
        cited_evidence = [r for r in retrieval_resp.results if r.passage_id in cited_ids]
        ikhtilaf_detected, madhhabs_represented = detect_ikhtilaf(
            cited_evidence if cited_evidence else retrieval_resp.results
        )

        # If LLM emitted zero verifiable claims / citations, abstain honestly rather than hallucinate
        if not verification.has_grounded_support:
            return AnswerAskResponse(
                question=retrieval_resp.query.raw_query,
                detected_language=retrieval_resp.query.language,
                madhhab_filter=retrieval_resp.madhhab_filter,
                include_all_madhhabs=retrieval_resp.include_all_madhhabs,
                status="abstained",
                confidence_level="none",
                answer_indonesian=None,
                answer_arabic=None,
                claims=verification.claims,
                citations=[],
                ikhtilaf_detected=ikhtilaf_detected,
                madhhabs_represented=madhhabs_represented,
                citation_coverage=verification.citation_coverage,
                requires_scholar_escalation=requires_escalation,
                escalation_notice=escalation_notice,
                disclaimer=disclaimer,
                abstention_reason=(
                    _ABSTAIN_UNGROUNDED_AR if display_lang == "ar" else _ABSTAIN_UNGROUNDED_ID
                ),
                stage_timings_ms=timings,
            )

        # Determine final status & confidence based on retrieval quality + citation coverage
        if (
            retrieval_resp.evidence_status == "sufficient"
            and verification.citation_coverage >= 1.0
        ):
            status_val = "answered"
            confidence_val = "high"
        elif (
            retrieval_resp.evidence_status == "sufficient"
            and verification.citation_coverage >= 0.5
        ):
            status_val = "low_confidence"
            confidence_val = "medium"
        else:
            status_val = "low_confidence"
            confidence_val = "low"

        return AnswerAskResponse(
            question=retrieval_resp.query.raw_query,
            detected_language=retrieval_resp.query.language,
            madhhab_filter=retrieval_resp.madhhab_filter,
            include_all_madhhabs=retrieval_resp.include_all_madhhabs,
            status=status_val,
            confidence_level=confidence_val,
            answer_indonesian=generated.answer_indonesian,
            answer_arabic=generated.answer_arabic,
            claims=verification.claims,
            citations=verification.citations,
            ikhtilaf_detected=ikhtilaf_detected,
            madhhabs_represented=madhhabs_represented,
            citation_coverage=verification.citation_coverage,
            requires_scholar_escalation=requires_escalation,
            escalation_notice=escalation_notice,
            disclaimer=disclaimer,
            abstention_reason=None,
            stage_timings_ms=timings,
        )
