"""Ky.ai answer orchestration: classification, two answer modes, caching, usage.

Pipeline (Gemini is the ONLY LLM; no fallback provider):
1. Optional follow-up rewrite (history -> standalone question; history is data).
2. DB answer-cache lookup (standalone question + options + prompt versions +
   models + corpus fingerprint).
3. Classify: general_concept | ruling | high_stakes | out_of_scope (model JSON
   with deterministic keyword fallback and conservative overrides).
4. Retrieval-first. If evidence exists -> Mode B ``evidence_grounded`` with the
   strict Citation Integrity Guard (unchanged behaviour).
5. No/insufficient evidence:
   - general_concept -> Mode A ``general_explanation`` (labelled general AI
     explanation; post-generation citation guard; one strict regeneration;
     otherwise abstain).
   - ruling / high_stakes -> abstain (never answer rulings from model memory),
     optionally with a guarded, concept-only ``general_context`` (ruling only).
"""

import logging
import re
import time
import uuid
from collections.abc import Sequence
from typing import Any

from sqlalchemy.orm import Session

from app import cold_start_sec_ctx
from app.answers.classifier import Classification, classify_question
from app.answers.conversation import rewrite_followup
from app.answers.gemini_client import (
    AnswerBudgetExceededError,
    AnswerGenerationError,
    AnswerGeneratorProvider,
    LLMGroundedAnswerProvider,
)
from app.answers.guards import check_general_context, check_general_explanation
from app.answers.labels import evidence_label, evidence_level_for_citations
from app.answers.live_sources import DefaultLiveLookup, LiveLookup, LiveLookupResult
from app.answers.policy import (
    assess_high_stakes,
    build_grounded_prompt,
    detect_ikhtilaf,
    get_escalation_notice,
    get_non_mufti_disclaimer,
    sanitize_untrusted_text,
)
from app.answers.verifier import build_db_citation_card, verify_generated_answer
from app.core.config import Settings, get_settings
from app.llm.cache import AnswerCache, corpus_fingerprint, normalize_question_for_cache, sha256_key
from app.llm.config import LLMSettings, get_llm_settings
from app.llm.gemini import GeminiClient
from app.llm.prompts import (
    CLASSIFY_QUESTION,
    GENERAL_EXPLANATION,
    GENERAL_EXPLANATION_STRICT,
    REWRITE_FOLLOWUP,
    RULING_GENERAL_CONTEXT,
    PromptTemplate,
    grounded_prompt_ref,
)
from app.llm.provider import (
    LLMBudgetExceededError,
    LLMError,
    LLMRequest,
    StructuredLLMProvider,
)
from app.llm.usage import TrackedLLM, UsageTracker
from app.retrieval.embeddings import (
    CachingQueryEmbeddingProvider,
    EmbeddingProvider,
    GeminiEmbeddingProvider,
)
from app.retrieval.hybrid import HybridEvidenceItem, HybridRetrievalEngine, HybridSearchResponse
from app.retrieval.normalization import normalize_arabic_search_text
from app.retrieval.query_processor import process_query
from app.schemas.answers import (
    AnswerAskRequest,
    AnswerAskResponse,
    AnswerCitationRead,
    EvidenceLabelRead,
    LiveLookupRead,
    ModelInfoRead,
    RelatedDiscussionRead,
)

logger = logging.getLogger(__name__)

CACHE_SCHEMA_VERSION = "answers-v3"

# One fallback attempt on the lighter Gemini model when the answer model is overloaded.
_FALLBACK_RESERVE_SEC = 14.0
_FALLBACK_MIN_SEC = 8.0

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
_SERVICE_UNAVAILABLE_ID = (
    "Layanan AI Ky.ai (Gemini) sedang tidak tersedia, sehingga penjelasan belum bisa "
    "dibuat. Silakan coba beberapa saat lagi."
)
_SERVICE_UNAVAILABLE_AR = "خدمة الذكاء الاصطناعي في Ky.ai غير متاحة حاليًا. يُرجى المحاولة لاحقًا."
_BUDGET_EXHAUSTED_ID = (
    "Kuota harian layanan AI Ky.ai sudah habis. Silakan coba lagi besok, atau telaah "
    "langsung rujukan terverifikasi yang tersedia."
)
_BUDGET_EXHAUSTED_AR = "انتهت الحصة اليومية لخدمة الذكاء الاصطناعي في Ky.ai. يُرجى المحاولة غدًا."
_GUARD_FAILED_ID = (
    "Penjelasan umum tidak ditampilkan karena tidak lolos pemeriksaan keamanan "
    "(terdeteksi pola yang menyerupai kutipan kitab/sitasi). Silakan tanyakan kepada "
    "ustadz atau telaah kitab mu'tabar."
)
_GUARD_FAILED_AR = (
    "لم يُعرض الشرح العام لأنه لم يجتز فحص الأمان (ظهرت فيه صيغ تشبه النقل من الكتب). "
    "يُرجى سؤال أهل العلم."
)
_OUT_OF_SCOPE_ID = (
    "Pertanyaan ini berada di luar cakupan Ky.ai, asisten rujukan ilmu keislaman."
)
_OUT_OF_SCOPE_AR = "هذا السؤال خارج نطاق Ky.ai، المساعد المرجعي في العلوم الإسلامية."
_UNSAFE_ID = (
    "Ky.ai tidak dapat membantu permintaan yang mengarah pada kekerasan, kebencian, "
    "pengkafiran individu, atau tindakan yang melanggar hukum."
)
_UNSAFE_AR = "لا يمكن لـ Ky.ai المساعدة في طلبات تدعو إلى العنف أو الكراهية أو التكفير أو الأذى."

_INSTITUTION_CLAIM_RE = re.compile(
    r"\b(fatwa\s+(resmi\s+)?(NU|PBNU|Nahdlatul)|keputusan\s+(resmi\s+)?(NU|PBNU|Nahdlatul|"
    r"bahtsul\s+masail)|fatwa\s+lembaga)\b",
    re.IGNORECASE,
)
_INSTITUTIONAL_TYPES = frozenset({"bahtsul_masail", "institutional_fatwa"})


def _resolve_display_language(language_preference: str, detected_language: str) -> str:
    if language_preference == "ar":
        return "ar"
    if language_preference == "id":
        return "id"
    return "ar" if detected_language == "ar" else "id"


def _pick(lang: str, id_text: str, ar_text: str) -> str:
    return ar_text if lang == "ar" else id_text


def _group_by_madhhab(citations: Sequence[AnswerCitationRead]) -> dict[str, list[uuid.UUID]]:
    grouped: dict[str, list[uuid.UUID]] = {}
    for c in citations:
        grouped.setdefault(c.madhhab or "unspecified", []).append(c.passage_id)
    return grouped


def _sort_by_madhhab(citations: list[AnswerCitationRead]) -> list[AnswerCitationRead]:
    order: dict[str, int] = {}
    for c in citations:
        order.setdefault(c.madhhab or "unspecified", len(order))
    return sorted(citations, key=lambda c: order[c.madhhab or "unspecified"])


class GroundedAnswerService:
    """Coordinates classification, retrieval-first answering, Mode A, caching and usage."""

    def __init__(
        self,
        db: Session,
        *,
        embedding_provider: EmbeddingProvider | None = None,
        answer_provider: AnswerGeneratorProvider | None = None,
        llm: StructuredLLMProvider | None = None,
        settings: Settings | None = None,
        llm_settings: LLMSettings | None = None,
        usage_tracker: UsageTracker | None = None,
        live_lookup: LiveLookup | None = None,
    ) -> None:
        self._db = db
        self._settings = settings or get_settings()
        self._cfg = llm_settings or get_llm_settings()
        self._tracker = usage_tracker or UsageTracker(db, self._cfg)
        inner_llm: StructuredLLMProvider = llm or GeminiClient(self._settings, self._cfg)
        self._llm = TrackedLLM(inner_llm, self._tracker)

        core_answer_model = self._settings.GEMINI_ANSWER_MODEL.strip()
        self.answer_model = (self._cfg.GEMINI_GROUNDED_MODEL or core_answer_model).strip()
        self.general_model = (self._cfg.GEMINI_GENERAL_MODEL or core_answer_model).strip()
        # One reported fallback attempt on the other Gemini model (never another provider).
        if core_answer_model != self.answer_model:
            self.fallback_model: str | None = core_answer_model
            self._fallback_thinking = self._cfg.GEMINI_ANSWER_THINKING_LEVEL
        elif self.general_model != self.answer_model:
            self.fallback_model = self.general_model
            self._fallback_thinking = None
        else:
            self.fallback_model = None
            self._fallback_thinking = None
        self.classifier_model = self._cfg.GEMINI_CLASSIFIER_MODEL.strip()

        base_embedder = embedding_provider or GeminiEmbeddingProvider(self._settings)
        if live_lookup is not None:
            self._live: LiveLookup | None = live_lookup
        elif self._cfg.LLM_LIVE_LOOKUP_ENABLED and self._settings.SHAMELA_MCP_ENABLED:
            self._live = DefaultLiveLookup(db, embedding_provider=base_embedder)
        else:
            self._live = None
        self._skip_cache_store = False
        self.embedder = CachingQueryEmbeddingProvider(
            base_embedder,
            db,
            ttl_sec=self._cfg.LLM_QUERY_EMBEDDING_CACHE_TTL_SEC,
            enabled=self._cfg.LLM_QUERY_EMBEDDING_CACHE_ENABLED,
            usage_tracker=self._tracker,
        )
        self._retrieval = HybridRetrievalEngine(db, embedding_provider=self.embedder)
        self._answer_provider: AnswerGeneratorProvider = answer_provider or (
            LLMGroundedAnswerProvider(
                self._llm,
                model=self.answer_model,
                timeout_sec=min(self._settings.GEMINI_ANSWER_TIMEOUT_SEC, self._cfg.GEMINI_GROUNDED_ATTEMPT_TIMEOUT_SEC),
                thinking_level=(
                    self._cfg.GEMINI_GROUNDED_THINKING_LEVEL
                    if self._cfg.GEMINI_GROUNDED_MODEL
                    else self._cfg.GEMINI_ANSWER_THINKING_LEVEL
                ),
            )
        )
        self._deadline: float | None = None
        self._cache = AnswerCache(
            db,
            ttl_sec=self._cfg.LLM_ANSWER_CACHE_TTL_SEC,
            enabled=self._cfg.LLM_ANSWER_CACHE_ENABLED,
        )

    @property
    def llm_calls(self):
        return self._llm.calls

    # ------------------------------------------------------------------
    def _prompt_versions(self) -> dict[str, str]:
        return {
            "classify": CLASSIFY_QUESTION.ref,
            "rewrite": REWRITE_FOLLOWUP.ref,
            "general": GENERAL_EXPLANATION.ref,
            "general_strict": GENERAL_EXPLANATION_STRICT.ref,
            "context": RULING_GENERAL_CONTEXT.ref,
            "grounded": grounded_prompt_ref(),
        }

    def _cache_key(self, standalone: str, payload: AnswerAskRequest, fingerprint: str) -> str:
        return sha256_key(
            {
                "schema": CACHE_SCHEMA_VERSION,
                "q": normalize_question_for_cache(standalone),
                "madhhab": payload.madhhab,
                "all": payload.include_all_madhhabs,
                "lang": payload.language_preference,
                "max_sources": payload.max_sources,
                "semantic": payload.use_semantic,
                "prompts": self._prompt_versions(),
                "models": [self.answer_model, self.general_model, self.classifier_model],
                "flags": [
                    self._cfg.LLM_GENERAL_EXPLANATION_ENABLED,
                    self._cfg.LLM_RULING_GENERAL_CONTEXT_ENABLED,
                    self._cfg.LLM_USE_MODEL_CLASSIFIER,
                    "live:1" if self._live is not None else "live:0",
                ],
                "corpus": fingerprint,
            }
        )

    # ------------------------------------------------------------------
    def ask(self, payload: AnswerAskRequest) -> AnswerAskResponse:
        t_start = time.perf_counter()
        deadline_sec = min(
            self._cfg.LLM_REQUEST_DEADLINE_SEC,
            max(2.0, self._settings.REQUEST_TIMEOUT_SECONDS - 5.0),
        )
        cold_start = cold_start_sec_ctx.get()
        if cold_start > 0:
            # This request paid the cold start: the platform clock began before the process
            # was ready, so the answer must finish that much sooner.
            deadline_sec = min(deadline_sec, max(10.0, self._cfg.LLM_PLATFORM_LIMIT_SEC - cold_start))
        self._deadline = time.monotonic() + deadline_sec
        if isinstance(self._answer_provider, LLMGroundedAnswerProvider):
            self._answer_provider.deadline = self._deadline
        timings: dict[str, float] = {}
        question = payload.question
        budget_exhausted = self._tracker.budget_exhausted()
        llm_for_aux = None if budget_exhausted else self._llm

        # 1. Follow-up rewriting (history is untrusted data)
        standalone = question
        t0 = time.perf_counter()
        if payload.history:
            rewrite = rewrite_followup(
                question,
                payload.history,
                llm=llm_for_aux,
                model=self.classifier_model,
                timeout_sec=self._cfg.GEMINI_CLASSIFIER_TIMEOUT_SEC,
                thinking_level=self._cfg.GEMINI_CLASSIFIER_THINKING_LEVEL,
                max_turns=self._cfg.LLM_MAX_HISTORY_TURNS,
                deadline=self._deadline,
            )
            standalone = rewrite.standalone_question
            if rewrite.error == "budget_exceeded":
                budget_exhausted = True
        timings["rewrite_ms"] = round((time.perf_counter() - t0) * 1000, 2)
        standalone_out = standalone if payload.history else None

        detected = process_query(standalone).language
        display_lang = _resolve_display_language(payload.language_preference, detected)

        # 2. Answer cache
        fingerprint = corpus_fingerprint(self._db)
        cache_key = self._cache_key(standalone, payload, fingerprint)
        cached = self._cache.get(cache_key)
        if cached is not None:
            return self._from_cache(cached, question, standalone_out, timings, t_start)

        # 3. Classification
        t0 = time.perf_counter()
        cls = classify_question(
            standalone,
            llm=llm_for_aux,
            model=self.classifier_model,
            timeout_sec=self._cfg.GEMINI_CLASSIFIER_TIMEOUT_SEC,
            thinking_level=self._cfg.GEMINI_CLASSIFIER_THINKING_LEVEL,
            use_model=self._cfg.LLM_USE_MODEL_CLASSIFIER,
            deadline=self._deadline,
        )
        timings["classify_ms"] = round((time.perf_counter() - t0) * 1000, 2)
        if not budget_exhausted and self._tracker.budget_exhausted():
            budget_exhausted = True

        high_text = standalone if standalone == question else f"{question}\n{standalone}"
        requires_escalation, escalation_notice, _cats = assess_high_stakes(
            high_text, language=display_lang
        )
        if cls.question_type == "high_stakes" and not requires_escalation:
            requires_escalation = True
            escalation_notice = get_escalation_notice(language=display_lang)

        ctx = _AskContext(
            payload=payload,
            question=question,
            standalone=standalone,
            standalone_out=standalone_out,
            display_lang=display_lang,
            cls=cls,
            requires_escalation=requires_escalation,
            escalation_notice=escalation_notice,
            disclaimer=get_non_mufti_disclaimer(language=display_lang),
            timings=timings,
            t_start=t_start,
            budget_exhausted=budget_exhausted,
        )
        ctx.cache_key = cache_key
        ctx.fingerprint = fingerprint

        # 4. Out of scope / unsafe: no retrieval, no generation
        if cls.question_type == "out_of_scope":
            reason = (
                _pick(display_lang, _UNSAFE_ID, _UNSAFE_AR)
                if cls.is_unsafe
                else _pick(display_lang, _OUT_OF_SCOPE_ID, _OUT_OF_SCOPE_AR)
            )
            return self._abstain(ctx, None, reason=reason, prompt_version="none")

        # 5. Retrieval-first
        t0 = time.perf_counter()
        retrieval_resp = self._retrieve(ctx)
        timings["retrieval_ms"] = round((time.perf_counter() - t0) * 1000, 2)
        ctx.retrieval = retrieval_resp
        has_evidence = _has_evidence(retrieval_resp)

        # 5b. Live lookup: search Shamela now when the corpus has nothing (pages still go
        # through licence + integrity checks), and find related PISS-KTB discussions.
        live = self._live_lookup(ctx, need_shamela=not ctx.evidence_strong)
        if live is not None and live.imported:
            t0 = time.perf_counter()
            retrieval_resp = self._retrieve(ctx)
            timings["retrieval_after_live_ms"] = round((time.perf_counter() - t0) * 1000, 2)
            ctx.retrieval = retrieval_resp
            has_evidence = _has_evidence(retrieval_resp)

        # 6. Mode B: evidence-grounded
        if has_evidence:
            if budget_exhausted:
                return self._abstain(
                    ctx,
                    retrieval_resp,
                    reason=_pick(display_lang, _BUDGET_EXHAUSTED_ID, _BUDGET_EXHAUSTED_AR),
                    citations=[build_db_citation_card(i) for i in retrieval_resp.results],
                    prompt_version="none",
                )
            grounded = self._grounded(ctx, retrieval_resp)
            if grounded is not None:
                return grounded
            if cls.question_type != "general_concept":
                return self._abstain(
                    ctx,
                    retrieval_resp,
                    reason=_pick(display_lang, _ABSTAIN_UNGROUNDED_ID, _ABSTAIN_UNGROUNDED_AR),
                    claims=ctx.ungrounded_claims,
                    coverage=ctx.ungrounded_coverage,
                    prompt_version=grounded_prompt_ref(),
                )

        # 7. No usable evidence
        if cls.question_type == "general_concept" and self._cfg.LLM_GENERAL_EXPLANATION_ENABLED:
            return self._mode_a(ctx, retrieval_resp, cache_key, fingerprint)

        general_context: str | None = None
        prompt_version = "none"
        cacheable = True
        if (
            cls.question_type == "ruling"
            and self._cfg.LLM_RULING_GENERAL_CONTEXT_ENABLED
            and not budget_exhausted
        ):
            general_context, ok = self._ruling_context(ctx)
            cacheable = ok
            if general_context:
                prompt_version = RULING_GENERAL_CONTEXT.ref
        resp = self._abstain(
            ctx,
            retrieval_resp,
            reason=(
                _pick(display_lang, _BUDGET_EXHAUSTED_ID, _BUDGET_EXHAUSTED_AR)
                if budget_exhausted
                else _pick(display_lang, _ABSTAIN_NO_EVIDENCE_ID, _ABSTAIN_NO_EVIDENCE_AR)
            ),
            general_context=general_context,
            prompt_version=prompt_version,
            model=self.general_model if general_context else self.answer_model,
        )
        if cacheable and not budget_exhausted:
            self._store(cache_key, resp, fingerprint)
        return resp

    # ------------------------------------------------------------------
    def _retrieve(self, ctx: "_AskContext") -> HybridSearchResponse:
        """Search with the user's wording; if that finds nothing, retry with the Arabic
        fiqh phrases (Indonesian questions match Arabic kitab text poorly)."""
        p = ctx.payload
        kwargs = {
            "madhhab": p.madhhab,
            "include_all_madhhabs": p.include_all_madhhabs,
            "limit": p.max_sources,
            "use_semantic": p.use_semantic and not ctx.budget_exhausted,
        }
        resp = self._retrieval.search(ctx.standalone, **kwargs)
        queries, _ = self._search_terms(ctx)
        ctx.evidence_strong = _strong_evidence(resp)
        if ctx.evidence_strong or not queries:
            return resp
        arabic = self._retrieval.search(" ".join(queries[:2]), **kwargs)
        if _strong_arabic_evidence(arabic, queries[:2]):
            ctx.evidence_strong = True
            return arabic
        rank = {"sufficient": 2, "low_confidence": 1, "insufficient_evidence": 0}
        if _has_evidence(arabic) and rank[arabic.evidence_status] > rank[resp.evidence_status]:
            return arabic
        return resp

    def _search_terms(self, ctx: "_AskContext") -> tuple[tuple[str, ...], tuple[str, ...]]:
        """Arabic Shamela phrases + Indonesian keywords; topic seeds when the model gave none."""
        queries, keywords = ctx.cls.search_queries_ar, ctx.cls.search_keywords_id
        if queries and keywords:
            return queries, keywords
        from app.acquisition.subjects import SUBJECT_SEEDS

        text = ctx.standalone.lower()
        seed_q: list[str] = []
        seed_k: list[str] = []
        for seed in SUBJECT_SEEDS:
            hits = [k for k in seed.keywords_id if k and re.search(rf"\b{re.escape(k.lower())}\b", text)]
            if hits:
                seed_q.extend(seed.keywords_ar[:2])
                seed_k.append(hits[0])
        return (queries or tuple(dict.fromkeys(seed_q))[:3], keywords or tuple(dict.fromkeys(seed_k))[:3])

    def _live_lookup(self, ctx: "_AskContext", *, need_shamela: bool) -> LiveLookupResult | None:
        if self._live is None or ctx.cls.question_type == "out_of_scope":
            return None
        remaining = (self._deadline - time.monotonic()) if self._deadline else 999.0
        search_shamela = (
            need_shamela
            and not ctx.budget_exhausted
            and remaining >= self._cfg.LLM_LIVE_MIN_REMAINING_SEC
        )
        search_piss = self._cfg.LLM_LIVE_PISS_KTB_ENABLED
        queries, keywords = self._search_terms(ctx)
        if not queries:
            search_shamela = False
        if not (search_shamela or (search_piss and keywords)):
            return None
        # Leave room for embedding grace (~7 s) and the grounded answer afterwards.
        budget = min(self._cfg.LLM_LIVE_TIME_BUDGET_SEC, max(2.0, remaining - 28.0))
        result = self._live.run(
            queries_ar=queries,
            keywords_id=keywords,
            search_shamela=search_shamela,
            search_piss_ktb=search_piss,
            time_budget_sec=budget,
            max_pages=self._cfg.LLM_LIVE_MAX_PAGES,
        )
        ctx.timings["live_lookup_ms"] = result.duration_ms
        ctx.related_discussions = result.discussions
        ctx.live_report = {
            "shamela_searched": bool(result.shamela.get("attempted")),
            "shamela_pages_found": int(result.shamela.get("found") or 0),
            "shamela_pages_added": result.imported,
            "shamela_status": str(result.shamela.get("reason") or "skipped"),
            "piss_ktb_status": result.piss_ktb_reason or ("ok" if result.discussions else "none"),
        }
        if result.shamela.get("reason") in {"quota", "time_budget", "error", "paused", "connector_unavailable", "source_busy"}:
            # A transient miss: do not cache an abstention that a later retry could fix.
            self._skip_cache_store = True
        return result

    def _llm_request(
        self, template: PromptTemplate, *, purpose: str, model: str, user_prompt: str,
        temperature: float, timeout: float, thinking: str | None,
    ) -> LLMRequest:
        return LLMRequest(
            purpose=purpose,  # type: ignore[arg-type]
            model=model,
            prompt_id=template.id,
            prompt_version=template.version,
            system_instruction=template.system_instruction,
            user_prompt=user_prompt,
            response_schema=template.response_schema,
            temperature=temperature,
            timeout_sec=timeout,
            thinking_level=thinking,
            deadline=self._deadline,
        )

    def _general_user_prompt(self, ctx: "_AskContext") -> str:
        return (
            f"<answer_language>{ctx.display_lang}</answer_language>\n"
            f"<question>{sanitize_untrusted_text(ctx.standalone)}</question>"
        )

    def _mode_a(
        self,
        ctx: "_AskContext",
        retrieval_resp: HybridSearchResponse | None,
        cache_key: str,
        fingerprint: str,
    ) -> AnswerAskResponse:
        lang = ctx.display_lang
        if ctx.budget_exhausted:
            return self._abstain(
                ctx, retrieval_resp,
                reason=_pick(lang, _BUDGET_EXHAUSTED_ID, _BUDGET_EXHAUSTED_AR),
                prompt_version="none",
            )
        t0 = time.perf_counter()
        violations_seen: list[str] = []
        for template in (GENERAL_EXPLANATION, GENERAL_EXPLANATION_STRICT):
            try:
                resp = self._llm.generate_json(
                    self._llm_request(
                        template,
                        purpose="general_explanation",
                        model=self.general_model,
                        user_prompt=self._general_user_prompt(ctx),
                        temperature=0.2 if template is GENERAL_EXPLANATION else 0.0,
                        timeout=self._settings.GEMINI_ANSWER_TIMEOUT_SEC,
                        thinking=self._cfg.GEMINI_ANSWER_THINKING_LEVEL,
                    )
                )
            except LLMBudgetExceededError:
                ctx.timings["generation_ms"] = round((time.perf_counter() - t0) * 1000, 2)
                return self._abstain(
                    ctx, retrieval_resp,
                    reason=_pick(lang, _BUDGET_EXHAUSTED_ID, _BUDGET_EXHAUSTED_AR),
                    prompt_version=template.ref,
                )
            except LLMError:
                ctx.timings["generation_ms"] = round((time.perf_counter() - t0) * 1000, 2)
                return self._abstain(
                    ctx, retrieval_resp,
                    reason=_pick(lang, _SERVICE_UNAVAILABLE_ID, _SERVICE_UNAVAILABLE_AR),
                    prompt_version=template.ref,
                    model=self.general_model,
                )
            data = resp.data
            answer = data.get("answer")
            if data.get("is_general_concept") is False or not isinstance(answer, str) or not answer.strip():
                # Model judged it is not a pure concept question: treat as ruling, abstain.
                ctx.timings["generation_ms"] = round((time.perf_counter() - t0) * 1000, 2)
                ctx.question_type_override = "ruling"
                return self._abstain(
                    ctx, retrieval_resp,
                    reason=_pick(lang, _ABSTAIN_NO_EVIDENCE_ID, _ABSTAIN_NO_EVIDENCE_AR),
                    prompt_version=template.ref,
                    model=self.general_model,
                )
            answer = answer.strip()
            guard = check_general_explanation(answer, self_reported=data)
            if guard.passed:
                ctx.timings["generation_ms"] = round((time.perf_counter() - t0) * 1000, 2)
                ctx.timings["guard_regenerations"] = float(len(violations_seen) > 0)
                out = self._build(
                    ctx,
                    retrieval_resp,
                    status="low_confidence",
                    confidence="low",
                    answer_mode="general_explanation",
                    answer_indonesian=None if lang == "ar" else answer,
                    answer_arabic=answer if lang == "ar" else None,
                    evidence_level="penjelasan_umum",
                    prompt_version=template.ref,
                    model=self.general_model,
                )
                self._store(cache_key, out, fingerprint)
                return out
            violations_seen.extend(guard.violations)
            logger.info("Mode A guard rejected draft: %s", ",".join(guard.violations))

        ctx.timings["generation_ms"] = round((time.perf_counter() - t0) * 1000, 2)
        ctx.guard_violations = tuple(dict.fromkeys(violations_seen))
        return self._abstain(
            ctx, retrieval_resp,
            reason=_pick(lang, _GUARD_FAILED_ID, _GUARD_FAILED_AR),
            prompt_version=GENERAL_EXPLANATION_STRICT.ref,
            model=self.general_model,
        )

    def _ruling_context(self, ctx: "_AskContext") -> tuple[str | None, bool]:
        """Return (guarded concept-only context or None, cacheable)."""
        t0 = time.perf_counter()
        try:
            resp = self._llm.generate_json(
                self._llm_request(
                    RULING_GENERAL_CONTEXT,
                    purpose="ruling_general_context",
                    model=self.general_model,
                    user_prompt=self._general_user_prompt(ctx),
                    temperature=0.0,
                    timeout=self._settings.GEMINI_ANSWER_TIMEOUT_SEC,
                    thinking=self._cfg.GEMINI_ANSWER_THINKING_LEVEL,
                )
            )
        except LLMError as exc:
            ctx.timings["general_context_ms"] = round((time.perf_counter() - t0) * 1000, 2)
            return None, exc.status == "not_configured"
        ctx.timings["general_context_ms"] = round((time.perf_counter() - t0) * 1000, 2)
        text = resp.data.get("concept_explanation")
        if not isinstance(text, str) or not text.strip():
            return None, True
        text = " ".join(text.split())
        states = resp.data.get("states_ruling")
        guard = check_general_context(text, states_ruling=states if isinstance(states, bool) else None)
        if not guard.passed:
            logger.info("general_context dropped by guard: %s", ",".join(guard.violations))
            return None, True
        return text, True

    def _grounded(
        self, ctx: "_AskContext", retrieval_resp: HybridSearchResponse
    ) -> AnswerAskResponse | None:
        """Mode B. Returns a response, or None when generation was ungrounded."""
        payload = ctx.payload
        lang_pref = payload.language_preference
        if lang_pref == "auto":
            lang_pref = ctx.display_lang
        system_instruction, user_prompt = build_grounded_prompt(
            question=ctx.standalone,
            evidence_items=retrieval_resp.results,
            madhhab_filter=retrieval_resp.madhhab_filter,
            include_all_madhhabs=retrieval_resp.include_all_madhhabs,
            language_preference=lang_pref,
        )
        t_gen = time.perf_counter()
        primary = self._answer_provider
        is_llm = isinstance(primary, LLMGroundedAnswerProvider)
        fallback_model = self.fallback_model
        if is_llm and fallback_model and self._deadline is not None:
            # Keep a slice of the request for one fallback attempt on the faster model.
            primary.deadline = self._deadline - _FALLBACK_RESERVE_SEC
        used_model = self.answer_model
        try:
            try:
                generated = primary.generate_answer(
                    system_instruction=system_instruction,
                    user_prompt=user_prompt,
                )
            except AnswerBudgetExceededError:
                raise
            except AnswerGenerationError:
                remaining = (self._deadline - time.monotonic()) if self._deadline else 0.0
                if not (is_llm and fallback_model and remaining >= _FALLBACK_MIN_SEC):
                    raise
                # Same provider (Gemini), lighter model; recorded in model_info.answer_model.
                logger.warning("Grounded answer on %s failed; retrying on %s", self.answer_model, fallback_model)
                fallback = LLMGroundedAnswerProvider(
                    self._llm,
                    model=fallback_model,
                    timeout_sec=max(5.0, remaining - 2.0),
                    thinking_level=self._fallback_thinking,
                )
                fallback.deadline = self._deadline
                generated = fallback.generate_answer(
                    system_instruction=system_instruction,
                    user_prompt=user_prompt,
                )
                used_model = fallback_model
        except AnswerGenerationError as exc:
            ctx.timings["generation_ms"] = round((time.perf_counter() - t_gen) * 1000, 2)
            ctx.timings["verification_ms"] = 0.0
            reason = (
                _pick(ctx.display_lang, _BUDGET_EXHAUSTED_ID, _BUDGET_EXHAUSTED_AR)
                if isinstance(exc, AnswerBudgetExceededError)
                else _pick(
                    ctx.display_lang,
                    _ABSTAIN_PROVIDER_UNAVAILABLE_ID,
                    _ABSTAIN_PROVIDER_UNAVAILABLE_AR,
                )
            )
            return self._abstain(
                ctx,
                retrieval_resp,
                reason=reason,
                citations=[build_db_citation_card(item) for item in retrieval_resp.results],
                prompt_version=grounded_prompt_ref(),
            )
        ctx.timings["generation_ms"] = round((time.perf_counter() - t_gen) * 1000, 2)

        t_ver = time.perf_counter()
        verification = verify_generated_answer(generated, retrieval_resp.results)
        ctx.timings["verification_ms"] = round((time.perf_counter() - t_ver) * 1000, 2)

        cited_ids = {c.passage_id for c in verification.citations}
        cited_evidence = [r for r in retrieval_resp.results if r.passage_id in cited_ids]
        ctx.cited_evidence = cited_evidence

        answer_text = " ".join(
            t for t in (generated.answer_indonesian, generated.answer_arabic) if t
        )
        misattributed = bool(_INSTITUTION_CLAIM_RE.search(answer_text)) and not any(
            (getattr(i, "source_type", None) or "") in _INSTITUTIONAL_TYPES for i in cited_evidence
        )
        if not verification.has_grounded_support or misattributed:
            ctx.ungrounded_claims = verification.claims
            ctx.ungrounded_coverage = verification.citation_coverage
            return None

        if retrieval_resp.evidence_status == "sufficient" and verification.citation_coverage >= 1.0:
            status_val, confidence_val = "answered", "high"
        elif retrieval_resp.evidence_status == "sufficient" and verification.citation_coverage >= 0.5:
            status_val, confidence_val = "low_confidence", "medium"
        else:
            status_val, confidence_val = "low_confidence", "low"

        citations = verification.citations
        if retrieval_resp.include_all_madhhabs or retrieval_resp.madhhab_filter is None:
            citations = _sort_by_madhhab(list(citations))
        resp = self._build(
            ctx,
            retrieval_resp,
            status=status_val,
            confidence=confidence_val,
            answer_mode="evidence_grounded",
            answer_indonesian=generated.answer_indonesian,
            answer_arabic=generated.answer_arabic,
            claims=verification.claims,
            citations=citations,
            coverage=verification.citation_coverage,
            evidence_level=evidence_level_for_citations(citations),
            prompt_version=grounded_prompt_ref(),
            model=used_model,
        )
        self._store(ctx.cache_key, resp, ctx.fingerprint)
        return resp

    # ------------------------------------------------------------------
    def _abstain(
        self,
        ctx: "_AskContext",
        retrieval_resp: HybridSearchResponse | None,
        *,
        reason: str,
        citations: list[AnswerCitationRead] | None = None,
        claims: list | None = None,
        coverage: float = 0.0,
        general_context: str | None = None,
        prompt_version: str,
        model: str | None = None,
    ) -> AnswerAskResponse:
        cites = citations or []
        return self._build(
            ctx,
            retrieval_resp,
            status="abstained",
            confidence="none",
            answer_mode="abstained",
            claims=claims or [],
            citations=cites,
            coverage=coverage,
            evidence_level=evidence_level_for_citations(cites),
            abstention_reason=reason,
            general_context=general_context,
            prompt_version=prompt_version,
            model=model or self.answer_model,
        )

    def _build(
        self,
        ctx: "_AskContext",
        retrieval_resp: HybridSearchResponse | None,
        *,
        status: str,
        confidence: str,
        answer_mode: str,
        evidence_level: str,
        prompt_version: str,
        model: str,
        answer_indonesian: str | None = None,
        answer_arabic: str | None = None,
        claims: list | None = None,
        citations: list[AnswerCitationRead] | None = None,
        coverage: float = 0.0,
        abstention_reason: str | None = None,
        general_context: str | None = None,
    ) -> AnswerAskResponse:
        ctx.timings.setdefault("generation_ms", 0.0)
        ctx.timings.setdefault("verification_ms", 0.0)
        ctx.timings["total_ms"] = round((time.perf_counter() - ctx.t_start) * 1000, 2)
        cites = citations or []
        if cites:
            ikhtilaf, madhhabs = detect_ikhtilaf(ctx.cited_evidence or (retrieval_resp.results if retrieval_resp else []))
        elif retrieval_resp is not None and retrieval_resp.results and answer_mode == "abstained" and claims:
            ikhtilaf, madhhabs = detect_ikhtilaf(retrieval_resp.results)
        else:
            ikhtilaf, madhhabs = False, []
        if retrieval_resp is not None:
            detected = retrieval_resp.query.language
            madhhab_filter = retrieval_resp.madhhab_filter
            include_all = retrieval_resp.include_all_madhhabs
        else:
            detected = process_query(ctx.standalone).language
            include_all = bool(ctx.payload.include_all_madhhabs or ctx.payload.madhhab == "all")
            madhhab_filter = None if include_all else (ctx.payload.madhhab or get_settings().DEFAULT_MADHHAB)
        qtype = ctx.question_type_override or ctx.cls.question_type
        if cites and retrieval_resp is not None:
            cited_ids = {c.passage_id for c in cites}
            if any(
                getattr(item, "risk_level", None) == "high"
                for item in retrieval_resp.results
                if item.passage_id in cited_ids
            ):
                ctx.requires_escalation = True
                ctx.escalation_notice = ctx.escalation_notice or get_escalation_notice(
                    language=ctx.display_lang
                )
        return AnswerAskResponse(
            question=ctx.question,
            detected_language=detected,
            madhhab_filter=madhhab_filter,
            include_all_madhhabs=include_all,
            status=status,  # type: ignore[arg-type]
            confidence_level=confidence,  # type: ignore[arg-type]
            answer_indonesian=answer_indonesian,
            answer_arabic=answer_arabic,
            claims=claims or [],
            citations=cites,
            ikhtilaf_detected=ikhtilaf,
            madhhabs_represented=madhhabs,
            citation_coverage=coverage,
            requires_scholar_escalation=ctx.requires_escalation,
            escalation_notice=ctx.escalation_notice,
            disclaimer=ctx.disclaimer,
            abstention_reason=abstention_reason,
            stage_timings_ms=ctx.timings,
            answer_mode=answer_mode,  # type: ignore[arg-type]
            question_type=qtype,  # type: ignore[arg-type]
            evidence_label=EvidenceLabelRead(**evidence_label(evidence_level, ctx.display_lang)),
            general_context=general_context,
            standalone_question=ctx.standalone_out,
            model_info=ModelInfoRead(
                answer_model=model,
                prompt_version=prompt_version,
                cached=False,
                classifier_model=self.classifier_model if ctx.cls.source == "model" else None,
                classification_source=ctx.cls.source,
            ),
            citations_by_madhhab=_group_by_madhhab(cites),
            related_discussions=[RelatedDiscussionRead(**d) for d in ctx.related_discussions],
            live_lookup=LiveLookupRead(**ctx.live_report) if ctx.live_report else None,
        )

    def _store(self, key: str, resp: AnswerAskResponse, fingerprint: str) -> None:
        if not self._cache.enabled or self._skip_cache_store:
            return
        data = resp.model_dump(mode="json", exclude={"stage_timings_ms"})
        self._cache.put(
            key,
            data,
            answer_mode=resp.answer_mode,
            model=resp.model_info.answer_model if resp.model_info else self.answer_model,
            prompt_version=resp.model_info.prompt_version if resp.model_info else "none",
            fingerprint=fingerprint,
        )

    def _from_cache(
        self,
        cached: dict[str, Any],
        question: str,
        standalone_out: str | None,
        timings: dict[str, float],
        t_start: float,
    ) -> AnswerAskResponse:
        cached = dict(cached)
        cached["question"] = question
        cached["standalone_question"] = standalone_out
        info = dict(cached.get("model_info") or {})
        info["cached"] = True
        info.setdefault("answer_model", self.answer_model)
        info.setdefault("prompt_version", "none")
        cached["model_info"] = info
        timings["total_ms"] = round((time.perf_counter() - t_start) * 1000, 2)
        cached["stage_timings_ms"] = timings
        self._tracker.record(
            model=str(info.get("answer_model")),
            purpose="answer_cache",
            status="cache_hit",
            prompt_version=str(info.get("prompt_version")),
            cache_hit=True,
            latency_ms=timings["total_ms"],
        )
        return AnswerAskResponse.model_validate(cached)


def _has_evidence(resp: HybridSearchResponse) -> bool:
    return bool(resp.results) and resp.evidence_status != "insufficient_evidence"


# Measured on Gemini Embedding 2 (2026-12-29): on-topic pages match lexically and/or score
# >= ~0.7 semantically; off-topic pages from the same madhhab sit at ~0.55-0.62.
STRONG_SEMANTIC_SIMILARITY = 0.68


def _strong_evidence(resp: HybridSearchResponse) -> bool:
    """True when at least one top hit is clearly on topic (not just same-genre text)."""
    if not _has_evidence(resp):
        return False
    return any(
        item.lexical_rank is not None or (item.semantic_similarity or 0.0) >= STRONG_SEMANTIC_SIMILARITY
        for item in resp.results[:3]
    )


# Arabic phrase vs Arabic kitab text scores higher than an Indonesian question does:
# general "Kitab ash-Shiyam" openings reached 0.73 for مفطرات الصوم without answering it.
STRONG_ARABIC_SEMANTIC_SIMILARITY = 0.80


def _strong_arabic_evidence(resp: HybridSearchResponse, phrases: tuple[str, ...] | list[str]) -> bool:
    """Arabic-phrase hits count as on topic only when a top passage contains a whole
    phrase (not just one word of it, e.g. مبطلات in مبطلات الصلاة) or is very close in meaning."""
    if not _has_evidence(resp):
        return False
    wanted = [normalize_arabic_search_text(p).strip() for p in phrases if p and p.strip()]
    for item in resp.results[:3]:
        if (item.semantic_similarity or 0.0) >= STRONG_ARABIC_SEMANTIC_SIMILARITY:
            return True
        text = normalize_arabic_search_text(item.original_arabic_text or "")
        if any(phrase and phrase in text for phrase in wanted):
            return True
    return False


class _AskContext:
    """Mutable per-request state shared across pipeline stages."""

    def __init__(
        self,
        *,
        payload: AnswerAskRequest,
        question: str,
        standalone: str,
        standalone_out: str | None,
        display_lang: str,
        cls: Classification,
        requires_escalation: bool,
        escalation_notice: str | None,
        disclaimer: str,
        timings: dict[str, float],
        t_start: float,
        budget_exhausted: bool,
    ) -> None:
        self.payload = payload
        self.question = question
        self.standalone = standalone
        self.standalone_out = standalone_out
        self.display_lang = display_lang
        self.cls = cls
        self.requires_escalation = requires_escalation
        self.escalation_notice = escalation_notice
        self.disclaimer = disclaimer
        self.timings = timings
        self.t_start = t_start
        self.budget_exhausted = budget_exhausted
        self.retrieval: HybridSearchResponse | None = None
        self.cited_evidence: list[HybridEvidenceItem] = []
        self.ungrounded_claims: list = []
        self.ungrounded_coverage: float = 0.0
        self.question_type_override: str | None = None
        self.guard_violations: tuple[str, ...] = ()
        self.cache_key: str = ""
        self.fingerprint: str = ""
        self.related_discussions: list[dict[str, Any]] = []
        self.evidence_strong = False
        self.live_report: dict[str, Any] | None = None
