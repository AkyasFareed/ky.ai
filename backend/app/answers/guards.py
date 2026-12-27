"""Post-generation guards for model-knowledge text (Mode A + ruling general_context).

General model knowledge must never impersonate cited evidence. Mode A text and
``general_context`` are scanned for citation-like patterns (kitab titles,
page/juz numbers, named-scholar attributions, hadith references/gradings/chains,
Quran verse numbers, fatwa/consensus claims, reference lists). ``general_context``
is additionally scanned for any ruling/verdict vocabulary.

The heuristics are intentionally conservative: a false positive costs one
regeneration (or a dropped paragraph); a false negative could present model
memory as a kitab citation.
"""

import re
from dataclasses import dataclass

_I = re.IGNORECASE
_AR_DIGIT = r"[0-9٠-٩]"

# Known kitab / hadith-collection titles (Latin transliterations + Arabic).
_KNOWN_TITLES_LATIN = (
    r"Safinat(?:u|ul|un|us)?\s*(?:an-?|al-?)?Naj(?:a|ah)",
    r"Fath(?:ul|u\s+al|\s+al)?[-\s]?(?:Qarib|Mu['’]?in|Bari|Wahhab|Jawad)",
    r"I['’]?anat(?:ut)?[-\s]?(?:Thalibin|Talibin)",
    r"Minhaj(?:ut|\s+at)?[-\s]?(?:Thalibin|Talibin)",
    r"Tuhfat(?:ul)?[-\s]?Muhtaj",
    r"Nihayat(?:ul)?[-\s]?Muhtaj",
    r"Mughni(?:\s+al)?[-\s]?Muhtaj",
    r"al-?Majmu['’]?\b",
    r"al-?Umm\b",
    r"al-?Muhadzdzab",
    r"Ihya['’]?\s*['’]?Ulum",
    r"Bidayat(?:ul)?[-\s]?Mujtahid",
    r"Bulugh(?:ul)?[-\s]?Maram",
    r"Riyadh(?:us)?[-\s]?Shalihin",
    r"Raudhat(?:ut)?[-\s]?Thalibin",
    r"Kifayat(?:ul)?[-\s]?Akhyar",
    r"Hasyiyah\s+\w+",
    r"Syarh\s+\w+",
    r"(?:Shahih|Sahih)\s+(?:al-?)?(?:Bukhari|Muslim)",
    r"Sunan\s+(?:Abi|Abu|at-?|an-?|Ibn)",
    r"Fiqh(?:us|\s+al|\s+as)?[-\s]?Sunnah",
    r"al-?Fiqh\s+al-?Islami",
    r"Ahkamul\s+Fuqaha",
)
_KNOWN_TITLES_AR = (
    r"فتح\s+(?:المعين|القريب|الباري|الوهاب)",
    r"إعانة\s+الطالبين",
    r"منهاج\s+الطالبين",
    r"تحفة\s+المحتاج",
    r"نهاية\s+المحتاج",
    r"مغني\s+المحتاج",
    r"المجموع",
    r"سفينة\s+النجا",
    r"روضة\s+الطالبين",
    r"كفاية\s+الأخيار",
    r"إحياء\s+علوم",
    r"بلوغ\s+المرام",
    r"رياض\s+الصالحين",
    r"صحيح\s+(?:البخاري|مسلم)",
    r"سنن\s+(?:أبي\s+داود|الترمذي|النسائي|ابن\s+ماجه)",
    r"حاشية\s+\S+",
)

_GENERIC_AFTER_KITAB = (
    "fikih|fiqih|fiqh|fikh|hadis|hadits|tafsir|suci|kuning|klasik|para|ulama|mazhab|madzhab|"
    "yang|ini|itu|tersebut|rujukan|lain|induk|terverifikasi|tentang|agama|ushul|mu['’]?tabar|"
    "mu['’]?tabarah|turats|dan|atau|karya|Allah|Al-?Qur['’]?an|Taurat|Injil|Zabur"
)

CITATION_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    # --- kitab titles presented as sources ---
    (
        "kitab_title",
        re.compile(
            r"\b(?i:kitab|kitabnya|buku|karya|karyanya)\s+(?!(?i:" + _GENERIC_AFTER_KITAB + r")\b)"
            r"(?:al-|Al-|asy-|Asy-|an-|An-|at-|At-|ar-|Ar-)?[A-Z][\w'’\-]+"
        ),
    ),
    ("kitab_title", re.compile(r"\b(?:" + "|".join(_KNOWN_TITLES_LATIN) + r")", _I)),
    ("kitab_title", re.compile(r"(?:" + "|".join(_KNOWN_TITLES_AR) + r")")),
    ("kitab_title", re.compile(r"(?:في|من)\s+كتاب(?:ه)?\s+(?!الله\b)\S+")),
    # --- page / volume / juz numbers ---
    (
        "page_or_volume",
        re.compile(
            r"\b(?:hal(?:aman|\.)?|hlm\.?|juz['’]?|jilid|jld\.?|vol(?:ume|\.)?|page|pp?\.|no\.|nomor)"
            r"\s*\.?\s*" + _AR_DIGIT + "+",
            _I,
        ),
    ),
    (
        "page_or_volume",
        re.compile(r"(?:\bج|الجزء|جـ|\bص|صفحة|الصفحة|رقم)\s*\.?\s*:?\s*" + _AR_DIGIT + "+"),
    ),
    # --- named scholar attributions ---
    (
        "scholar_attribution",
        re.compile(
            r"\bmenurut\s+(?:imam|syaikh|syekh|syeikh|syaikhul|ibnu|ibn|al-|asy-|an-|ar-|as-|ad-|at-)"
            r"[^.\n]{0,60}?\b(?:dalam|di\s+dalam)\s+(?:kitab|karya|buku)",
            _I,
        ),
    ),
    (
        "scholar_attribution",
        re.compile(
            r"\b(?i:imam|syaikh|syekh|syeikh|syaikhul\s+islam|ibnu|ibn|al-?imam)\s+"
            r"(?:al-|an-|asy-|ar-|as-|at-|ad-)?[A-Z][\w'’\-]+(?:\s+(?:bin\s+)?[A-Z][\w'’\-]+){0,3}"
            r"(?:\s+(?i:rahimahullah|rahimahullahu\s+ta['’]?ala|ra\.?|r\.a\.?))?,?\s+"
            r"(?i:berkata|mengatakan|menyatakan|menegaskan|menulis|menyebutkan|meriwayatkan|"
            r"berpendapat|berfatwa|menjelaskan\s+dalam)\b"
        ),
    ),
    (
        "scholar_attribution",
        re.compile(r"\bsebagaimana\s+(?:disebutkan|dijelaskan|dinukil|dikutip|ditulis)\s+(?:oleh|dalam)\b", _I),
    ),
    (
        "scholar_attribution",
        re.compile(r"(?:قال|ذكر|نقل|أورد|نص)\s*(?:ه)?\s+(?:الإمام|الشيخ|العلامة|الحافظ|ابن\s|النووي|الشافعي|الرملي|الهيتمي)"),
    ),
    # --- hadith references, chains, gradings ---
    ("hadith_reference", re.compile(r"\bH\.?\s?R\.?\s+(?i:al-|imam\s+)?[A-Z]")),
    (
        "hadith_reference",
        re.compile(
            r"\b(?:diriwayatkan|riwayat|ditakhrij|dikeluarkan|dishahihkan|disahihkan|dihasankan|"
            r"didhaifkan)\s+(?:oleh\s+)?(?:imam\s+)?(?:al-?|at-?|an-?)?"
            r"(?:bukhari|bukhori|muslim|tirmidzi|tirmidhi|turmudzi|abu\s+daw[ou]d|nasa['’]?i|"
            r"ibnu?\s+majah|ahmad|malik|baihaqi|daraquthni|hakim|thabrani|albani)",
            _I,
        ),
    ),
    (
        "hadith_reference",
        re.compile(
            r"\b(?:hadits|hadis|hadith)\s+(?:ini|tersebut|itu)\s+(?:dinilai\s+|berstatus\s+|"
            r"derajatnya\s+|adalah\s+)?(?:shahih|sahih|hasan|dha['’]?if|da['’]?if|dhoif|"
            r"maudhu['’]?|palsu|mursal|munkar|mutawatir)",
            _I,
        ),
    ),
    (
        "hadith_reference",
        re.compile(r"\b(?:dinilai|berstatus)\s+(?:shahih|sahih|hasan|dha['’]?if|da['’]?if)\s+oleh\b", _I),
    ),
    (
        "hadith_reference",
        re.compile(
            r"\b(?:rasulullah|nabi(?:\s+muhammad)?)\s*(?:saw\.?|s\.a\.w\.?|ﷺ|shallallahu[^,:]{0,40})?"
            r"\s*,?\s*bersabda\s*[:,]?\s*[\"“«']",
            _I,
        ),
    ),
    (
        "hadith_reference",
        re.compile(
            r"\bdari\s+(?:abu|ibnu|ibn|anas|aisyah|umar|ali|abdullah|jabir|mu['’]?adz)\b[^.\n]{0,40}?"
            r"\b(?:radhiyallahu|ra\.|r\.a\.)",
            _I,
        ),
    ),
    ("hadith_reference", re.compile(r"(?:رواه|أخرجه|صححه|حسنه|ضعفه)\s+\S+")),
    ("hadith_reference", re.compile(r"(?:هو|وهو|هذا)\s+حديث\s+(?:صحيح|حسن|ضعيف|موضوع)")),
    ("hadith_reference", re.compile(r"قال\s+(?:رسول\s+الله|النبي)")),
    (
        "hadith_reference",
        re.compile(r"\bعن\s+(?:أبي|ابن|أنس|عائشة|عمر|علي|عبد\s?الله|جابر)\s+\S*\s*(?:رضي|قال)"),
    ),
    # --- Quran verse numbers / quotations ---
    (
        "quran_reference",
        re.compile(r"\bQ\.?\s?S\.?\s*(?:[\w'’\-]+\s*){0,3}[\[(:]?\s*" + _AR_DIGIT + "{1,3}", _I),
    ),
    (
        "quran_reference",
        re.compile(
            r"\b(?:surah|surat|sura)\s+[\w'’\-]+(?:\s+[\w'’\-]+)?\s*[\[(]?\s*(?:" + _AR_DIGIT
            + r"{1,3}\s*)?:\s*" + _AR_DIGIT + "{1,3}",
            _I,
        ),
    ),
    ("quran_reference", re.compile(r"\bayat\s+(?:ke-?\s*)?" + _AR_DIGIT + "+", _I)),
    ("quran_reference", re.compile(r"[\[(﴿]\s*" + _AR_DIGIT + r"{1,3}\s*:\s*" + _AR_DIGIT + r"{1,3}\s*[\])﴾]")),
    (
        "quran_reference",
        re.compile(
            r"\ballah\s+(?:swt\.?\s+|s\.w\.t\.?\s+|ta['’]?ala\s+|subhanahu\s+wa\s+ta['’]?ala\s+)?"
            r"berfirman\s*(?:dalam[^:]{0,40})?[:,]",
            _I,
        ),
    ),
    ("quran_reference", re.compile(r"(?:الآية|آية)\s*" + _AR_DIGIT + r"+|سورة\s+\S+\s*[\[(:،]?\s*" + _AR_DIGIT + "+")),
    ("quran_reference", re.compile(r"(?:قال\s+(?:الله\s+)?تعالى|﴿)")),
    # --- fatwa institutions / consensus claims ---
    (
        "fatwa_or_consensus",
        re.compile(
            r"\bfatwa\s+(?:MUI|NU|PBNU|Muhammadiyah|Majelis|Dar\s+al|Darul|Al-?Azhar|Lajnah|Komisi|"
            r"Syaikh|Syekh)",
            _I,
        ),
    ),
    (
        "fatwa_or_consensus",
        re.compile(r"\b(?:keputusan|hasil)\s+(?:bahtsul\s+masail|muktamar|munas|majelis\s+tarjih|konbes)", _I),
    ),
    (
        "fatwa_or_consensus",
        re.compile(
            r"\b(?:para\s+ulama|seluruh\s+ulama|semua\s+ulama|jumhur(?:\s+ulama)?|mayoritas\s+ulama|"
            r"empat\s+mazhab|keempat\s+mazhab|ulama\s+mazhab)\s+(?:telah\s+)?"
            r"(?:sepakat|bersepakat|berijma['’]?|berpendapat|menyatakan|mewajibkan|mengharamkan)",
            _I,
        ),
    ),
    ("fatwa_or_consensus", re.compile(r"\bijma['’]?\s+(?:ulama|para\s+ulama)\s+(?:menyatakan|bahwa|atas)\b", _I)),
    ("fatwa_or_consensus", re.compile(r"(?:أجمع|اتفق)\s+(?:العلماء|الفقهاء|الأئمة)|ذهب\s+الجمهور|قال\s+الجمهور")),
    # --- reference lists / footnotes ---
    (
        "reference_list",
        re.compile(r"(?:^|\n)\s*(?:sumber|referensi|rujukan|daftar\s+pustaka|المصادر|المراجع)\s*:", _I),
    ),
    ("reference_list", re.compile(r"\[\s*" + _AR_DIGIT + r"{1,3}\s*\]")),
)

# Explicit verdict phrasing ("hukumnya wajib"). Applied to Mode A.
VERDICT_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    (
        "ruling_statement",
        re.compile(
            r"\bhukum(?:nya)?\s+(?:[\w'’\-]+\s+){0,3}?(?:adalah\s+|ialah\s+)?"
            r"(?:wajib|fardhu|fardu|sunnah|sunah|makruh|mubah|haram|halal|boleh|tidak\s+boleh|"
            r"sah|tidak\s+sah|batal)\b",
            _I,
        ),
    ),
    (
        "ruling_statement",
        re.compile(r"\b(?:anda|kamu|engkau|saudara)\s+(?:wajib|harus|boleh|tidak\s+boleh|dilarang)\b", _I),
    ),
    ("ruling_statement", re.compile(r"حكم(?:ه|ها)?\s+(?:هو\s+)?(?:واجب|حرام|مكروه|مباح|جائز|سنة)")),
)

# Any ruling vocabulary at all. Applied to the ruling-question general_context.
RULING_VOCABULARY_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    *VERDICT_PATTERNS,
    (
        "ruling_vocabulary",
        re.compile(
            r"\b(?:wajib|fardhu|fardu|haram|makruh|mubah|halal|boleh|dibolehkan|diperbolehkan|"
            r"membolehkan|dilarang|diharamkan|mengharamkan|diwajibkan|mewajibkan|disunnahkan|"
            r"dianjurkan|sah|tidak\s+sah|batal|membatalkan|dibatalkan|harus|syarat|rukun|"
            r"terlarang|berdosa|dosa)\b",
            _I,
        ),
    ),
    (
        "ruling_vocabulary",
        re.compile(
            r"(?:يجب|واجب|حرام|يحرم|محرم|مكروه|يكره|مباح|يباح|يجوز|جائز|يبطل|باطل|يصح|"
            r"شرط|شروط|ركن|أركان|فرض|يلزم)"
        ),
    ),
)


@dataclass(frozen=True)
class GuardResult:
    passed: bool
    violations: tuple[str, ...]


def _scan(text: str, patterns: tuple[tuple[str, re.Pattern[str]], ...]) -> list[str]:
    found: list[str] = []
    for name, pattern in patterns:
        if pattern.search(text) and name not in found:
            found.append(name)
    return found


def check_general_explanation(text: str, *, self_reported: dict | None = None) -> GuardResult:
    """Mode A guard: no citation-like content and no explicit verdicts."""
    violations = _scan(text, CITATION_PATTERNS) + _scan(text, VERDICT_PATTERNS)
    if self_reported:
        if self_reported.get("mentions_specific_sources") is True:
            violations.append("self_reported_sources")
        if self_reported.get("states_ruling") is True:
            violations.append("self_reported_ruling")
    unique = tuple(dict.fromkeys(violations))
    return GuardResult(passed=not unique, violations=unique)


def check_general_context(text: str, *, states_ruling: bool | None = None) -> GuardResult:
    """Ruling-question general_context guard: citation-free AND ruling-vocabulary-free."""
    violations = _scan(text, CITATION_PATTERNS) + _scan(text, RULING_VOCABULARY_PATTERNS)
    if states_ruling is True:
        violations.append("self_reported_ruling")
    unique = tuple(dict.fromkeys(violations))
    return GuardResult(passed=not unique, violations=unique)
