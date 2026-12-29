"""Deterministic unit tests for Sprint 5 Batch A: embeddings, semantic & hybrid ranking.

All fixtures below use clearly labeled SYNTHETIC test data (never real kitab citations).
PostgreSQL 16 + pgvector HNSW and live Gemini embedding tests run separately via Podman.
"""

import hashlib

from sqlalchemy import Engine

from app.db.session import create_session_factory
from app.models.book import Book, Edition, Volume
from app.models.enums import LicenseStatus, Madhhab, SourceType, VerificationStatus
from app.models.knowledge import Page, Passage, PassagePage
from app.models.retrieval import PassageEmbedding
from app.models.source import Source
from app.retrieval.embeddings import (
    EmbeddingError,
    EmbeddingPipelineService,
    EmbeddingSpec,
    build_passage_embedding_input,
)
from app.retrieval.hybrid import HybridRetrievalEngine
from app.retrieval.normalization import normalize_arabic_search_text
from app.retrieval.semantic import SemanticRetriever


class _DeterministicFakeProvider:
    """Tiny 4-dim deterministic provider for unit testing without external API calls."""

    def __init__(self, *, model_name: str = "fake-embed", model_version: str = "v1") -> None:
        self._spec = EmbeddingSpec(
            model_name=model_name,
            model_version=model_version,
            dimensions=4,
        )
        self.calls = 0

    @property
    def spec(self) -> EmbeddingSpec:
        return self._spec

    def embed_text(self, text: str, *, task_type: str) -> list[float]:
        _ = task_type
        self.calls += 1
        lowered = text.lower()
        if "الوضوء" in text or "wudhu" in lowered:
            return [1.0, 0.0, 0.0, 0.0]
        if "الزكاة" in text or "zakat" in lowered:
            return [0.0, 1.0, 0.0, 0.0]
        return [0.0, 0.0, 1.0, 0.0]


class _FailingProvider:
    def __init__(self) -> None:
        self._spec = EmbeddingSpec(model_name="broken", model_version="v1", dimensions=4)

    @property
    def spec(self) -> EmbeddingSpec:
        return self._spec

    def embed_text(self, text: str, *, task_type: str) -> list[float]:
        raise EmbeddingError("Simulated embedding provider outage.")


def _seed_synthetic_corpus(session):
    src = Source(
        name="SYNTHETIC-HYBRID-SOURCE",
        source_type=SourceType.CLASSICAL_BOOK.value,
        license_status=LicenseStatus.APPROVED.value,
        verification_status=VerificationStatus.VERIFIED.value,
    )
    session.add(src)
    session.flush()

    book_shafii = Book(
        source_id=src.id,
        title_arabic="كتاب شافعي اصطناعي",
        title_latin="Synthetic Shafi'i Book",
        author_latin="Synthetic Author",
        madhhab=Madhhab.SHAFII.value,
        verification_status=VerificationStatus.VERIFIED.value,
    )
    book_hanafi = Book(
        source_id=src.id,
        title_arabic="كتاب حنفي اصطناعي",
        title_latin="Synthetic Hanafi Book",
        author_latin="Synthetic Author",
        madhhab=Madhhab.HANAFI.value,
        verification_status=VerificationStatus.VERIFIED.value,
    )
    session.add_all([book_shafii, book_hanafi])
    session.flush()

    ed_s = Edition(
        book_id=book_shafii.id,
        edition_identifier="syn-ed-s",
        edition_fingerprint=hashlib.sha256(b"syn-ed-s").hexdigest(),
        publisher="Synthetic Press",
        license_status=LicenseStatus.APPROVED.value,
        verification_status=VerificationStatus.VERIFIED.value,
    )
    ed_h = Edition(
        book_id=book_hanafi.id,
        edition_identifier="syn-ed-h",
        edition_fingerprint=hashlib.sha256(b"syn-ed-h").hexdigest(),
        publisher="Synthetic Press",
        license_status=LicenseStatus.APPROVED.value,
        verification_status=VerificationStatus.VERIFIED.value,
    )
    session.add_all([ed_s, ed_h])
    session.flush()

    vol_s = Volume(edition_id=ed_s.id, volume_number=1)
    vol_h = Volume(edition_id=ed_h.id, volume_number=1)
    session.add_all([vol_s, vol_h])
    session.flush()

    pg_s1 = Page(edition_id=ed_s.id, volume_id=vol_s.id, page_number=10, printed_page_label="10")
    pg_s2 = Page(edition_id=ed_s.id, volume_id=vol_s.id, page_number=11, printed_page_label="11")
    pg_h1 = Page(edition_id=ed_h.id, volume_id=vol_h.id, page_number=5, printed_page_label="5")
    session.add_all([pg_s1, pg_s2, pg_h1])
    session.flush()

    p_prev = Passage(
        source_id=src.id,
        edition_id=ed_s.id,
        volume_id=vol_s.id,
        page_id=pg_s1.id,
        original_arabic_text="SYNTHETIC: مقدمة الطهارة",
        normalized_search_text=normalize_arabic_search_text("SYNTHETIC: مقدمة الطهارة"),
        text_transcription_verified=True,
        scholarly_attribution_verified=True,
        verification_status=VerificationStatus.VERIFIED.value,
        madhhab=Madhhab.SHAFII.value,
        content_hash=hashlib.sha256(b"hyb-prev").hexdigest(),
    )
    p_wudhu = Passage(
        source_id=src.id,
        edition_id=ed_s.id,
        volume_id=vol_s.id,
        page_id=pg_s1.id,
        original_arabic_text="SYNTHETIC: شُرُوطُ الْوُضُوءِ الإِسْلَامُ",
        normalized_search_text=normalize_arabic_search_text("SYNTHETIC: شُرُوطُ الْوُضُوءِ الإِسْلَامُ"),
        indonesian_translation="Syarat sintetis wudhu adalah Islam.",
        translation_verification_status=VerificationStatus.VERIFIED.value,
        text_transcription_verified=True,
        scholarly_attribution_verified=True,
        verification_status=VerificationStatus.VERIFIED.value,
        madhhab=Madhhab.SHAFII.value,
        content_hash=hashlib.sha256(b"hyb-wudhu").hexdigest(),
    )
    p_zakat = Passage(
        source_id=src.id,
        edition_id=ed_s.id,
        volume_id=vol_s.id,
        page_id=pg_s2.id,
        original_arabic_text="SYNTHETIC: تَجِبُ الزَّكَاةُ فِي الذَّهَبِ",
        normalized_search_text=normalize_arabic_search_text("SYNTHETIC: تَجِبُ الزَّكَاةُ فِي الذَّهَبِ"),
        indonesian_translation="Terjemahan belum diverifikasi tentang zakat.",
        translation_verification_status=VerificationStatus.PENDING.value,
        text_transcription_verified=True,
        scholarly_attribution_verified=True,
        verification_status=VerificationStatus.VERIFIED.value,
        madhhab=Madhhab.SHAFII.value,
        content_hash=hashlib.sha256(b"hyb-zakat").hexdigest(),
    )
    p_hanafi = Passage(
        source_id=src.id,
        edition_id=ed_h.id,
        volume_id=vol_h.id,
        page_id=pg_h1.id,
        original_arabic_text="SYNTHETIC: شروط الوضوء عند الحنفية",
        normalized_search_text=normalize_arabic_search_text("SYNTHETIC: شروط الوضوء عند الحنفية"),
        text_transcription_verified=True,
        scholarly_attribution_verified=True,
        verification_status=VerificationStatus.VERIFIED.value,
        madhhab=Madhhab.HANAFI.value,
        content_hash=hashlib.sha256(b"hyb-hanafi").hexdigest(),
    )
    session.add_all([p_prev, p_wudhu, p_zakat, p_hanafi])
    session.flush()

    p_wudhu.previous_passage_id = p_prev.id
    session.add_all(
        [
            PassagePage(
                passage_id=p_wudhu.id,
                page_id=pg_s1.id,
                edition_id=ed_s.id,
                volume_id=vol_s.id,
                page_order=1,
                sequence_on_page=2,
            ),
            PassagePage(
                passage_id=p_wudhu.id,
                page_id=pg_s2.id,
                edition_id=ed_s.id,
                volume_id=vol_s.id,
                page_order=2,
                sequence_on_page=1,
            ),
        ]
    )
    session.commit()
    return p_prev, p_wudhu, p_zakat, p_hanafi


def test_embedding_pipeline_versioning_idempotency_and_verified_scope(
    test_engine: Engine,
) -> None:
    sf = create_session_factory(test_engine)
    with sf() as session:
        _p_prev, p_wudhu, p_zakat, _p_hanafi = _seed_synthetic_corpus(session)

        # Unverified translation must NOT be included in embedding input
        _txt_w, scope_w, _ = build_passage_embedding_input(p_wudhu)
        txt_z, scope_z, _ = build_passage_embedding_input(p_zakat)
        assert scope_w == "arabic_and_verified_id"
        assert scope_z == "arabic_only"
        assert "belum diverifikasi" not in txt_z

        provider_v1 = _DeterministicFakeProvider(model_version="v1")
        pipeline = EmbeddingPipelineService(session, provider_v1)

        updated, skipped = pipeline.embed_passage_ids([p_wudhu.id, p_zakat.id])
        assert (updated, skipped) == (2, 0)
        assert provider_v1.calls == 2

        # Second run without changes skips API calls (idempotent)
        updated2, skipped2 = pipeline.embed_passage_ids([p_wudhu.id, p_zakat.id])
        assert (updated2, skipped2) == (0, 2)
        assert provider_v1.calls == 2

        # Different model_version stores side-by-side without mixing
        provider_v2 = _DeterministicFakeProvider(model_version="v2")
        sem_v2 = SemanticRetriever(session, provider=provider_v2)
        assert sem_v2.search("wudhu", min_similarity=0.5) == []

        sem_v1 = SemanticRetriever(session, provider=provider_v1)
        hits_v1 = sem_v1.search("wudhu", min_similarity=0.5)
        assert [h.passage_id for h in hits_v1] == [p_wudhu.id]
        assert session.query(PassageEmbedding).count() == 2


def test_hybrid_rrf_reranking_context_madhhab_and_graceful_fallback(
    test_engine: Engine,
) -> None:
    sf = create_session_factory(test_engine)
    with sf() as session:
        p_prev, p_wudhu, p_zakat, p_hanafi = _seed_synthetic_corpus(session)
        provider = _DeterministicFakeProvider()
        EmbeddingPipelineService(session, provider).embed_passage_ids(
            [p_prev.id, p_wudhu.id, p_zakat.id, p_hanafi.id]
        )

        engine = HybridRetrievalEngine(session, embedding_provider=provider)

        # 1. Default Shafi'i hybrid search fuses lexical + semantic, attaches multi-page & context
        resp = engine.search("syarat wudhu")
        assert resp.evidence_status == "sufficient"
        assert resp.madhhab_filter == "shafii"
        assert len(resp.results) == 1
        top = resp.results[0]
        assert top.passage_id == p_wudhu.id
        assert set(top.retrieval_methods) == {"lexical", "semantic"}
        assert "dual_method_boost" in top.rerank_signals
        assert top.printed_page_labels == ("10", "11")
        assert top.previous_passage_id == p_prev.id
        assert top.living_reference_path == f"/references/{p_wudhu.id}"

        # 2. Explicit cross-madhhab returns Shafi'i + Hanafi without duplicates
        cross = engine.search("شروط الوضوء", include_all_madhhabs=True)
        assert {r.passage_id for r in cross.results} == {p_wudhu.id, p_hanafi.id}

        # 3. Graceful fallback when embedding provider fails: lexical still returns evidence
        degraded_engine = HybridRetrievalEngine(session, embedding_provider=_FailingProvider())
        degraded_resp = degraded_engine.search("syarat wudhu")
        assert len(degraded_resp.results) == 1
        assert degraded_resp.results[0].retrieval_methods == ("lexical",)

        # 4. Honest abstention when no passage matches
        empty_resp = engine.search("topik sama sekali tidak ada xyz999", use_semantic=False)
        assert empty_resp.evidence_status == "insufficient_evidence"
        assert empty_resp.results == []


def test_fusion_loads_candidates_in_constant_queries(test_engine: Engine) -> None:
    """Fusion must not run per-candidate queries: on a remote DB that cost ~40 s."""
    from sqlalchemy import event

    from app.retrieval.semantic import SemanticSearchResult

    sf = create_session_factory(test_engine)
    with sf() as session:
        passages = _seed_synthetic_corpus(session)
        session.expire_all()
        hits = [SemanticSearchResult(passage_id=p.id, similarity=0.9, model_name="fake", model_version="1", dimensions=8) for p in passages]
        statements: list[str] = []

        def count(_conn, _cursor, statement, *_rest) -> None:
            statements.append(statement.split("FROM", 1)[-1][:60])

        event.listen(test_engine, "before_cursor_execute", count)
        try:
            items = HybridRetrievalEngine(session)._fuse_and_rerank(
                lexical_hits=[], semantic_hits=hits, target_madhhab=None, limit=10
            )
        finally:
            event.remove(test_engine, "before_cursor_execute", count)
        assert len(items) == len(passages)
        assert len(statements) <= 7, "\n".join(statements)
        wudhu = next(i for i in items if i.passage_id == passages[1].id)
        assert wudhu.printed_page_labels == ("10", "11")
