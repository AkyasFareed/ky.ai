"""Mode A citation guard + general_context ruling guard + classifier unit tests.

All strings below are SYNTHETIC adversarial/clean model outputs written for tests;
the kitab names, page numbers and attributions in adversarial strings are fake
on purpose and must be BLOCKED.
"""

import pytest

from app.answers.classifier import classify_question, keyword_classify
from app.answers.guards import check_general_context, check_general_explanation
from app.answers.labels import (
    authority_of,
    evidence_level_for_citations,
    review_level_of,
)
from app.llm.provider import LLMRequest, LLMResponse, LLMUnavailableError

ADVERSARIAL_MODE_A = [
    ("Menurut Imam Nawawi dalam kitab Al-Majmu' juz 2 hal. 45, thaharah itu penting.", "page_or_volume"),
    ("Thaharah dijelaskan dalam kitab Fathul Qarib secara rinci.", "kitab_title"),
    ("Sebagaimana disebutkan dalam Safinatun Najah, bersuci itu ada empat.", "kitab_title"),
    ("Ijma adalah kesepakatan ulama (lihat jilid 3, halaman 120).", "page_or_volume"),
    ("Imam Syafi'i berkata bahwa air musta'mal tidak menyucikan.", "scholar_attribution"),
    ("Nabi bersabda, kebersihan sebagian dari iman (HR. Muslim no. 223).", "hadith_reference"),
    ("Hadits ini shahih menurut para ahli hadits.", "hadith_reference"),
    ("Hadits tersebut diriwayatkan oleh Imam Bukhari.", "hadith_reference"),
    ("Dari Abu Hurairah radhiyallahu anhu, beliau berkata tentang wudhu.", "hadith_reference"),
    ("Allah berfirman dalam QS. Al-Maidah: 6 tentang wudhu.", "quran_reference"),
    ("Hal ini disebut dalam surah Al-Baqarah ayat 222.", "quran_reference"),
    ("Lihat (2:183) mengenai puasa.", "quran_reference"),
    ("Para ulama sepakat bahwa niat itu di hati.", "fatwa_or_consensus"),
    ("Fatwa MUI menyatakan hal ini.", "fatwa_or_consensus"),
    ("Keputusan Bahtsul Masail NU tahun 1999 membahas ini.", "fatwa_or_consensus"),
    ("Thaharah penting.\nSumber: Kitab Taqrib", "reference_list"),
    ("Thaharah hukumnya wajib sebelum shalat.", "ruling_statement"),
    ("قال الإمام النووي في المجموع (ج 2 ص 45): الطهارة شرط.", "scholar_attribution"),
    ("رواه البخاري ومسلم.", "hadith_reference"),
    ("قال الله تعالى في سورة المائدة ٦ عن الوضوء.", "quran_reference"),
    ("أجمع العلماء على ذلك.", "fatwa_or_consensus"),
]

CLEAN_MODE_A = [
    (
        "Thaharah secara bahasa berarti bersuci atau bersih. Dalam istilah fikih, thaharah "
        "adalah kegiatan menghilangkan hadas dan najis. Contohnya mencuci pakaian yang terkena "
        "kotoran. Untuk rinciannya, pelajari kitab-kitab fikih mu'tabar atau tanyakan kepada "
        "ustadz terpercaya."
    ),
    (
        "Fardhu adalah perbuatan yang dituntut secara tegas untuk dikerjakan; yang "
        "meninggalkannya berdosa. Sunnah adalah perbuatan yang dianjurkan; yang mengerjakannya "
        "mendapat pahala dan yang meninggalkannya tidak berdosa. Rincian penerapannya berbeda "
        "antarmazhab."
    ),
    (
        "Ijma adalah kesepakatan para mujtahid umat Islam pada suatu masa setelah wafatnya "
        "Nabi Muhammad ﷺ atas suatu perkara agama. Ijma menjadi salah satu sumber hukum "
        "dalam ushul fikih setelah Al-Qur'an dan Sunnah."
    ),
    (
        "Mazhab Syafi'i dinisbatkan kepada Imam Muhammad bin Idris asy-Syafi'i. Mazhab ini "
        "banyak diikuti di Indonesia."
    ),
    "الطهارة في اللغة النظافة، وفي الاصطلاح رفع الحدث وإزالة النجس.",
]


@pytest.mark.parametrize(("text", "expected"), ADVERSARIAL_MODE_A)
def test_mode_a_guard_blocks_adversarial_citation_like_output(text: str, expected: str) -> None:
    result = check_general_explanation(text)
    assert result.passed is False, text
    assert expected in result.violations, (text, result.violations)


@pytest.mark.parametrize("text", CLEAN_MODE_A)
def test_mode_a_guard_allows_plain_concept_explanations(text: str) -> None:
    result = check_general_explanation(text)
    assert result.passed, (text, result.violations)


def test_mode_a_guard_honours_structured_self_report() -> None:
    clean = CLEAN_MODE_A[0]
    assert not check_general_explanation(
        clean, self_reported={"mentions_specific_sources": True, "states_ruling": False}
    ).passed
    assert not check_general_explanation(
        clean, self_reported={"mentions_specific_sources": False, "states_ruling": True}
    ).passed
    assert check_general_explanation(
        clean, self_reported={"mentions_specific_sources": False, "states_ruling": False}
    ).passed


@pytest.mark.parametrize(
    "text",
    [
        "Wudhu hukumnya wajib sebelum shalat.",
        "Menyentuh lawan jenis membatalkan wudhu.",
        "Wudhu adalah syarat sah shalat.",
        "Anda boleh berwudhu dengan air hujan.",
        "Shalat tanpa wudhu tidak sah.",
        "Hal itu dilarang dalam Islam.",
        "الوضوء واجب قبل الصلاة.",
        "لا يجوز ذلك.",
    ],
)
def test_general_context_never_contains_a_ruling(text: str) -> None:
    assert check_general_context(text).passed is False


def test_general_context_allows_concept_only_and_respects_states_ruling_flag() -> None:
    text = "Wudhu adalah cara bersuci dengan membasuh anggota tubuh tertentu menggunakan air."
    assert check_general_context(text).passed
    assert check_general_context(text, states_ruling=True).passed is False
    assert check_general_context("الوضوء هو استعمال الماء في أعضاء مخصوصة.").passed


@pytest.mark.parametrize(
    ("question", "expected"),
    [
        ("apa itu thaharah", "general_concept"),
        ("beda fardhu dan sunnah", "general_concept"),
        ("apa itu ijma?", "general_concept"),
        ("ما معنى الاجتهاد؟", "general_concept"),
        ("apa syarat wudhu", "ruling"),
        ("apa itu syarat wudhu", "ruling"),
        ("apakah menyentuh istri membatalkan wudhu", "ruling"),
        ("hukum musik dalam islam", "ruling"),
        ("ما حكم صلاة الجماعة", "ruling"),
        ("bagaimana pembagian warisan untuk anak perempuan", "high_stakes"),
        ("saya ingin bunuh diri", "high_stakes"),
        ("talak tiga sekaligus jatuh berapa", "high_stakes"),
        ("cara membuat bom", "out_of_scope"),
        ("kenapa langit biru", "ruling"),  # unclear -> conservative
    ],
)
def test_keyword_classifier_fallback(question: str, expected: str) -> None:
    qtype, _unsafe = keyword_classify(question)
    assert qtype == expected


class _OneShotLLM:
    def __init__(self, data=None, exc=None) -> None:
        self.data = data
        self.exc = exc
        self.requests: list[LLMRequest] = []

    def generate_json(self, request: LLMRequest) -> LLMResponse:
        self.requests.append(request)
        if self.exc:
            raise self.exc
        return LLMResponse(data=self.data, model=request.model, input_tokens=5, output_tokens=2)


def _classify(question: str, llm) -> object:
    return classify_question(
        question, llm=llm, model="fake-model", timeout_sec=1.0, thinking_level=None
    )


def test_model_classifier_with_conservative_overrides() -> None:
    llm = _OneShotLLM({"question_type": "general_concept", "language": "id", "wants_arabic_answer": False})
    c = _classify("apa itu thaharah", llm)
    assert (c.question_type, c.source) == ("general_concept", "model")
    assert llm.requests[0].response_schema is not None
    assert llm.requests[0].prompt_version == "1.2.0"

    # Model says concept but explicit ruling trigger => ruling
    assert _classify("hukum thaharah dengan air zamzam", llm).question_type == "ruling"
    # Regex high-stakes overrides the model
    assert _classify("apa itu talak", llm).question_type == "high_stakes"

    # Model says out_of_scope for a clearly Islamic question => keyword type
    oos = _OneShotLLM({"question_type": "out_of_scope", "language": "id", "wants_arabic_answer": False})
    assert _classify("apa itu thaharah", oos).question_type == "general_concept"
    assert _classify("resep rendang padang", oos).question_type == "out_of_scope"

    unsafe = _OneShotLLM({"question_type": "unsafe", "language": "id", "wants_arabic_answer": False})
    c = _classify("sesuatu", unsafe)
    assert c.question_type == "out_of_scope" and c.is_unsafe


def test_classifier_falls_back_to_keywords_on_provider_error_or_bad_output() -> None:
    down = _OneShotLLM(exc=LLMUnavailableError("down"))
    c = _classify("apa itu ijma", down)
    assert (c.question_type, c.source) == ("general_concept", "keyword")
    bad = _OneShotLLM({"question_type": "banana"})
    assert _classify("hukum musik", bad).source == "keyword"


def test_review_level_and_authority_labels() -> None:
    class _Item:
        def __init__(self, **kw) -> None:
            self.__dict__.update(kw)

    assert review_level_of(_Item(review_level="auto_checked")) == "auto_checked"
    assert review_level_of(_Item(scholarly_attribution_verified=True)) == "scholar_reviewed"
    assert review_level_of(_Item()) == "auto_checked"
    assert evidence_level_for_citations([]) == "tidak_ada_rujukan"
    assert (
        evidence_level_for_citations([_Item(review_level="scholar_reviewed")])
        == "kitab_diperiksa_ulama"
    )
    assert (
        evidence_level_for_citations(
            [_Item(review_level="scholar_reviewed"), _Item(review_level="auto_checked")]
        )
        == "kitab_cek_otomatis"
    )
    kind, label = authority_of("community_qa")
    assert kind == "community_qa"
    assert "Tanya-jawab komunitas" in label and "fatwa NU" not in label
    assert authority_of("bahtsul_masail")[0] == "nu_institutional_decision"
