"""Parser tests for the PISS-KTB integration (synthetic HTML only)."""

from app.integrations.piss_ktb import (
    detect_madhhab_hint,
    extract_arabic_segments,
    extract_kitab_refs,
    html_to_text,
    parse_entry,
    redact_personal_data,
)
from app.integrations.piss_ktb.parser import split_sections
from tests.test_piss_ktb_support import ARABIC_1, ARABIC_2, make_entry


def test_html_to_text_preserves_arabic_byte_exact() -> None:
    html = f"<div>Teks: <b>{ARABIC_1}</b></div><br/><p>&nbsp;{ARABIC_2}&nbsp;</p>"
    text = html_to_text(html)
    assert ARABIC_1 in text and ARABIC_2 in text
    assert ARABIC_1.encode("utf-8") in text.encode("utf-8")
    assert ARABIC_2.encode("utf-8") in text.encode("utf-8")
    # Harakat are kept (no stripping / normalization).
    assert "َ" in text and "ِ" in text and "ْ" in text
    assert [line for line in text.split("\n") if line] == [f"Teks: {ARABIC_1}", ARABIC_2]


def test_html_entities_scripts_and_blocks() -> None:
    html = "a&amp;b<script>alert(1)</script><style>x{}</style><ul><li>satu</li><li>dua</li></ul>"
    lines = [line for line in html_to_text(html).split("\n") if line]
    assert lines == ["a&b", "satu", "dua"]


def test_arabic_segments_are_verbatim_slices() -> None:
    text = f"Kata صلُّوا atau صلَّوا.\n{ARABIC_1}\n{ARABIC_2}"
    segments = extract_arabic_segments(text)
    assert "صلُّوا" in segments and "صلَّوا" in segments
    assert ARABIC_1 in segments
    assert all(segment in text for segment in segments)
    assert any(ARABIC_2.lstrip("(") in s for s in segments)


def test_name_and_contact_redaction() -> None:
    text, count = redact_personal_data(
        "Mohon jawabannya. Terima kasih. [Budi Santoso].\n"
        "Kontak a.b@example.org, +62 812 3456 7890, 081234567890 dan @someone.\n"
        "Lihat https://www.facebook.com/profile.php?id=1 ya.\n"
        "Wallohu a'lam [Ustadz Ahmad, Kang Rofiq]."
    )
    assert "Budi" not in text and "Ahmad" not in text and "Rofiq" not in text
    assert "example.org" not in text and "3456" not in text and "081234567890" not in text
    assert "@someone" not in text and "facebook" not in text
    assert "Terima kasih.\n" in text
    assert "Wallohu a'lam." in text
    assert count >= 7


def test_redaction_keeps_references_and_arabic_brackets() -> None:
    original = f"Dalil [QS. Al-Maidah: 6], [Fathul Muin juz 1 hal 30], [ {ARABIC_2} ], [1]."
    text, count = redact_personal_data(original)
    assert text == original and count == 0


def test_redaction_no_change_without_matches() -> None:
    original = "APA SHOLLAW ?  dst.... muannats.. seperti"
    assert redact_personal_data(original) == (original, 0)


def test_split_sections() -> None:
    text = "PERTANYAAN :\nTanya?\n\nJAWABAN :\nJawab.\n\nLINK ASAL :\nhttps://x"
    assert split_sections(text) == (
        "Tanya?",
        "Jawab.",
        "PERTANYAAN :\nTanya?\n\nJAWABAN :\nJawab.",
        True,
    )
    assert split_sections("Hanya teks") == (None, None, "Hanya teks", False)


def test_kitab_citation_extraction() -> None:
    text = (
        "Sebagaimana dalam kitab Fathul Qorib karya Syaikh Ibnu Qasim al-Ghazi hal. 12 :\n"
        f"{ARABIC_1}\n"
        "Lihat juga I'anatut Tholibin juz 1 hal. 45 dan kitab thaharah pada umumnya.\n"
        "( اعانة الطالبين ج ١ ص ٤٥ )\n"
        "وفي كتاب «المجموع شرح المهذب» تفصيل\n"
        "dalam kitab fathu shomad karya Syaikh Nawawi Banten hal. 28 :\n"
    )
    refs = {ref.kitab_title: ref for ref in extract_kitab_refs(text)}
    fq = refs["Fathul Qorib"]
    assert fq.author == "Syaikh Ibnu Qasim al-Ghazi" and fq.page == "12" and fq.volume is None
    assert fq.arabic_excerpt == ARABIC_1
    it = refs["I'anatut Tholibin"]
    assert (it.volume, it.page, it.author) == ("1", "45", None)
    ar = refs["اعانة الطالبين"]
    assert (ar.volume, ar.page) == ("١", "٤٥")
    assert "المجموع شرح المهذب" in refs
    fs = refs["fathu shomad"]
    assert fs.author == "Syaikh Nawawi Banten" and fs.page == "28"
    # Chapter names and generic phrases are not books.
    assert "thaharah" not in refs
    assert len(refs) == 5


def test_arabic_title_ending_in_jim_and_dash_volume() -> None:
    refs = extract_kitab_refs("Referensi :\nتحفة المحتاج ١- ص ٢٨٢\n( نهاية المحتاج ج ٢ ص ٣ )")
    got = {(r.kitab_title, r.volume, r.page) for r in refs}
    assert got == {("تحفة المحتاج", "١", "٢٨٢"), ("نهاية المحتاج", "٢", "٣")}


def test_latin_title_stops_at_prose_and_rejects_authors() -> None:
    text = (
        "Dalam kitab Al Lubab menuturkan macam-macam hal.\n"
        "Lihat kitab fatwanya Ibnu Fulan. Kitab tafsir saja.\n"
        "( الشيخ البكري الدمياطي ج ٢ ص ١٢٥ )\n"
        "kitab Nihayatul Muhtaj juz I'anah"
    )
    titles = [(r.kitab_title, r.volume) for r in extract_kitab_refs(text)]
    assert titles == [("Al Lubab", None), ("Nihayatul Muhtaj", None)]


def test_kitab_extraction_precision_negatives() -> None:
    text = (
        "Silakan baca kitab kuning yang ada. Kitab tersebut bagus.\n"
        "Para ulama berkata bahwa juz 1 hal 2 penting.\n"
        f"{ARABIC_1}"
    )
    assert extract_kitab_refs(text) == ()


def test_madhhab_hint_only_when_stated_alone() -> None:
    assert detect_madhhab_hint("Menurut madzhab Syafi'i wajib.") == "shafii"
    assert detect_madhhab_hint("وهو مذهب الشافعي") == "shafii"
    assert detect_madhhab_hint("Menurut madzhab Syafi'i wajib, Hanafi tidak.") is None
    assert detect_madhhab_hint("Imam Syafi'i rahimahullah") is None
    assert detect_madhhab_hint("Tidak disebutkan") is None


def test_parse_entry_full() -> None:
    post = parse_entry(make_entry())
    assert post.post_id == "1111111111111111111"
    assert post.title == "9001. HUKUM LUPA NIAT WUDHU ?"
    assert post.url == "https://www.piss-ktb.com/2026/01/9001.html"
    assert post.labels == ("Fiqih Thoharoh",)
    assert (
        post.published_at is not None and post.published_at.utcoffset().total_seconds() == 7 * 3600
    )
    assert post.author is None  # "Unknown" is not the site/admin account
    assert post.question and post.question.startswith("Assalamu'alaikum")
    assert post.question.endswith("Terima kasih.")
    assert post.answer and "Wallohu a'lam." in post.answer
    for leaked in ("Budi", "Santoso", "Ahmad", "Rofiq", "example.com", "7890", "@budi", "facebook"):
        assert leaked not in post.text
    assert ARABIC_1 in post.text and ARABIC_2 in post.text
    assert ARABIC_1 in post.arabic_segments
    assert post.text.startswith("PERTANYAAN:\n") and "\n\nJAWABAN:\n" in post.text
    assert "LINK ASAL" not in post.text and post.has_origin_link
    assert post.madhhab_hint == "shafii"
    titles = {r.kitab_title for r in post.kitab_refs}
    assert {"Fathul Qorib", "I'anatut Tholibin", "اعانة الطالبين", "Fathul Muin"} <= titles
    assert "المجموع شرح المهذب" in titles


def test_parse_entry_admin_author_and_missing_fields() -> None:
    entry = make_entry(author="PISS-KTB", html="Hanya jawaban singkat tanpa heading.")
    del entry["published"]
    entry["link"] = []
    post = parse_entry(entry, admin_names=("PISS-KTB",))
    assert post.author == "PISS-KTB"
    assert post.published_at is None and post.url is None
    assert post.question is None and post.answer is None
    assert post.text == "Hanya jawaban singkat tanpa heading."
    assert post.kitab_refs == () and post.madhhab_hint is None
