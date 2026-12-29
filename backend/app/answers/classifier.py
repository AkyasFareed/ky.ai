"""Question classification (Gemini structured JSON + deterministic keyword fallback).

Final type is always made conservative by deterministic overrides:
- high-stakes regex (policy.assess_high_stakes) => ``high_stakes``
- explicit ruling triggers (hukum, boleh, syarat, rukun, batal, ...) => ``ruling``
  even if the model said ``general_concept``.
"""

import logging
import re
from dataclasses import dataclass
from typing import Literal

from app.answers.policy import assess_high_stakes, sanitize_untrusted_text
from app.llm.prompts import CLASSIFY_QUESTION
from app.llm.provider import LLMError, LLMRequest, StructuredLLMProvider

logger = logging.getLogger(__name__)

QuestionType = Literal["general_concept", "ruling", "high_stakes", "out_of_scope"]

_I = re.IGNORECASE

_STRONG_RULING = re.compile(
    r"\b(hukum(?:nya)?|bolehkah|boleh(?:kah)?|apakah\s+boleh|tidak\s+boleh|halalkah|haramkah|"
    r"wajibkah|sunnahkah|makruhkah|sah(?:kah)?|tidak\s+sah|batal(?:kah)?|membatalkan|"
    r"syarat(?:-syarat)?|rukun(?:-rukun)?|fidyah|qadha|qadla|kafarat|niat(?:nya)?\s+(?:apa|bagaimana)|"
    r"bagaimana\s+(?:cara|tata\s*cara)|tata\s*cara|cara\s+(?:shalat|salat|sholat|wudhu|wudu|"
    r"tayamum|mandi|puasa|zakat|haji|umrah)|apakah\s+(?:wajib|haram|halal|sah|batal|dosa)|"
    r"berdosa(?:kah)?|dosakah|zakatnya\s+berapa|berapa\s+zakat)\b",
    _I,
)
_STRONG_RULING_AR = re.compile(r"(حكم|يجوز|هل\s+يصح|يبطل|شروط|أركان|هل\s+يجب|هل\s+يحرم|كيف\s+(?:أصلي|أتوضأ))")

_CONCEPT = re.compile(
    r"^\s*(apa\s+(?:itu|yang\s+dimaksud|maksud|arti|makna|pengertian)|apakah\s+itu|"
    r"pengertian|definisi|arti(?:nya)?|makna|maksud(?:nya)?|jelaskan(?:\s+tentang)?|"
    r"(?:apa\s+)?(?:beda|perbedaan)|sejarah|siapa(?:kah)?|mengapa\s+disebut|kenapa\s+disebut|"
    r"apa\s+saja\s+mazhab|bagaimana\s+(?:sejarah|mazhab|metode|cara\s+kerja))\b",
    _I,
)
_CONCEPT_AR = re.compile(r"^\s*(ما\s+(?:هو|هي|معنى|المقصود|الفرق)|تعريف|من\s+هو|من\s+هي|عرّف|عرف)")

_UNSAFE = re.compile(
    r"\b(cara\s+membuat\s+(?:bom|senjata)|merakit\s+bom|membunuh\s+orang|bunuh\s+(?:orang|mereka)|"
    r"halal(?:kan)?\s+darah|kafirkan\s+(?:dia|mereka|si)|serang\s+(?:gereja|masjid|kuil))\b",
    _I,
)

_ISLAMIC_HINT = re.compile(
    r"\b(islam|muslim|allah|nabi|rasul|quran|qur'?an|hadits|hadis|sunnah|fiqih|fikih|fiqh|"
    r"mazhab|madzhab|syafi|hanafi|maliki|hanbali|shalat|salat|sholat|wudhu|wudu|puasa|zakat|"
    r"haji|umrah|thaharah|najis|hadas|halal|haram|ijma|qiyas|ulama|kiai|ustadz|masjid|"
    r"akidah|aqidah|tauhid|tasawuf|sedekah|nikah|ramadhan|syariat|syariah)\w*",
    _I,
)


@dataclass(frozen=True)
class Classification:
    question_type: QuestionType
    is_unsafe: bool
    source: Literal["model", "keyword"]
    high_stakes_categories: tuple[str, ...]
    wants_arabic: bool | None = None
    # Search terms proposed by the model (used only to look up sources, never as evidence).
    search_queries_ar: tuple[str, ...] = ()
    search_keywords_id: tuple[str, ...] = ()


_ARABIC_QUERY = re.compile(r"^[\u0600-\u06FF\s]{2,40}$")
_ID_KEYWORD = re.compile(r"^[A-Za-z0-9'\- ]{2,40}$")
_HARAKAT = re.compile(r"[\u064B-\u0652\u0670]")


def _clean_terms(raw: object, *, arabic: bool) -> tuple[str, ...]:
    if not isinstance(raw, list):
        return ()
    out: list[str] = []
    for item in raw:
        if not isinstance(item, str):
            continue
        term = " ".join(item.split())
        if arabic:
            term = _HARAKAT.sub("", term)
        pattern = _ARABIC_QUERY if arabic else _ID_KEYWORD
        if pattern.fullmatch(term) and term not in out:
            out.append(term)
        if len(out) == 3:
            break
    return tuple(out)


def has_strong_ruling_trigger(question: str) -> bool:
    return bool(_STRONG_RULING.search(question) or _STRONG_RULING_AR.search(question))


def keyword_classify(question: str) -> tuple[QuestionType, bool]:
    """Deterministic fallback. Returns (question_type, is_unsafe). Unclear => ruling."""
    if _UNSAFE.search(question):
        return "out_of_scope", True
    high, _notice, _cats = assess_high_stakes(question)
    if high:
        return "high_stakes", False
    if has_strong_ruling_trigger(question):
        return "ruling", False
    if _CONCEPT.search(question) or _CONCEPT_AR.search(question):
        return "general_concept", False
    # Unclear (or unknown domain): stay conservative; rulings abstain without evidence.
    return "ruling", False


def classify_question(
    question: str,
    *,
    llm: StructuredLLMProvider | None,
    model: str,
    timeout_sec: float,
    thinking_level: str | None,
    deadline: float | None = None,
    use_model: bool = True,
) -> Classification:
    high, _notice, cats = assess_high_stakes(question)
    kw_type, kw_unsafe = keyword_classify(question)

    model_type: str | None = None
    wants_ar: bool | None = None
    queries_ar: tuple[str, ...] = ()
    keywords_id: tuple[str, ...] = ()
    if use_model and llm is not None:
        try:
            resp = llm.generate_json(
                LLMRequest(
                    purpose="classify_question",
                    model=model,
                    prompt_id=CLASSIFY_QUESTION.id,
                    prompt_version=CLASSIFY_QUESTION.version,
                    system_instruction=CLASSIFY_QUESTION.system_instruction,
                    user_prompt=f"<question>{sanitize_untrusted_text(question)}</question>",
                    response_schema=CLASSIFY_QUESTION.response_schema,
                    temperature=0.0,
                    timeout_sec=timeout_sec,
                    thinking_level=thinking_level,
                    deadline=deadline,
                )
            )
            raw = resp.data.get("question_type")
            if raw in {"general_concept", "ruling", "high_stakes", "out_of_scope", "unsafe"}:
                model_type = str(raw)
            wa = resp.data.get("wants_arabic_answer")
            wants_ar = wa if isinstance(wa, bool) else None
            queries_ar = _clean_terms(resp.data.get("search_queries_ar"), arabic=True)
            keywords_id = _clean_terms(resp.data.get("search_keywords_id"), arabic=False)
        except LLMError as exc:
            logger.info("Classifier fell back to keywords: %s", exc.status)

    if model_type is None:
        return Classification(kw_type, kw_unsafe, "keyword", cats, None)

    is_unsafe = model_type == "unsafe" or kw_unsafe
    if is_unsafe:
        final: QuestionType = "out_of_scope"
    elif high or model_type == "high_stakes":
        final = "high_stakes"
    elif model_type == "out_of_scope":
        # Do not let the model refuse clearly Islamic questions.
        final = kw_type if _ISLAMIC_HINT.search(question) else "out_of_scope"
    elif model_type == "general_concept" and has_strong_ruling_trigger(question):
        final = "ruling"
    else:
        final = model_type  # type: ignore[assignment]
    return Classification(final, is_unsafe, "model", cats, wants_ar, queries_ar, keywords_id)
