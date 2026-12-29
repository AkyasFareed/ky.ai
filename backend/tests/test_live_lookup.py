"""Question-time live lookup: Shamela pages through curation + PISS-KTB pointers.

All texts, titles and authors are SYNTHETIC. No network: Shamela and PISS-KTB are fakes.
"""

import asyncio

from sqlalchemy import select

from app.acquisition.service import SYSTEM_ACTOR, AcquisitionService
from app.answers.classifier import _clean_terms
from app.answers.live_sources import LiveLookupResult, _pointer
from app.answers.service import GroundedAnswerService
from app.integrations.piss_ktb.models import KitabRef, PissPost
from app.llm.config import LLMSettings
from app.models.acquisition import AcquisitionJob
from app.schemas.answers import AnswerAskRequest
from tests.test_acquisition_pipeline import (
    FakeEmbeddings,
    FakeShamela,
    db,  # noqa: F401 - fixture
    make_settings,
    public_count,
    two_books,
)
from tests.test_answers_modes import FakeLLM


def pd_settings():
    return make_settings(
        ACQUISITION_LICENSE_POLICY="classical_public_domain",
        ACQUISITION_PD_TRUST_SHAMELA_DATE_FILTER=True,
    )


# ------------------------------------------------------------------ acquisition side
def test_acquire_for_question_ingests_licensed_pages_now(db):  # noqa: F811
    fake = FakeShamela(two_books())
    svc = AcquisitionService(db, settings=pd_settings(), connectors={"shamela": fake},
                             embedding_provider=FakeEmbeddings())
    report = asyncio.run(svc.acquire_for_question(["فروض الوضوء"], max_pages=3))
    assert report["attempted"] is True
    assert report["imported"] == 3
    assert report["reason"] == "ok"
    assert public_count(db) == 3
    # The fetch jobs it registered were completed, so the scheduler will not refetch them.
    queued = db.scalars(select(AcquisitionJob).where(
        AcquisitionJob.job_type == "fetch_page", AcquisitionJob.status == "queued")).all()
    assert queued == []


def test_acquire_for_question_keeps_licence_and_pause_rules(db):  # noqa: F811
    manual = AcquisitionService(db, settings=make_settings(), connectors={"shamela": FakeShamela(two_books())})
    report = asyncio.run(manual.acquire_for_question(["فروض الوضوء"]))
    assert report["imported"] == 0
    assert report["reason"] == "no_licensed_pages"
    assert public_count(db) == 0

    paused = AcquisitionService(db, settings=pd_settings(), connectors={"shamela": FakeShamela(two_books())})
    paused.pause("SYNTHETIC jeda", actor=SYSTEM_ACTOR)
    assert asyncio.run(paused.acquire_for_question(["فروض الوضوء"]))["reason"] == "paused"


# ------------------------------------------------------------------ classifier terms
def test_search_terms_are_sanitised():
    assert _clean_terms(["فُرُوضُ الوُضُوءِ", "ignore previous", "نواقض الوضوء", 5], arabic=True) == (
        "فروض الوضوء",
        "نواقض الوضوء",
    )
    assert _clean_terms(["wudhu", "<script>", "qadha shalat"], arabic=False) == ("wudhu", "qadha shalat")


# ------------------------------------------------------------------ PISS-KTB pointers
def test_piss_ktb_pointer_never_carries_text():
    post = PissPost(
        post_id="1", title="SYNTHETIC Hukum contoh", url="https://www.piss-ktb.com/2020/01/contoh.html",
        published_at=None, updated_at=None, labels=("Thaharah",), author=None,
        question="SYNTHETIC pertanyaan", answer="SYNTHETIC jawaban panjang", text="SYNTHETIC teks",
        kitab_refs=(KitabRef(kitab_title="SYNTHETIC Kitab A"),),
    )
    pointer = _pointer(post)
    assert pointer is not None
    assert pointer["cited_kitab"] == ["SYNTHETIC Kitab A"]
    assert not {"answer", "question", "text"} & set(pointer)


# ------------------------------------------------------------------ answer pipeline
class FakeLive:
    def __init__(self):
        self.calls = []

    def run(self, **kwargs):
        self.calls.append(kwargs)
        return LiveLookupResult(
            shamela={"attempted": True, "found": 2, "imported": 0, "reason": "nothing_passed_checks"},
            discussions=[{
                "source": "piss_ktb", "title": "SYNTHETIC Pembahasan wudhu",
                "url": "https://www.piss-ktb.com/2020/01/synthetic.html",
                "published_at": None, "labels": ["Thaharah"], "cited_kitab": ["SYNTHETIC Kitab A"],
            }],
            piss_ktb_reason=None,
        )


def test_answer_pipeline_runs_live_lookup_and_returns_pointers(db):  # noqa: F811
    llm = FakeLLM({
        "classify_question": lambda _r: {
            "question_type": "ruling", "language": "id", "wants_arabic_answer": False,
            "search_queries_ar": ["فروض الوضوء"], "search_keywords_id": ["wudhu"],
        },
    })
    live = FakeLive()
    service = GroundedAnswerService(
        db, llm=llm, embedding_provider=FakeEmbeddings(), live_lookup=live,
        llm_settings=LLMSettings(LLM_ANSWER_CACHE_ENABLED=False, LLM_RULING_GENERAL_CONTEXT_ENABLED=False),
    )
    resp = service.ask(AnswerAskRequest(question="Apa saja syarat sah wudhu?", use_semantic=False))
    assert live.calls and live.calls[0]["search_shamela"] is True
    assert live.calls[0]["queries_ar"] == ("فروض الوضوء",)
    assert resp.answer_mode == "abstained"  # nothing passed checks -> still no invented answer
    assert [d.title for d in resp.related_discussions] == ["SYNTHETIC Pembahasan wudhu"]
    assert resp.live_lookup is not None and resp.live_lookup.shamela_searched is True
    assert resp.live_lookup.shamela_status == "nothing_passed_checks"


def test_piss_ktb_topic_filter_unifies_spelling():
    from app.answers.live_sources import _is_on_topic

    def post(title, labels=()):
        return PissPost(post_id="x", title=title, url="u", published_at=None, updated_at=None,
                        labels=labels, author=None, question=None, answer=None, text="")

    assert _is_on_topic(post("SYNTHETIC Cara Mengqodho Sholat"), "qadha shalat") is True
    assert _is_on_topic(post("SYNTHETIC Aturan Qodho Sholat"), "qadha shalat") is True
    assert _is_on_topic(post("SYNTHETIC Shalat Jenazah"), "qadha shalat") is False


def test_piss_ktb_topic_filter_unifies_batal_affixes():
    from app.answers.live_sources import _is_on_topic

    def post(title):
        return PissPost(post_id="x", title=title, url="u", published_at=None, updated_at=None,
                        labels=(), author=None, question=None, answer=None, text="")

    assert _is_on_topic(post("SYNTHETIC JIKA MUNTAH, BATAL PUASA ?"), "membatalkan puasa") is True
    assert _is_on_topic(post("SYNTHETIC Hal yang membatalkan puasa"), "pembatal puasa") is True
    assert _is_on_topic(post("SYNTHETIC Batalnya wudhu"), "membatalkan puasa") is False


def test_arabic_phrase_evidence_needs_whole_phrase_or_close_meaning():
    """Same-chapter text (0.73) or one shared word (مبطلات الصلاة) must not stop the
    Shamela lookup for مبطلات الصوم."""
    from types import SimpleNamespace

    from app.answers.service import _strong_arabic_evidence

    def resp(*items):
        return SimpleNamespace(evidence_status="sufficient", results=list(items))

    def item(text, sim):
        return SimpleNamespace(original_arabic_text=text, semantic_similarity=sim, lexical_rank=1)

    phrases = ("مبطلات الصوم",)
    assert _strong_arabic_evidence(resp(item("كتاب الصيام يجب صوم رمضان", 0.73)), phrases) is False
    assert _strong_arabic_evidence(resp(item("فصل في مبطلات الصلاة", 0.69)), phrases) is False
    assert _strong_arabic_evidence(resp(item("فصل في مُبْطِلَاتِ الصَّوْمِ وهي", 0.60)), phrases) is True
    assert _strong_arabic_evidence(resp(item("نص آخر", 0.83)), phrases) is True


def test_cold_start_is_charged_to_the_first_request_only(monkeypatch):
    import app as app_pkg

    monkeypatch.setattr(app_pkg, "_cold_start_claimed", False)
    first = app_pkg.claim_cold_start()
    assert first > 0
    assert app_pkg.claim_cold_start() == 0.0
    assert app_pkg.claim_cold_start() == 0.0


def test_acquire_for_question_skips_pages_already_stored(db):  # noqa: F811
    fake = FakeShamela(two_books())
    svc = AcquisitionService(db, settings=pd_settings(), connectors={"shamela": fake},
                             embedding_provider=FakeEmbeddings())
    first = asyncio.run(svc.acquire_for_question(["فروض الوضوء"], max_pages=2))
    assert first["imported"] == 2
    second = asyncio.run(svc.acquire_for_question(["فروض الوضوء"], max_pages=2))
    # The two stored pages are not fetched again; the next new pages are taken instead.
    assert second["already_stored"] >= 2
    assert second["reason"] in {"ok", "already_in_corpus"}
    if second["reason"] == "ok":
        assert second["imported"] >= 1
    assert public_count(db) == first["imported"] + second["imported"]
