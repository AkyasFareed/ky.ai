"""Deterministic Arabic and Indonesian search normalization utilities.

Original Arabic text (`passages.original_arabic_text`) is immutable and MUST
NEVER be overwritten by any function in this module.

Two distinct Arabic normalization levels are enforced:
1. `normalize_arabic_exact()` — conservative diacritic/tatweel removal only,
   preserving taa marbuta (`ة` vs `ه`), alif maqsurah (`ى` vs `ي`), and all
   hamza forms (`أ`, `إ`, `آ`, `ؤ`, `ئ`, `ء`). Safe for exact phrase matching.
2. `normalize_arabic_search_text()` — broad search-only normalization that
   additionally folds alef variants (`أ إ آ ٱ -> ا`), folds `ى -> ي`, and
   strips Arabic/Latin punctuation. `ة -> ه` folding is disabled by default to
   avoid conflating distinct Arabic/fiqh terms (e.g., حكمة vs حكمه).
"""

import re
import unicodedata

# Arabic harakat / tashkeel, superscript alef, Quranic annotation signs, tatweel.
_ARABIC_DIACRITICS_RE = re.compile(r"[\u0610-\u061A\u064B-\u065F\u0670\u06D6-\u06ED\u0640]")
_WHITESPACE_RE = re.compile(r"\s+")

# Arabic and common punctuation removed ONLY in broad normalized search text.
_SEARCH_PUNCTUATION_RE = re.compile(
    r"[،؛؟۔«»\"'“”‘’`~!@#$%^&*()_+=\[\]{}|\\;:<>,.?/—–\-]+"
)

# For Indonesian: strip decorative punctuation while keeping apostrophes/hyphens
# inside fiqh transliterations (e.g., syafi'i, mu'tamad, khulu', al-majmu').
_ID_PUNCTUATION_RE = re.compile(r"[،؛؟«»\"“”`~!@#$%^&*()_+=\[\]{}|\\;:<>,.?/]+")


def strip_arabic_diacritics(text: str) -> str:
    """Remove Arabic diacritics (harakat/tashkeel) and tatweel without altering base letters."""
    return _ARABIC_DIACRITICS_RE.sub("", text)


def normalize_arabic_exact(text: str) -> str:
    """Conservative normalization for exact phrase matching.

    Removes only harakat/tashkeel and tatweel and collapses whitespace.
    Preserves `ة` vs `ه`, `ى` vs `ي`, and all hamza forms (`أ/إ/آ/ؤ/ئ/ء`).
    """
    normalized = unicodedata.normalize("NFC", text)
    normalized = strip_arabic_diacritics(normalized)
    normalized = _WHITESPACE_RE.sub(" ", normalized).strip()
    return normalized


def normalize_arabic_search_text(
    original_text: str,
    *,
    fold_taa_marbuta: bool = False,
) -> str:
    """Produce a broad search-only normalized Arabic string without mutating original text.

    By default `fold_taa_marbuta=False` so distinct fiqh/Arabic terms are not
    silently merged. Use `normalize_arabic_exact()` for exact phrase queries.
    """
    text = unicodedata.normalize("NFC", original_text)
    text = strip_arabic_diacritics(text)
    # Normalize alef variants (including alef wasla U+0671)
    text = (
        text.replace("أ", "ا")
        .replace("إ", "ا")
        .replace("آ", "ا")
        .replace("ٱ", "ا")
    )
    text = text.replace("ى", "ي")
    if fold_taa_marbuta:
        text = text.replace("ة", "ه")
    text = _SEARCH_PUNCTUATION_RE.sub(" ", text)
    text = _WHITESPACE_RE.sub(" ", text).strip()
    return text


def normalize_indonesian_search_text(text: str) -> str:
    """Normalize Indonesian query text without over-normalizing fiqh terminology."""
    normalized = unicodedata.normalize("NFC", text).lower()
    normalized = _ID_PUNCTUATION_RE.sub(" ", normalized)
    normalized = _WHITESPACE_RE.sub(" ", normalized).strip()
    return normalized
