"""Risk-based automated curation: independent, explainable checks per acquired record.

Each check returns ``{"passed": bool, "reasons": [...]}`` with reasons in plain
Indonesian. Checks never set human verification flags. The licence decision is
book-level (``AcquisitionBook``) and governed by ACQUISITION_LICENSE_POLICY.
"""

import re
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any

from app.acquisition.config import AcquisitionSettings
from app.models.acquisition import AcquisitionBook

_ARABIC_LETTER_RE = re.compile(r"[ء-يٱ-ۓۺ-ۿ]")
_LATIN_LETTER_RE = re.compile(r"[A-Za-zÀ-ɏ]")
# UTF-8 Arabic decoded as Latin-1/CP1252 produces runs like "Ø§Ù„".
_MOJIBAKE_RE = re.compile(r"[ØÙÚÛ][\u0080-¿‘-›Œ-Ÿ]")
_CONTROL_RE = re.compile(r"[\u0000-\u0008\u000B\u000C\u000E-\u001F]")

# Arabic wording that signals high-stakes rulings (escalated by the answer layer).
_HIGH_RISK_TEXT_RE = re.compile(
    r"(الطلاق|طلقة|طلقها|الخلع|الظهار|اللعان|الميراث|المواريث|التركة|الحدود|حد الزنا|حد السرقة|القصاص|الدية|الرجم|الردة|الحضانة)"
)

ALLOWED_SHAMELA_TOOLS = frozenset({"shamela_open", "shamela_open_many", "shamela_find", "shamela_find_scoped"})


@dataclass
class CheckOutcome:
    checks: dict[str, dict[str, Any]] = field(default_factory=dict)
    risk_level: str = "normal"

    def add(self, name: str, passed: bool, reasons: list[str], **extra: Any) -> None:
        self.checks[name] = {"passed": passed, "reasons": reasons, **extra}

    @property
    def blocking_reasons(self) -> list[str]:
        out: list[str] = []
        for name in ("provenance", "integrity", "bibliographic"):
            out.extend(self.checks.get(name, {}).get("reasons", []))
        return out

    @property
    def integrity_passed(self) -> bool:
        return all(self.checks.get(n, {}).get("passed") for n in ("provenance", "integrity", "bibliographic"))

    def report(self) -> dict[str, Any]:
        return {
            "checked_at": datetime.now(UTC).isoformat(),
            "checks": self.checks,
            "risk_level": self.risk_level,
            "review_note": "Dicek otomatis oleh sistem, belum diperiksa ulama.",
        }


def check_provenance(connector: str, external_id: str, source_url: str | None, raw: dict[str, Any]) -> tuple[bool, list[str]]:
    reasons: list[str] = []
    if connector == "shamela":
        if not re.match(r"^\d+:\d+$", external_id or ""):
            reasons.append("Asal-usul tidak jelas: nomor kitab/halaman Syamilah tidak lengkap.")
        if not isinstance(raw.get("book_id"), int) or not isinstance(raw.get("page_id"), int):
            reasons.append("Asal-usul tidak jelas: data dari Syamilah tidak menyertakan book_id dan page_id.")
        if raw.get("tool") not in ALLOWED_SHAMELA_TOOLS:
            reasons.append("Asal-usul tidak jelas: teks tidak diambil melalui alat resmi Syamilah (MCP).")
        if not (source_url or "").startswith("https://shamela.ws/"):
            reasons.append("Tautan sumber ke shamela.ws tidak tersedia.")
    else:
        if not external_id:
            reasons.append("Asal-usul tidak jelas: sumber tidak memberi nomor rujukan.")
        if not (source_url or "").startswith("https://"):
            reasons.append("Tautan sumber (https) tidak tersedia.")
    return not reasons, reasons


def check_integrity(text: str, raw: dict[str, Any], settings: AcquisitionSettings) -> tuple[bool, list[str], dict[str, Any]]:
    reasons: list[str] = []
    stripped = (text or "").strip()
    arabic = len(_ARABIC_LETTER_RE.findall(stripped))
    latin = len(_LATIN_LETTER_RE.findall(stripped))
    letters = arabic + latin
    ratio = (arabic / letters) if letters else 0.0
    metrics = {"arabic_letters": arabic, "latin_letters": latin, "arabic_ratio": round(ratio, 3), "chars": len(stripped)}
    if not stripped:
        reasons.append("Teks kosong: halaman tidak berisi teks.")
        return False, reasons, metrics
    if "\ufffd" in stripped or _MOJIBAKE_RE.search(stripped):
        reasons.append("Teks rusak: terdeteksi kesalahan encoding (huruf Arab tampil sebagai simbol aneh).")
    if _CONTROL_RE.search(stripped):
        reasons.append("Teks rusak: terdapat karakter kontrol yang tidak semestinya.")
    if arabic < settings.ACQUISITION_MIN_ARABIC_LETTERS:
        reasons.append(
            f"Teks terlalu pendek: hanya {arabic} huruf Arab (minimal {settings.ACQUISITION_MIN_ARABIC_LETTERS})."
        )
    if letters and ratio < settings.ACQUISITION_MIN_ARABIC_RATIO:
        reasons.append(f"Sebagian besar teks bukan huruf Arab (hanya {round(ratio * 100)}% huruf Arab).")
    if raw.get("truncated"):
        reasons.append("Teks halaman terpotong: sumber menandai masih ada lanjutan.")
    return not reasons, reasons, metrics


def check_bibliographic(
    *, title: str | None, author: str | None, page_label: str | None, page_numbers: tuple[int, ...] | list[int], book_external_id: str | None
) -> tuple[bool, list[str]]:
    reasons: list[str] = []
    if not (title and title.strip()):
        reasons.append("Judul kitab tidak tersedia dari sumber.")
    if not (author and author.strip()):
        reasons.append("Nama pengarang tidak tersedia dari sumber.")
    if not (page_label or page_numbers):
        reasons.append("Nomor halaman cetak tidak tersedia dari sumber.")
    if not book_external_id:
        reasons.append("Nomor kitab di sumber tidak tersedia.")
    return not reasons, reasons


def assess_risk(subject_risk: str | None, text: str) -> tuple[str, list[str]]:
    reasons: list[str] = []
    level = "normal"
    if subject_risk == "high":
        level = "high"
        reasons.append("Topik berisiko tinggi; jawaban yang memakai teks ini akan disarankan untuk dikonsultasikan ke ulama.")
    match = _HIGH_RISK_TEXT_RE.search(text or "")
    if match:
        level = "high"
        reasons.append(f"Teks menyebut perkara berdampak besar ('{match.group(0)}'); jawaban akan dieskalasi ke ulama.")
    return level, reasons


def apply_license_policy(book: AcquisitionBook, settings: AcquisitionSettings) -> bool:
    """Apply the automatic licence policy to a book still pending. Returns True if changed.

    Human decisions (license_decided_by not starting with 'system:') are never overridden.
    """
    if book.license_status != "pending":
        return False
    if book.license_decided_by and not book.license_decided_by.startswith("system:"):
        return False
    if settings.ACQUISITION_LICENSE_POLICY != "classical_public_domain":
        return False
    limit = settings.ACQUISITION_PD_MAX_DEATH_YEAR_HIJRI
    evidence: str | None = None
    if book.author_death_year_hijri is not None and book.author_death_year_hijri <= limit:
        evidence = (
            f"Aturan domain publik klasik: pengarang wafat {book.author_death_year_hijri} H "
            f"(<= {limit} H). Sumber tahun wafat: {book.death_year_source or 'metadata sumber'}."
        )
    elif (
        settings.ACQUISITION_PD_TRUST_SHAMELA_DATE_FILTER
        and book.author_death_year_upper_bound_hijri is not None
        and book.author_death_year_upper_bound_hijri <= limit
    ):
        evidence = (
            f"Aturan domain publik klasik: katalog Syamilah menempatkan tahun wafat pengarang "
            f"<= {book.author_death_year_upper_bound_hijri} H (batas {limit} H). Sumber: "
            f"{book.death_year_source or 'filter date_to Syamilah MCP'}. Tahun wafat persis tidak "
            f"diberikan oleh sumber dan tidak ditebak."
        )
    if evidence is None:
        return False
    book.license_status = "approved"
    book.license_evidence = evidence
    book.license_decided_by = "system:classical_public_domain_policy"
    book.license_decided_at = datetime.now(UTC)
    return True


def license_check(book: AcquisitionBook | None) -> tuple[str, list[str]]:
    """Return (state, reasons) with state in approved | pending | restricted."""
    if book is None:
        return "pending", ["Lisensi kitab belum diputuskan (data kitab tidak ditemukan)."]
    if book.license_status == "approved":
        return "approved", []
    if book.license_status in ("restricted", "rejected"):
        return "restricted", [f"Lisensi kitab '{book.title or book.external_book_id}' dibatasi/ditolak oleh pemilik."]
    return "pending", [
        f"Menunggu keputusan lisensi untuk kitab '{book.title or book.external_book_id}' (disetujui sekali per kitab)."
    ]
