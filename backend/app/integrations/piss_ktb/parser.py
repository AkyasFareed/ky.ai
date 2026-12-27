"""Turn PISS-KTB Blogger feed entries into clean, privacy-redacted structures.

Guarantees:
- HTML -> text never alters Arabic characters (no Unicode normalization, no
  harakat stripping). Only HTML whitespace semantics are applied (runs of spaces
  collapse, block tags become line breaks), exactly as a browser would render.
- Asker / answerer names in the ``[Name]`` pattern, e-mail addresses, phone
  numbers, ``@handles`` and social-media links are removed from stored text.
- Kitab citations are extracted heuristically, favouring precision over recall.
- Fields the feed does not supply stay ``None``.
"""

import re
from datetime import datetime
from html.parser import HTMLParser
from typing import Any

from .models import KitabRef, PissPost

# --------------------------------------------------------------------------- HTML

_BLOCK_TAGS = {
    "address",
    "article",
    "aside",
    "blockquote",
    "dd",
    "div",
    "dl",
    "dt",
    "figcaption",
    "figure",
    "footer",
    "h1",
    "h2",
    "h3",
    "h4",
    "h5",
    "h6",
    "header",
    "hr",
    "li",
    "ol",
    "p",
    "pre",
    "section",
    "table",
    "tbody",
    "td",
    "th",
    "thead",
    "tr",
    "ul",
}
_SKIP_TAGS = {"script", "style", "noscript", "iframe", "object", "embed", "svg"}


class _TextExtractor(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.parts: list[str] = []
        self._skip_depth = 0

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag in _SKIP_TAGS:
            self._skip_depth += 1
        elif tag == "br" or tag in _BLOCK_TAGS:
            self.parts.append("\n")

    def handle_startendtag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag == "br" or tag in _BLOCK_TAGS:
            self.parts.append("\n")

    def handle_endtag(self, tag: str) -> None:
        if tag in _SKIP_TAGS:
            self._skip_depth = max(0, self._skip_depth - 1)
        elif tag in _BLOCK_TAGS:
            self.parts.append("\n")

    def handle_data(self, data: str) -> None:
        if not self._skip_depth:
            # Source newlines inside HTML are insignificant whitespace.
            self.parts.append(data.replace("\r", " ").replace("\n", " "))


_HSPACE_RE = re.compile(r"[ \t\f\v  -   　]+")


def html_to_text(html: str) -> str:
    """Render Blogger post HTML to plain text without touching Arabic characters."""
    extractor = _TextExtractor()
    extractor.feed(html or "")
    extractor.close()
    raw = "".join(extractor.parts)
    lines = [_HSPACE_RE.sub(" ", line).strip() for line in raw.split("\n")]
    text = "\n".join(lines)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


# ------------------------------------------------------------------------- Arabic

ARABIC_RANGES = "؀-ۿݐ-ݿࢠ-ࣿﭐ-﷿ﹰ-﻿"
_ARABIC_CHAR_RE = re.compile(f"[{ARABIC_RANGES}]")
_ARABIC_LETTER_RE = re.compile("[ء-يٮ-ۓۺ-ۿݐ-ݿ]")
_ARABIC_SEGMENT_RE = re.compile(
    f"[{ARABIC_RANGES}](?:[{ARABIC_RANGES} \\t0-9().,:;!?\\-«»\"“”'\\[\\]{{}}*/]*[{ARABIC_RANGES}])?"
)


def contains_arabic(text: str) -> bool:
    return bool(_ARABIC_CHAR_RE.search(text))


def extract_arabic_segments(text: str, *, min_letters: int = 3) -> tuple[str, ...]:
    """Exact Arabic substrings of ``text`` (each segment is a verbatim slice)."""
    segments: list[str] = []
    for line in text.split("\n"):
        for match in _ARABIC_SEGMENT_RE.finditer(line):
            segment = match.group(0)
            if len(_ARABIC_LETTER_RE.findall(segment)) >= min_letters:
                segments.append(segment)
    return tuple(segments)


# ---------------------------------------------------------------------- Privacy

_EMAIL_RE = re.compile(r"[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}")
_PHONE_RE = re.compile(r"(?<![\w+])(?:\+?62|0)[ \-.]?8\d(?:[ \-.]?\d){6,12}(?!\d)")
_HANDLE_RE = re.compile(r"(?<![\w.@])@[A-Za-z0-9_.]{2,30}\b")
_SOCIAL_URL_RE = re.compile(
    r"(?:https?://)?(?:www\.|m\.|web\.|mbasic\.)?"
    r"(?:facebook\.com|fb\.com|fb\.me|wa\.me|chat\.whatsapp\.com|t\.me|instagram\.com|"
    r"twitter\.com|x\.com|tiktok\.com)/\S*",
    re.IGNORECASE,
)
_BRACKET_RE = re.compile(r"[ \t]*\[\s*([^\[\]\n]{1,150}?)\s*\](\.?)")
_NAME_CHARS_RE = re.compile(r"^[A-Za-zÀ-ɏ .,'’`\-&/_]+$")
# Bracketed text starting with one of these is a reference/editorial note, not a name.
_BRACKET_KEEP_PREFIXES = (
    "qs",
    "q.s",
    "hr",
    "h.r",
    "lihat",
    "kitab",
    "juz",
    "jilid",
    "hal",
    "dalam",
    "ibid",
    "ref",
    "referensi",
    "sumber",
    "catatan",
    "note",
    "teks",
    "arab",
    "terjemah",
    "maksudnya",
    "red",
    "fathul",
    "fath",
    "i'anah",
    "i'anatut",
    "ianah",
    "hasyiyah",
    "hasyiah",
    "tuhfah",
    "tuhfatul",
    "nihayah",
    "nihayatul",
    "mughni",
    "mughnil",
    "bughyah",
    "bughyatul",
    "syarh",
    "syarah",
    "kifayah",
    "kifayatul",
    "majmu'",
    "raudhah",
    "raudlah",
    "ihya",
    "tafsir",
    "shahih",
    "sahih",
    "sunan",
    "musnad",
)
REDACTED = "[redacted]"


def _is_name_bracket(content: str) -> bool:
    content = content.strip()
    if not content or contains_arabic(content) or re.search(r"\d", content):
        return False
    if not _NAME_CHARS_RE.match(content):
        return False
    lowered = content.casefold()
    if any(lowered.startswith(prefix) for prefix in _BRACKET_KEEP_PREFIXES):
        return False
    return len(content.split()) <= 15


def redact_personal_data(text: str) -> tuple[str, int]:
    """Remove ``[Name]`` patterns, e-mails, phones, handles, social links."""
    count = 0

    def _bracket(match: re.Match[str]) -> str:
        nonlocal count
        if not _is_name_bracket(match.group(1)):
            return match.group(0)
        count += 1
        before = match.string[: match.start()].rstrip()
        # "... terima kasih. [Name]." -> "... terima kasih."  /  "Wallahu a'lam [Name]." keeps "."
        if match.group(2) and before[-1:] in {".", "!", "?", "…"}:
            return ""
        # Keep the trailing dot that ended the sentence before the name.
        if match.group(2) and before[-1:] not in {"", "\n"}:
            return match.group(2)
        return ""

    def _sub(pattern: re.Pattern[str], replacement: str, value: str) -> str:
        nonlocal count
        result, n = pattern.subn(replacement, value)
        count += n
        return result

    text = _sub(_SOCIAL_URL_RE, "", text)
    text = _sub(_EMAIL_RE, REDACTED, text)
    text = _sub(_PHONE_RE, REDACTED, text)
    text = _sub(_HANDLE_RE, REDACTED, text)
    text = _BRACKET_RE.sub(_bracket, text)
    if count:
        text = "\n".join(line.rstrip() for line in text.split("\n"))
    return text, count


# --------------------------------------------------------------------- Sections

_QUESTION_HEAD_RE = re.compile(r"(?im)^[ \t]*PERTANYAAN\b[ \t]*[:：]?[ \t]*")
_ANSWER_HEAD_RE = re.compile(r"(?im)^[ \t]*JAWABAN\b[ \t]*[:：]?[ \t]*")
_TRAILER_RE = re.compile(
    r"(?im)^[ \t]*(?:LINK[ \t]+(?:ASAL|DISKUSI|SUMBER)|SUMBER[ \t]+DISKUSI|"
    r"TAUTAN[ \t]+ASAL)\b.*",
    re.DOTALL,
)


def split_sections(text: str) -> tuple[str | None, str | None, str, bool]:
    """Return (question, answer, body_without_trailer, had_origin_link)."""
    trailer = _TRAILER_RE.search(text)
    had_link = trailer is not None
    body = text[: trailer.start()].rstrip() if trailer else text
    q_match = _QUESTION_HEAD_RE.search(body)
    a_match = _ANSWER_HEAD_RE.search(body, q_match.end() if q_match else 0)
    question: str | None = None
    answer: str | None = None
    if q_match and a_match:
        question = body[q_match.end() : a_match.start()].strip() or None
        answer = body[a_match.end() :].strip() or None
    elif a_match:
        answer = body[a_match.end() :].strip() or None
    elif q_match:
        question = body[q_match.end() :].strip() or None
    return question, answer, body.strip(), had_link


# ------------------------------------------------------------------- Citations

_LATIN_WORD = r"[A-Za-zÀ-ɏ'’`\-]+"
_KITAB_KW_RE = re.compile(r"(?i)\b(?:kitab|kitob|kitāb)\b[ \t]+")
_AUTHOR_KW = {"karya", "karangan", "susunan", "tulisan", "oleh", "buah"}
_TITLE_STOP = {
    "karya",
    "karangan",
    "susunan",
    "oleh",
    "tulisan",
    "buah",
    "hal",
    "halaman",
    "hlm",
    "juz",
    "jilid",
    "vol",
    "volume",
    "yang",
    "bahwa",
    "sebagai",
    "disebutkan",
    "dijelaskan",
    "diterangkan",
    "berikut",
    "dan",
    "di",
    "pada",
    "ini",
    "itu",
    "tersebut",
    "menyebutkan",
    "menjelaskan",
    "juga",
    "bab",
    "fasal",
    "pasal",
    "page",
    "cetakan",
    "dalam",
    "terdapat",
    "ada",
    "mengatakan",
    "beliau",
    "karena",
    "sbb",
    "sebagaimana",
    "seperti",
    "dengan",
    "untuk",
    "atau",
    "maka",
    "namun",
    "tetapi",
    "tapi",
    "kemudian",
    "lalu",
    "dari",
    "ke",
    "sbg",
    "tsb",
    "dijelaskannya",
    "disebut",
    "menerangkan",
    "keterangan",
    "ibarat",
    "ibaroh",
    "ibarohnya",
    "redaksi",
    "ketika",
    "saat",
    "bila",
    "jika",
    "kalau",
    "sudah",
    "telah",
    "pun",
}
_GENERIC_TITLE_WORDS = {
    "kuning",
    "suci",
    "fiqih",
    "fiqh",
    "fikih",
    "hadits",
    "hadis",
    "para",
    "lain",
    "lainnya",
    "mereka",
    "salaf",
    "klasik",
    "mu'tabar",
    "mu'tabaroh",
    "muktabar",
    "rujukan",
    "referensi",
    "apa",
    "mana",
    "nya",
    "kitab",
    "kitabnya",
    "lainya",
    "mana-mana",
    "kita",
    "kami",
    "saya",
    "anda",
    "beliau",
    "sama",
    "aslinya",
    "tadi",
    "fiqhiyah",
    "turats",
    "turots",
    "pegangan",
    "-",
    "al",
    # Chapter / discipline names ("Kitab thaharah" = the chapter, not a book).
    "thaharah",
    "thoharoh",
    "taharah",
    "toharoh",
    "shalat",
    "sholat",
    "salat",
    "nikah",
    "zakat",
    "puasa",
    "shiyam",
    "shaum",
    "haji",
    "hajji",
    "buyu'",
    "buyu",
    "jinayat",
    "jinayah",
    "faraidh",
    "faroidh",
    "muamalah",
    "nahwu",
    "shorof",
    "sharaf",
    "tauhid",
    "tasawuf",
    "tasawwuf",
    "akhlak",
    "adab",
    "iman",
    "ilmu",
    "jual",
    "beli",
    "janaiz",
    "jenazah",
    "thalaq",
    "talak",
    "nikahnya",
    "aqidah",
    "ushul",
    "fiqihnya",
    "fiqhnya",
    "tafsir",
    "syarah",
    "syarh",
    "matan",
    "hasyiyah",
}
# An Arabic "title" starting with one of these is an author name, not a book.
_AR_AUTHOR_HEADS = {"الشيخ", "للشيخ", "الإمام", "الامام", "للإمام", "للامام", "العلامة", "الحافظ"}
_AUTHOR_STOP = _TITLE_STOP
_VOL_RE = re.compile(
    r"(?i)(?:\b(?:juz|juz'|jilid|vol\.?|volume)|(?<![\wء-ي])(?:ج|جـ|الجزء))"
    r"[ \t]*[.:]?[ \t]*([0-9٠-٩]+|[IVXLC]+(?![\w'’]))"
)
_PAGE_RE = re.compile(
    r"(?i)(?:\b(?:hal(?:aman)?\.?|hlm\.?|h\.)|(?<![\wء-ي])(?:ص|صـ|صفحة|الصفحة))"
    r"[ \t]*[.:]?[ \t]*([0-9٠-٩]+(?:[ \t]*[-–][ \t]*[0-9٠-٩]+)?)"
)
_AR_WORD = "[ء-يً-ٰٟٮ-ۓۺ-ۿـ]+"
_AR_LEADING_TRIM = {
    "قال",
    "في",
    "انظر",
    "أنظر",
    "راجع",
    "ينظر",
    "كتاب",
    "من",
    "اهـ",
    "اه",
    "انتهى",
    "إهـ",
    "ا",
    "ه",
    "المرجع",
    "المصدر",
    "و",
}
_AR_REF_RE = re.compile(
    r"(?:^|(?<=[(\[{\-–—:.،«\"“]))[ \t]*"
    rf"(?P<title>{_AR_WORD}(?:[ \t]+{_AR_WORD}){{0,6}})"
    # A separator is required so a title ending in "ج" (e.g. المحتاج) is not split.
    r"(?:[ \t]*[،,:\-–][ \t]*|[ \t]+)"
    r"(?:(?:ج|جـ|الجزء|جزء)[ \t]*[.:]?[ \t]*(?P<vol>[0-9٠-٩]+)|(?P<vol2>[0-9٠-٩]+)[ \t]*[-–/])"
    r"[ \t]*[،,\-–]?[ \t]*(?:ص|صـ|صحيفة|الصفحة|صفحة)[ \t]*[.:]?[ \t]*(?P<page>[0-9٠-٩]+)",
    re.MULTILINE,
)
_AR_QUOTED_RE = re.compile(r"كتاب(?:ه|ها)?[ \t]*[«\"“(]([^»\"”)\n]{2,60})[»\"”)]")
_LATIN_REF_RE = re.compile(
    r"(?<![\w'’`\-])"
    rf"(?P<title>{_LATIN_WORD}(?:[ \t]+{_LATIN_WORD}){{0,5}})"
    r"[ \t]*[,:]?[ \t]*(?:juz|jilid|vol\.?)[ \t]*[.:]?[ \t]*(?P<vol>\d+|[IVX]+)"
    r"[ \t]*[,:]?[ \t]*(?:hal(?:aman)?\.?|hlm\.?|h\.)[ \t]*[.:]?[ \t]*(?P<page>\d+)",
    re.MULTILINE,
)
_TITLE_CONNECTORS = {
    "al",
    "fi",
    "fii",
    "wa",
    "li",
    "bin",
    "ibn",
    "ibnu",
    "'ala",
    "ala",
    "min",
    "an",
    "as",
    "asy",
    "ar",
    "ad",
    "at",
    "ats",
    "az",
    "adz",
    "ash",
    "fil",
    "lil",
    "bi",
    "ilal",
    "fit",
}


def _capitalized_suffix(words: list[str]) -> list[str]:
    """Longest trailing run of Capitalized words / title connectors, starting Capitalized."""
    run: list[str] = []
    for word in reversed(words):
        head = word.split("-")[0].casefold()
        if word[:1].isupper() or head in _TITLE_CONNECTORS:
            run.insert(0, word)
        else:
            break
    while run and not run[0][:1].isupper():
        run.pop(0)
    while run and run[0].casefold() in {"lihat", "referensi", "sumber", "kitab", "ref", "dalam"}:
        run.pop(0)
    return run


def _tokens(segment: str) -> list[str]:
    return segment.split()


def _clean_token(token: str) -> str:
    return token.strip(".,;:()[]\"“”'’")


def _is_generic_title(title: str) -> bool:
    raw_words = title.split()
    words = [w.casefold().strip("'’") for w in raw_words]
    if not words or len(title) < 3 or all(w in _GENERIC_TITLE_WORDS for w in words):
        return True
    # "kitab tafsir saja": generic head followed only by lowercase prose.
    return words[0] in _GENERIC_TITLE_WORDS and not any(w[:1].isupper() for w in raw_words[1:])


def _take_words(rest: str, stop: set[str], max_words: int) -> tuple[list[str], int]:
    """Consume Latin words from ``rest`` until a stop word or punctuation."""
    words: list[str] = []
    pos = 0
    for match in re.finditer(r"\S+", rest):
        raw = match.group(0)
        if contains_arabic(raw) or re.match(r"^[0-9(\[:;,]", raw):
            break
        token = _clean_token(raw)
        if not token or token.casefold() in stop or not re.fullmatch(_LATIN_WORD, token):
            break
        if token.casefold().endswith("nya") and not words:
            break  # "kitab fatwanya ..." / "kitabnya": not a title
        if (
            words
            and words[0][:1].isupper()
            and not token[:1].isupper()
            and token.split("-")[0].casefold() not in _TITLE_CONNECTORS
        ):
            break  # Capitalized title followed by ordinary prose
        words.append(token)
        pos = match.end()
        if len(words) >= max_words:
            break
        # Trailing punctuation ends the phrase (but allow initials like "M.").
        if re.search(r"[,;:()\[\]]$", raw) or (raw.endswith(".") and len(token) > 2):
            break
    return words, pos


def _window_after(text: str, start: int, end: int, limit: int = 120) -> str:
    window = text[end : min(len(text), end + limit)]
    stop = window.find("\n")
    if stop != -1:
        window = window[:stop]
    nxt = _KITAB_KW_RE.search(window)
    if nxt:
        window = window[: nxt.start()]
    return window


def _excerpt_after(text: str, pos: int, segments_index: list[tuple[int, str]]) -> str | None:
    """Arabic passage introduced right after a citation (``... hal. 28 :`` + Arabic)."""
    for seg_start, segment in segments_index:
        if seg_start < pos:
            continue
        between = text[pos:seg_start]
        if len(between) > 40 or not re.fullmatch(r"[ \t\n:.,\-–(\[]*", between):
            return None
        if ":" not in text[max(0, pos - 3) : seg_start] and "\n" not in between:
            return None
        return segment[:1500]
    return None


def _index_segments(text: str) -> list[tuple[int, str]]:
    index: list[tuple[int, str]] = []
    offset = 0
    for line in text.split("\n"):
        for match in _ARABIC_SEGMENT_RE.finditer(line):
            if len(_ARABIC_LETTER_RE.findall(match.group(0))) >= 3:
                index.append((offset + match.start(), match.group(0)))
        offset += len(line) + 1
    return index


def _trim_arabic_title(title: str) -> str:
    words = title.split()
    while words and words[0] in _AR_LEADING_TRIM:
        words.pop(0)
    return " ".join(words)


def extract_kitab_refs(text: str) -> tuple[KitabRef, ...]:
    """Heuristic kitab citation extraction (precision over recall)."""
    found: list[KitabRef] = []
    segments_index = _index_segments(text)

    # 1. "kitab <Title> [karya <Author>] [juz N] [hal. M] [:]"
    for match in _KITAB_KW_RE.finditer(text):
        rest = text[match.end() : match.end() + 200]
        title_words, consumed = _take_words(rest, _TITLE_STOP, 6)
        title = " ".join(title_words)
        if _is_generic_title(title):
            continue
        cursor = match.end() + consumed
        author: str | None = None
        after = text[cursor : cursor + 200]
        kw = re.match(r"[ \t]*(\S+)[ \t]+", after)
        if kw and _clean_token(kw.group(1)).casefold() in _AUTHOR_KW:
            author_words, used = _take_words(after[kw.end() :], _AUTHOR_STOP, 8)
            if author_words:
                author = " ".join(author_words)
                cursor += kw.end() + used
        window = _window_after(text, match.start(), cursor)
        vol = _VOL_RE.search(window)
        page = _PAGE_RE.search(window)
        tail = cursor
        for m in (vol, page):
            if m:
                tail = max(tail, cursor + m.end())
        found.append(
            KitabRef(
                kitab_title=title,
                author=author,
                volume=vol.group(1) if vol else None,
                page=page.group(1) if page else None,
                arabic_excerpt=_excerpt_after(text, tail, segments_index),
                pattern="latin_kitab_keyword",
            )
        )

    # 2. "<Latin Title> juz N hal. M" (both volume and page required)
    for match in _LATIN_REF_RE.finditer(text):
        words = _capitalized_suffix(match.group("title").split())
        if any(w.casefold() in _TITLE_STOP for w in words):
            continue
        title = " ".join(words)
        if _is_generic_title(title):
            continue
        found.append(
            KitabRef(
                kitab_title=title,
                volume=match.group("vol"),
                page=match.group("page"),
                arabic_excerpt=_excerpt_after(text, match.end(), segments_index),
                pattern="latin_juz_hal",
            )
        )

    # 3. Arabic "<title> ج N ص M"
    for match in _AR_REF_RE.finditer(text):
        title = _trim_arabic_title(match.group("title"))
        if len(_ARABIC_LETTER_RE.findall(title)) < 3 or len(title.split()) > 5:
            continue
        if title.split()[0] in _AR_AUTHOR_HEADS:
            continue
        found.append(
            KitabRef(
                kitab_title=title,
                volume=match.group("vol") or match.group("vol2"),
                page=match.group("page"),
                pattern="arabic_juz_safhah",
            )
        )

    # 4. Arabic quoted title: كتاب «...»
    for match in _AR_QUOTED_RE.finditer(text):
        title = match.group(1).strip()
        if len(_ARABIC_LETTER_RE.findall(title)) >= 3:
            found.append(KitabRef(kitab_title=title, pattern="arabic_quoted_title"))

    return _dedupe(found)


def _title_key(title: str) -> str:
    key = re.sub(r"[\s\-'’`]+", " ", title.casefold()).strip()
    return re.sub(r"^al ", "", key)


def _dedupe(refs: list[KitabRef]) -> tuple[KitabRef, ...]:
    merged: dict[tuple[str, str | None, str | None], KitabRef] = {}
    for ref in refs:
        key = (_title_key(ref.kitab_title), ref.volume, ref.page)
        existing = merged.get(key)
        if existing is None:
            merged[key] = ref
            continue
        merged[key] = KitabRef(
            kitab_title=existing.kitab_title,
            author=existing.author or ref.author,
            volume=existing.volume or ref.volume,
            page=existing.page or ref.page,
            arabic_excerpt=existing.arabic_excerpt or ref.arabic_excerpt,
            pattern=existing.pattern,
        )
    # Drop a bare-title duplicate when a located (vol/page) variant exists.
    located = {k[0] for k, v in merged.items() if v.volume or v.page}
    return tuple(v for k, v in merged.items() if v.volume or v.page or k[0] not in located)


# --------------------------------------------------------------------- Madhhab

_SHAFII_RE = re.compile(
    r"(?i)\b(?:ma[dz]{1,2}h?ab|mazhab)[ \t]+(?:imam[ \t]+)?(?:as[ \t\-]?)?sy?afi['’`]?[iI]"
    r"|\bsyafi['’`]?iyy?ah\b|الشافعية|مذهب الشافعي|مذهب الإمام الشافعي"
)
_OTHER_MADHHAB_RE = re.compile(
    r"(?i)\b(?:hanafi|hanafiyy?ah|maliki|malikiyy?ah|hanbali|hambali|hanabilah)\b"
    r"|الحنفية|المالكية|الحنابلة|مذهب أبي حنيفة|مذهب مالك|مذهب أحمد"
)


def detect_madhhab_hint(text: str) -> str | None:
    """'shafii' only when the post itself names the Shafi'i school and no other."""
    if _SHAFII_RE.search(text) and not _OTHER_MADHHAB_RE.search(text):
        return "shafii"
    return None


# ----------------------------------------------------------------------- Entries

_POST_ID_RE = re.compile(r"post-(\d+)$")


def _t(node: Any) -> str | None:
    if isinstance(node, dict):
        value = node.get("$t")
        return value if isinstance(value, str) else None
    return None


def _parse_dt(value: str | None) -> datetime | None:
    if not value:
        return None
    try:
        return datetime.fromisoformat(value)
    except ValueError:
        return None


def entry_post_id(entry: dict[str, Any]) -> str | None:
    raw = _t(entry.get("id")) or ""
    match = _POST_ID_RE.search(raw)
    return match.group(1) if match else None


def _alternate_url(entry: dict[str, Any]) -> str | None:
    for link in entry.get("link") or []:
        if link.get("rel") == "alternate" and link.get("href"):
            return str(link["href"])
    return None


def _admin_author(entry: dict[str, Any], admin_names: tuple[str, ...]) -> str | None:
    allowed = {re.sub(r"[\s\-]+", "", n.casefold()) for n in admin_names}
    for author in entry.get("author") or []:
        name = _t(author.get("name"))
        if name and re.sub(r"[\s\-]+", "", name.casefold()) in allowed:
            return name
    return None


def compose_text(question: str | None, answer: str | None, body: str) -> str:
    if question or answer:
        parts = []
        if question:
            parts.append(f"PERTANYAAN:\n{question}")
        if answer:
            parts.append(f"JAWABAN:\n{answer}")
        return "\n\n".join(parts)
    return body


def parse_entry(entry: dict[str, Any], *, admin_names: tuple[str, ...] = ("PISS-KTB",)) -> PissPost:
    """Parse one Blogger JSON feed entry (``alt=json``) into a :class:`PissPost`."""
    post_id = entry_post_id(entry)
    if post_id is None:
        raise ValueError("feed entry has no Blogger post id")
    content = entry.get("content") or entry.get("summary") or {}
    html = _t(content) or ""
    is_html = isinstance(content, dict) and content.get("type", "html") == "html"
    rendered = html_to_text(html) if is_html else html.strip()
    redacted, n_redacted = redact_personal_data(rendered)
    question, answer, body, had_link = split_sections(redacted)
    text = compose_text(question, answer, body)

    title_raw = _t(entry.get("title"))
    title = None
    if title_raw:
        title, n_title = redact_personal_data(title_raw.strip())
        n_redacted += n_title
        title = title.strip() or None

    labels = tuple(
        str(c["term"]) for c in entry.get("category") or [] if isinstance(c, dict) and c.get("term")
    )
    return PissPost(
        post_id=post_id,
        title=title,
        url=_alternate_url(entry),
        published_at=_parse_dt(_t(entry.get("published"))),
        updated_at=_parse_dt(_t(entry.get("updated"))),
        labels=labels,
        author=_admin_author(entry, admin_names),
        question=question,
        answer=answer,
        text=text,
        arabic_segments=extract_arabic_segments(text),
        kitab_refs=extract_kitab_refs(text),
        madhhab_hint=detect_madhhab_hint(text),
        redaction_count=n_redacted,
        has_origin_link=had_link,
        metadata={"content_kind": "summary" if "content" not in entry else "full"},
    )
