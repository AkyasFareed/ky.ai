"""User-facing evidence, review-level and source-authority labels (Indonesian/Arabic).

Distinguishes classical madhhab texts vs scholar opinion vs NU institutional
decisions (bahtsul_masail / institutional_fatwa) vs community Q&A
(community_qa -> "tanya-jawab komunitas", NEVER "fatwa NU").
"""

from collections.abc import Sequence
from typing import Any, Literal

ReviewLevel = Literal["scholar_reviewed", "auto_checked"]
EvidenceLevel = Literal[
    "kitab_diperiksa_ulama", "kitab_cek_otomatis", "penjelasan_umum", "tidak_ada_rujukan"
]

_REVIEW_LEVELS = {"scholar_reviewed", "auto_checked"}

EVIDENCE_LABEL_TEXT: dict[str, dict[str, str]] = {
    "kitab_diperiksa_ulama": {
        "id": "Dari kitab, sudah diperiksa ulama",
        "ar": "من الكتب، راجعه العلماء",
    },
    "kitab_cek_otomatis": {
        "id": "Dari kitab, dicek otomatis (belum diperiksa ulama)",
        "ar": "من الكتب، فُحص آليًا (لم يراجعه العلماء بعد)",
    },
    "penjelasan_umum": {
        "id": "Penjelasan umum AI — bukan kutipan kitab dan bukan fatwa",
        "ar": "شرح عام بالذكاء الاصطناعي — ليس نقلًا من كتاب ولا فتوى",
    },
    "tidak_ada_rujukan": {
        "id": "Belum ada rujukan terverifikasi untuk pertanyaan ini",
        "ar": "لا توجد مراجع موثقة لهذا السؤال بعد",
    },
}

REVIEW_LEVEL_TEXT: dict[str, str] = {
    "scholar_reviewed": "Dari kitab, sudah diperiksa ulama",
    "auto_checked": "Dari kitab, dicek otomatis (belum diperiksa ulama)",
}

# Authority categories: what KIND of statement a source represents.
_AUTHORITY_BY_SOURCE_TYPE: dict[str, tuple[str, str]] = {
    "classical_book": ("classical_madhhab_text", "Teks kitab mazhab klasik"),
    "bahtsul_masail": ("nu_institutional_decision", "Keputusan Bahtsul Masail NU (institusional)"),
    "institutional_fatwa": ("institutional_fatwa", "Fatwa/keputusan lembaga resmi"),
    "scholarly_article": ("scholar_opinion", "Pendapat/tulisan ulama atau akademisi"),
    "research_publication": ("scholar_opinion", "Publikasi penelitian"),
    "community_qa": ("community_qa", "Tanya-jawab komunitas (bukan fatwa resmi)"),
    "other_approved": ("other", "Sumber lain yang disetujui"),
}


def review_level_of(item: Any) -> ReviewLevel:
    """Read ``review_level`` defensively.

    - "scholar_reviewed" => scholar_reviewed
    - "auto_checked" => auto_checked (never upgraded by guesswork)
    - missing/"unreviewed" => scholar_reviewed ONLY if the human verification gates are
      set (the legacy human-gated public path); otherwise auto_checked.
    """
    raw = getattr(item, "review_level", None)
    if raw == "scholar_reviewed":
        return "scholar_reviewed"
    if raw == "auto_checked":
        return "auto_checked"
    if getattr(item, "scholarly_attribution_verified", False) and getattr(
        item, "text_transcription_verified", True
    ):
        return "scholar_reviewed"
    return "auto_checked"


def source_type_of(item: Any) -> str:
    raw = getattr(item, "source_type", None)
    return str(raw) if raw else "other_approved"


def authority_of(source_type: str) -> tuple[str, str]:
    return _AUTHORITY_BY_SOURCE_TYPE.get(source_type, ("other", "Sumber lain yang disetujui"))


def evidence_label(level: str, language: str = "id") -> dict[str, str]:
    texts = EVIDENCE_LABEL_TEXT[level]
    return {"level": level, "text": texts["ar"] if language == "ar" else texts["id"]}


def evidence_level_for_citations(citations: Sequence[Any]) -> str:
    if not citations:
        return "tidak_ada_rujukan"
    if all(getattr(c, "review_level", "auto_checked") == "scholar_reviewed" for c in citations):
        return "kitab_diperiksa_ulama"
    return "kitab_cek_otomatis"
