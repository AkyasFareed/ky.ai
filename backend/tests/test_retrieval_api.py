"""Comprehensive API & evaluation tests for Sprint 5 Batch B retrieval endpoints.

All fixtures below use clearly labeled SYNTHETIC test data (never real kitab citations).
"""

import hashlib
import uuid

from fastapi.testclient import TestClient
from sqlalchemy import Engine

from app.api.v1.retrieval import get_embedding_provider
from app.db.session import create_session_factory
from app.models.book import Book, Edition, Volume
from app.models.enums import LicenseStatus, Madhhab, SourceType, VerificationStatus
from app.models.ingestion import IngestionStagingRecord
from app.models.knowledge import Page, Passage, PassagePage
from app.models.source import Source
from app.retrieval.embeddings import EmbeddingPipelineService, EmbeddingSpec
from app.retrieval.evaluation import (
    ALL_QUERY_CATEGORIES,
    RetrievalEvaluator,
    build_provisional_synthetic_eval_cases,
    compute_abstention_accuracy,
    mrr_at_k,
    ndcg_at_k,
    precision_at_k,
    recall_at_k,
    seed_provisional_synthetic_eval_corpus,
)
from app.retrieval.hybrid import HybridRetrievalEngine
from app.retrieval.normalization import normalize_arabic_search_text


class _DeterministicApiFakeProvider:
    """Tiny 4-dim deterministic provider for API tests without external API calls."""

    def __init__(self) -> None:
        self._spec = EmbeddingSpec(
            model_name="fake-api-embed",
            model_version="v1",
            dimensions=4,
        )

    @property
    def spec(self) -> EmbeddingSpec:
        return self._spec

    def embed_text(self, text: str, *, task_type: str) -> list[float]:
        _ = task_type
        lowered = text.lower()
        if "الوضوء" in text or "wudhu" in lowered:
            return [1.0, 0.0, 0.0, 0.0]
        if "الزكاة" in text or "zakat" in lowered:
            return [0.0, 1.0, 0.0, 0.0]
        return [0.0, 0.0, 0.0, 1.0]


def _seed_api_synthetic_fixture(session):
    """Seed SYNTHETIC verified, unverified, unlicensed, cross-madhhab, and staging records."""
    approved_src = Source(
        name="SYNTHETIC-API-APPROVED-SOURCE",
        source_type=SourceType.CLASSICAL_BOOK.value,
        institution_or_publisher="SYNTHETIC-PUBLISHER",
        license_status=LicenseStatus.APPROVED.value,
        verification_status=VerificationStatus.VERIFIED.value,
    )
    unapproved_src = Source(
        name="SYNTHETIC-API-UNAPPROVED-SOURCE",
        source_type=SourceType.CLASSICAL_BOOK.value,
        license_status=LicenseStatus.PENDING.value,
        verification_status=VerificationStatus.VERIFIED.value,
    )
    session.add_all([approved_src, unapproved_src])
    session.flush()

    book_s = Book(
        source_id=approved_src.id,
        title_arabic="كتاب شافعي اصطناعي للواجهة",
        title_latin="SYNTHETIC API Shafi'i Book",
        author_arabic="مؤلف اصطناعي",
        author_latin="SYNTHETIC Author",
        madhhab=Madhhab.SHAFII.value,
        verification_status=VerificationStatus.VERIFIED.value,
    )
    book_h = Book(
        source_id=approved_src.id,
        title_arabic="كتاب حنفي اصطناعي للواجهة",
        title_latin="SYNTHETIC API Hanafi Book",
        author_latin="SYNTHETIC Hanafi Author",
        madhhab=Madhhab.HANAFI.value,
        verification_status=VerificationStatus.VERIFIED.value,
    )
    session.add_all([book_s, book_h])
    session.flush()

    ed_s = Edition(
        book_id=book_s.id,
        edition_identifier="syn-api-ed-s",
        edition_fingerprint=hashlib.sha256(b"syn-api-ed-s").hexdigest(),
        publisher="SYNTHETIC Dar",
        publication_year=2025,
        license_status=LicenseStatus.APPROVED.value,
        verification_status=VerificationStatus.VERIFIED.value,
    )
    ed_h = Edition(
        book_id=book_h.id,
        edition_identifier="syn-api-ed-h",
        edition_fingerprint=hashlib.sha256(b"syn-api-ed-h").hexdigest(),
        publisher="SYNTHETIC Dar",
        license_status=LicenseStatus.APPROVED.value,
        verification_status=VerificationStatus.VERIFIED.value,
    )
    session.add_all([ed_s, ed_h])
    session.flush()

    vol_s = Volume(edition_id=ed_s.id, volume_number=1)
    vol_h = Volume(edition_id=ed_h.id, volume_number=1)
    session.add_all([vol_s, vol_h])
    session.flush()

    pg_s1 = Page(
        edition_id=ed_s.id,
        volume_id=vol_s.id,
        page_number=21,
        printed_page_label="21",
        image_uri="s3://internal-private-bucket/secret-scan-21.png",
    )
    pg_s2 = Page(
        edition_id=ed_s.id,
        volume_id=vol_s.id,
        page_number=22,
        printed_page_label="22",
        image_uri="s3://internal-private-bucket/secret-scan-22.png",
    )
    pg_h1 = Page(
        edition_id=ed_h.id,
        volume_id=vol_h.id,
        page_number=9,
        printed_page_label="9",
    )
    session.add_all([pg_s1, pg_s2, pg_h1])
    session.flush()

    p_prev = Passage(
        source_id=approved_src.id,
        edition_id=ed_s.id,
        volume_id=vol_s.id,
        page_id=pg_s1.id,
        original_arabic_text="SYNTHETIC: باب الطهارة",
        normalized_search_text=normalize_arabic_search_text("SYNTHETIC: باب الطهارة"),
        text_transcription_verified=True,
        scholarly_attribution_verified=True,
        verification_status=VerificationStatus.VERIFIED.value,
        madhhab=Madhhab.SHAFII.value,
        content_hash=hashlib.sha256(b"api-prev").hexdigest(),
    )
    p_wudhu_s = Passage(
        source_id=approved_src.id,
        edition_id=ed_s.id,
        volume_id=vol_s.id,
        page_id=pg_s1.id,
        original_arabic_text="SYNTHETIC: شُرُوطُ الْوُضُوءِ الإِسْلَامُ",
        normalized_search_text=normalize_arabic_search_text(
            "SYNTHETIC: شُرُوطُ الْوُضُوءِ الإِسْلَامُ"
        ),
        indonesian_translation="SYNTHETIC: Syarat wudhu adalah Islam.",
        translation_verification_status=VerificationStatus.VERIFIED.value,
        text_transcription_verified=True,
        scholarly_attribution_verified=True,
        verification_status=VerificationStatus.VERIFIED.value,
        madhhab=Madhhab.SHAFII.value,
        content_hash=hashlib.sha256(b"api-wudhu-s").hexdigest(),
    )
    p_zakat_unverified_tr = Passage(
        source_id=approved_src.id,
        edition_id=ed_s.id,
        volume_id=vol_s.id,
        page_id=pg_s2.id,
        original_arabic_text="SYNTHETIC: تَجِبُ الزَّكَاةُ فِي الذَّهَبِ",
        normalized_search_text=normalize_arabic_search_text(
            "SYNTHETIC: تَجِبُ الزَّكَاةُ فِي الذَّهَبِ"
        ),
        indonesian_translation="TERJEMAHAN RAHASIA BELUM DIVERIFIKASI TENTANG ZAKAT.",
        translation_verification_status=VerificationStatus.PENDING.value,
        text_transcription_verified=True,
        scholarly_attribution_verified=True,
        verification_status=VerificationStatus.VERIFIED.value,
        madhhab=Madhhab.SHAFII.value,
        content_hash=hashlib.sha256(b"api-zakat-unverified-tr").hexdigest(),
    )
    p_hanafi = Passage(
        source_id=approved_src.id,
        edition_id=ed_h.id,
        volume_id=vol_h.id,
        page_id=pg_h1.id,
        original_arabic_text="SYNTHETIC: شروط الوضوء عند الحنفية",
        normalized_search_text=normalize_arabic_search_text("SYNTHETIC: شروط الوضوء عند الحنفية"),
        indonesian_translation="SYNTHETIC: Syarat wudhu menurut Hanafi.",
        translation_verification_status=VerificationStatus.VERIFIED.value,
        text_transcription_verified=True,
        scholarly_attribution_verified=True,
        verification_status=VerificationStatus.VERIFIED.value,
        madhhab=Madhhab.HANAFI.value,
        content_hash=hashlib.sha256(b"api-wudhu-h").hexdigest(),
    )
    # Ineligible passages that must NEVER appear in public retrieval
    p_pending = Passage(
        source_id=approved_src.id,
        edition_id=ed_s.id,
        volume_id=vol_s.id,
        page_id=pg_s1.id,
        original_arabic_text="SYNTHETIC: شروط الوضوء غير موثق",
        normalized_search_text=normalize_arabic_search_text("SYNTHETIC: شروط الوضوء غير موثق"),
        indonesian_translation="SYNTHETIC: Syarat wudhu belum terverifikasi.",
        translation_verification_status=VerificationStatus.VERIFIED.value,
        text_transcription_verified=True,
        scholarly_attribution_verified=True,
        verification_status=VerificationStatus.PENDING.value,
        madhhab=Madhhab.SHAFII.value,
        content_hash=hashlib.sha256(b"api-pending").hexdigest(),
    )
    p_unlicensed = Passage(
        source_id=unapproved_src.id,
        locator_type="fatwa_number",
        locator_value="SYN-UNLICENSED-001",
        original_arabic_text="SYNTHETIC: شروط الوضوء مصدر غير مرخص",
        normalized_search_text=normalize_arabic_search_text(
            "SYNTHETIC: شروط الوضوء مصدر غير مرخص"
        ),
        indonesian_translation="SYNTHETIC: Syarat wudhu sumber tanpa lisensi.",
        translation_verification_status=VerificationStatus.VERIFIED.value,
        text_transcription_verified=True,
        scholarly_attribution_verified=True,
        verification_status=VerificationStatus.VERIFIED.value,
        madhhab=Madhhab.SHAFII.value,
        content_hash=hashlib.sha256(b"api-unlicensed").hexdigest(),
    )
    session.add_all(
        [p_prev, p_wudhu_s, p_zakat_unverified_tr, p_hanafi, p_pending, p_unlicensed]
    )
    session.flush()

    p_wudhu_s.previous_passage_id = p_prev.id
    session.add_all(
        [
            PassagePage(
                passage_id=p_wudhu_s.id,
                page_id=pg_s1.id,
                edition_id=ed_s.id,
                volume_id=vol_s.id,
                page_order=1,
                sequence_on_page=2,
            ),
            PassagePage(
                passage_id=p_wudhu_s.id,
                page_id=pg_s2.id,
                edition_id=ed_s.id,
                volume_id=vol_s.id,
                page_order=2,
                sequence_on_page=1,
            ),
        ]
    )

    # Seed a staging record that must NEVER leak into public retrieval
    staging = IngestionStagingRecord(
        provider="shamela_mcp",
        source_type=SourceType.CLASSICAL_BOOK.value,
        original_arabic_text="SYNTHETIC: شروط الوضوء من جدول staging",
        normalized_search_text=normalize_arabic_search_text(
            "SYNTHETIC: شروط الوضوء من جدول staging"
        ),
        indonesian_translation="SYNTHETIC: Syarat wudhu dari staging.",
        external_reference_id="shamela-staging-wudhu-999",
        content_hash=hashlib.sha256(b"staging-wudhu-999").hexdigest(),
        dedup_key="shamela-staging-wudhu-999",
    )
    session.add(staging)
    session.commit()

    return {
        "prev": p_prev,
        "wudhu_s": p_wudhu_s,
        "zakat_unverified_tr": p_zakat_unverified_tr,
        "hanafi": p_hanafi,
        "pending": p_pending,
        "unlicensed": p_unlicensed,
    }


def test_retrieval_search_request_validation(client: TestClient) -> None:
    # Empty query
    assert client.post("/api/v1/retrieval/search", json={"query": ""}).status_code == 422
    # Whitespace-only query
    assert client.post("/api/v1/retrieval/search", json={"query": "   \t\n  "}).status_code == 422
    # Empty quoted query
    assert client.post("/api/v1/retrieval/search", json={"query": '""'}).status_code == 422
    # Exceeds max 1000 chars
    assert client.post("/api/v1/retrieval/search", json={"query": "a" * 1001}).status_code == 422
    # Invalid madhhab
    assert (
        client.post(
            "/api/v1/retrieval/search",
            json={"query": "wudhu", "madhhab": "zahiri"},
        ).status_code
        == 422
    )
    # Invalid language_preference
    assert (
        client.post(
            "/api/v1/retrieval/search",
            json={"query": "wudhu", "language_preference": "en"},
        ).status_code
        == 422
    )
    # Out-of-range limit and offset
    assert (
        client.post("/api/v1/retrieval/search", json={"query": "wudhu", "limit": 0}).status_code
        == 422
    )
    assert (
        client.post("/api/v1/retrieval/search", json={"query": "wudhu", "limit": 51}).status_code
        == 422
    )
    assert (
        client.post("/api/v1/retrieval/search", json={"query": "wudhu", "offset": -1}).status_code
        == 422
    )


def test_retrieval_search_public_eligibility_shafii_default_and_living_reference(
    client: TestClient,
    test_engine: Engine,
) -> None:
    sf = create_session_factory(test_engine)
    provider = _DeterministicApiFakeProvider()
    with sf() as session:
        seeded = _seed_api_synthetic_fixture(session)
        EmbeddingPipelineService(session, provider).embed_passage_ids(
            [
                seeded["wudhu_s"].id,
                seeded["zakat_unverified_tr"].id,
                seeded["hanafi"].id,
            ]
        )

    client.app.dependency_overrides[get_embedding_provider] = lambda: provider
    try:
        # 1. Default Shafi'i search: returns ONLY verified+licensed Shafi'i passage
        resp = client.post(
            "/api/v1/retrieval/search",
            json={"query": "syarat wudhu"},
        )
        assert resp.status_code == 200
        body = resp.json()

        assert body["query"]["raw_query"] == "syarat wudhu"
        assert body["query"]["detected_language"] == "id"
        assert body["query"]["is_exact_phrase"] is False
        assert body["madhhab_filter"] == "shafii"
        assert body["include_all_madhhabs"] is False
        assert body["evidence_status"] == "sufficient"
        assert body["no_evidence_message"] is None
        assert body["total_returned"] == 1
        assert "total_ms" in body["stage_timings_ms"]

        item = body["results"][0]
        assert item["passage_id"] == str(seeded["wudhu_s"].id)
        assert set(item["retrieval_methods"]) == {"lexical", "semantic"}
        assert "dual_method_boost" in item["rerank_signals"]
        assert item["indonesian_translation"] == "SYNTHETIC: Syarat wudhu adalah Islam."
        assert item["verification"] == {
            "source_metadata_verified": True,
            "arabic_transcription_verified": True,
            "translation_verified": True,
            "scholarly_attribution_verified": True,
            "license_approved": True,
        }
        assert item["printed_page_labels"] == ["21", "22"]
        assert len(item["page_ids"]) == 2
        assert item["previous_passage_id"] == str(seeded["prev"].id)
        assert item["living_reference_path"] == f"/references/{seeded['wudhu_s'].id}"
        assert item["bibliographic"]["title_latin"] == "SYNTHETIC API Shafi'i Book"
        assert item["bibliographic"]["publication_year"] == 2025
        assert item["source_name"] == "SYNTHETIC-API-APPROVED-SOURCE"
        assert item["source_type"] == "classical_book"
        assert item["book_title_arabic"] == "كتاب شافعي اصطناعي للواجهة"
        assert item["book_title_latin"] == "SYNTHETIC API Shafi'i Book"
        assert item["edition_identifier"] == "syn-api-ed-s"
        assert item["volume_number"] == 1

        # Ensure internal storage URIs and staging records NEVER leak in JSON payload
        raw_json = resp.text
        assert "s3://internal-private-bucket" not in raw_json
        assert "shamela-staging-wudhu-999" not in raw_json
        assert "غير موثق" not in raw_json
        assert "غير مرخص" not in raw_json

        # 2. Cross-madhhab search via include_all_madhhabs=True returns Shafi'i + Hanafi
        cross_resp = client.post(
            "/api/v1/retrieval/search",
            json={"query": "شروط الوضوء", "include_all_madhhabs": True},
        )
        assert cross_resp.status_code == 200
        cross_body = cross_resp.json()
        assert cross_body["madhhab_filter"] is None
        assert cross_body["include_all_madhhabs"] is True
        returned_ids = {r["passage_id"] for r in cross_body["results"]}
        assert returned_ids == {str(seeded["wudhu_s"].id), str(seeded["hanafi"].id)}

        # 3. Cross-madhhab via madhhab="all" and pagination offset=1, limit=1
        paged_resp = client.post(
            "/api/v1/retrieval/search",
            json={"query": "شروط الوضوء", "madhhab": "all", "limit": 1, "offset": 1},
        )
        assert paged_resp.status_code == 200
        paged_body = paged_resp.json()
        assert paged_body["total_returned"] == 1
        assert paged_body["results"][0]["passage_id"] in returned_ids
        assert paged_body["results"][0]["passage_id"] != cross_body["results"][0]["passage_id"]
    finally:
        client.app.dependency_overrides.clear()


def test_retrieval_search_strips_unverified_translation_and_abstains_honestly(
    client: TestClient,
    test_engine: Engine,
) -> None:
    sf = create_session_factory(test_engine)
    with sf() as session:
        seeded = _seed_api_synthetic_fixture(session)

    # 1. Searching in Arabic finds the verified Arabic passage, but strips its unverified translation
    resp = client.post(
        "/api/v1/retrieval/search",
        json={"query": "الزكاة في الذهب", "use_semantic": False},
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["total_returned"] == 1
    item = body["results"][0]
    assert item["passage_id"] == str(seeded["zakat_unverified_tr"].id)
    assert item["indonesian_translation"] is None
    assert item["verification"]["translation_verified"] is False
    assert "TERJEMAHAN RAHASIA" not in resp.text

    # 2. Searching Indonesian terms that ONLY exist in an unverified translation yields no evidence
    unverified_id_resp = client.post(
        "/api/v1/retrieval/search",
        json={"query": "TERJEMAHAN RAHASIA BELUM DIVERIFIKASI", "use_semantic": False},
    )
    assert unverified_id_resp.status_code == 200
    unverified_body = unverified_id_resp.json()
    assert unverified_body["evidence_status"] == "insufficient_evidence"
    assert unverified_body["total_returned"] == 0
    assert unverified_body["results"] == []
    assert unverified_body["no_evidence_message"] is not None
    assert "rujukan" in unverified_body["no_evidence_message"].lower()

    # 3. Arabic language preference yields Arabic abstention message
    ar_empty = client.post(
        "/api/v1/retrieval/search",
        json={
            "query": "موضوع غير موجود إطلاقا",
            "language_preference": "ar",
            "use_semantic": False,
        },
    )
    assert ar_empty.status_code == 200
    ar_body = ar_empty.json()
    assert ar_body["evidence_status"] == "insufficient_evidence"
    assert ar_body["no_evidence_message"] is not None
    assert "دليل" in ar_body["no_evidence_message"]


def test_evaluation_metrics_math_and_provisional_synthetic_suite(
    test_engine: Engine,
) -> None:
    # 1. Verify pure IR metric formulas directly
    id1, id2, id3, id4 = uuid.uuid4(), uuid.uuid4(), uuid.uuid4(), uuid.uuid4()
    retrieved = [id3, id1, id4, id2]
    relevant = {id1, id2}

    assert recall_at_k(retrieved, relevant, 5) == 1.0
    assert recall_at_k(retrieved, relevant, 2) == 0.5
    assert precision_at_k(retrieved, relevant, 5) == 0.4
    assert mrr_at_k(retrieved, relevant, 10) == 0.5  # first relevant at rank 2
    assert 0.0 < ndcg_at_k(retrieved, relevant, 10) < 1.0
    assert ndcg_at_k([id1, id2], relevant, 10) == 1.0
    assert compute_abstention_accuracy([False, True, True], [False, True, False]) == round(2 / 3, 6)

    # 2. Run the provisional SYNTHETIC 10-category evaluation suite end-to-end
    sf = create_session_factory(test_engine)
    with sf() as session:
        corpus = seed_provisional_synthetic_eval_corpus(session)
        cases = build_provisional_synthetic_eval_cases(corpus)
        assert len(cases) == 10
        assert {c.category for c in cases} == set(ALL_QUERY_CATEGORIES)

        engine = HybridRetrievalEngine(session)
        evaluator = RetrievalEvaluator()
        report = evaluator.evaluate(
            engine,
            cases,
            suite_name="provisional-synthetic-10cat-v1",
            is_synthetic=True,
            use_semantic=False,
        )

        assert report.is_synthetic is True
        assert "SYNTHETIC" in report.disclaimer
        assert report.total_cases == 10
        assert report.answerable_cases == 9
        assert report.abstention_cases == 1
        assert report.mean_recall_at_5 > 0.8
        assert report.mean_recall_at_10 > 0.8
        assert report.mean_mrr_at_10 > 0.8
        assert report.mean_ndcg_at_10 > 0.8
        assert report.abstention_accuracy == 1.0
        assert "total_ms" in report.mean_stage_timings_ms
        assert set(report.per_category_summary.keys()) == set(ALL_QUERY_CATEGORIES)
