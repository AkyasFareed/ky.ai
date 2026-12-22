"""Unit tests for Sprint 5 Checkpoint 2: normalization, query processing, eligibility & lexical.

All fixtures below use clearly labeled SYNTHETIC test data (never real kitab citations).
PostgreSQL-specific FTS and GIN index behavior is verified separately against live PostgreSQL 16.
"""

import hashlib

import pytest
from sqlalchemy import Engine

from app.db.session import create_session_factory
from app.models.book import Book, Edition, Volume
from app.models.enums import LicenseStatus, LocatorType, Madhhab, SourceType, VerificationStatus
from app.models.knowledge import Page, Passage
from app.models.source import Document, Source
from app.retrieval.lexical import LexicalRetriever
from app.retrieval.normalization import (
    normalize_arabic_exact,
    normalize_arabic_search_text,
    normalize_indonesian_search_text,
    strip_arabic_diacritics,
)
from app.retrieval.query_processor import detect_query_language, process_query


def test_arabic_normalization_preserves_original_and_separates_exact_vs_broad() -> None:
    original = "حِكْمَةُ الْوُضُوءِ وَإِسْبَاغُهُ، على مذهب الشافعي."

    # 1. Diacritic stripping keeps all base letters (hamza, taa marbuta, alif maqsurah)
    assert strip_arabic_diacritics(original) == "حكمة الوضوء وإسباغه، على مذهب الشافعي."

    # 2. Exact normalization preserves ة vs ه, ى vs ي, and hamza forms
    exact = normalize_arabic_exact("  شُرُوطُ   الْوُضُوءِ\u0640: الإِسْلَامُ على  ")
    assert "الإسلام" in exact
    assert "على" in exact
    assert exact != normalize_arabic_search_text(exact)

    # 3. Broad normalization folds alef variants & ى->ي, strips punctuation, keeps ة by default
    broad = normalize_arabic_search_text(original)
    assert "حكمة" in broad  # taa marbuta preserved by default (no ة->ه conflation!)
    assert "واسباغه" in broad  # alef variant folded
    assert "علي" in broad  # alif maqsurah folded for broad search only
    assert "،" not in broad and "." not in broad

    # 4. Explicit opt-in taa marbuta folding still works when deliberately requested
    broad_folded = normalize_arabic_search_text("حكمة", fold_taa_marbuta=True)
    assert broad_folded == "حكمه"


def test_indonesian_normalization_preserves_fiqh_transliteration() -> None:
    assert normalize_indonesian_search_text("  Syarat Wudhu, Mazhab Syafi'i!  ") == (
        "syarat wudhu mazhab syafi'i"
    )
    assert normalize_indonesian_search_text("Pendapat Mu'tamad al-Majmu'") == (
        "pendapat mu'tamad al-majmu'"
    )


def test_query_processor_language_and_exact_phrase_detection() -> None:
    assert detect_query_language("شروط الوضوء") == "ar"
    assert detect_query_language("syarat sah shalat") == "id"
    assert detect_query_language("hukum النية dalam wudhu") == "mixed"

    exact_q = process_query('"شُرُوطُ الوُضُوءِ"')
    assert exact_q.is_exact_phrase is True
    assert exact_q.language == "ar"
    assert exact_q.exact_arabic == "شروط الوضوء"
    assert exact_q.normalized_arabic == "شروط الوضوء"

    with pytest.raises(ValueError):
        process_query("   ")


def test_lexical_retriever_eligibility_madhhab_and_unverified_translation_guards(
    test_engine: Engine,
) -> None:
    sf = create_session_factory(test_engine)
    with sf() as session:
        approved_src = Source(
            name="SYNTHETIC-RETRIEVAL-APPROVED",
            source_type=SourceType.CLASSICAL_BOOK.value,
            license_status=LicenseStatus.APPROVED.value,
            verification_status=VerificationStatus.VERIFIED.value,
        )
        restricted_src = Source(
            name="SYNTHETIC-RETRIEVAL-RESTRICTED",
            source_type=SourceType.CLASSICAL_BOOK.value,
            license_status=LicenseStatus.RESTRICTED.value,
            verification_status=VerificationStatus.VERIFIED.value,
        )
        session.add_all([approved_src, restricted_src])
        session.flush()

        # Synthetic restricted document attached to an edition (tests edition.document_id bug fix)
        restricted_doc = Document(
            source_id=approved_src.id,
            title="SYNTHETIC-RESTRICTED-EDITION-DOC",
            storage_uri="s3://synthetic/restricted.pdf",
            mime_type="application/pdf",
            checksum_sha256=hashlib.sha256(b"syn-restricted-ed-doc").hexdigest(),
            license_status=LicenseStatus.RESTRICTED.value,
            verification_status=VerificationStatus.VERIFIED.value,
        )
        book_shafii = Book(
            source_id=approved_src.id,
            title_arabic="كتاب شافعي اختباري",
            title_latin="Synthetic Shafi'i Book",
            author_latin="Synthetic Author",
            madhhab=Madhhab.SHAFII.value,
            verification_status=VerificationStatus.VERIFIED.value,
        )
        book_hanafi = Book(
            source_id=approved_src.id,
            title_arabic="كتاب حنفي اختباري",
            title_latin="Synthetic Hanafi Book",
            author_latin="Synthetic Author",
            madhhab=Madhhab.HANAFI.value,
            verification_status=VerificationStatus.VERIFIED.value,
        )
        session.add_all([restricted_doc, book_shafii, book_hanafi])
        session.flush()

        ed_ok = Edition(
            book_id=book_shafii.id,
            edition_identifier="syn-ok",
            edition_fingerprint=hashlib.sha256(b"syn-ok").hexdigest(),
            publisher="Synthetic Press",
            license_status=LicenseStatus.APPROVED.value,
            verification_status=VerificationStatus.VERIFIED.value,
        )
        ed_restricted_doc = Edition(
            book_id=book_shafii.id,
            document_id=restricted_doc.id,
            edition_identifier="syn-rdoc",
            edition_fingerprint=hashlib.sha256(b"syn-rdoc").hexdigest(),
            publisher="Synthetic Press",
            license_status=LicenseStatus.APPROVED.value,
            verification_status=VerificationStatus.VERIFIED.value,
        )
        ed_hanafi = Edition(
            book_id=book_hanafi.id,
            edition_identifier="syn-hanafi",
            edition_fingerprint=hashlib.sha256(b"syn-hanafi").hexdigest(),
            publisher="Synthetic Press",
            license_status=LicenseStatus.APPROVED.value,
            verification_status=VerificationStatus.VERIFIED.value,
        )
        session.add_all([ed_ok, ed_restricted_doc, ed_hanafi])
        session.flush()

        vol_ok = Volume(edition_id=ed_ok.id, volume_number=1)
        vol_rdoc = Volume(edition_id=ed_restricted_doc.id, volume_number=1)
        vol_hanafi = Volume(edition_id=ed_hanafi.id, volume_number=1)
        session.add_all([vol_ok, vol_rdoc, vol_hanafi])
        session.flush()

        pg_ok = Page(edition_id=ed_ok.id, volume_id=vol_ok.id, page_number=1)
        pg_rdoc = Page(edition_id=ed_restricted_doc.id, volume_id=vol_rdoc.id, page_number=1)
        pg_hanafi = Page(edition_id=ed_hanafi.id, volume_id=vol_hanafi.id, page_number=1)
        session.add_all([pg_ok, pg_rdoc, pg_hanafi])
        session.flush()

        # Eligible Shafi'i passage
        p_ok = Passage(
            source_id=approved_src.id,
            edition_id=ed_ok.id,
            volume_id=vol_ok.id,
            page_id=pg_ok.id,
            original_arabic_text="SYNTHETIC: شُرُوطُ الْوُضُوءِ الإِسْلَامُ",
            normalized_search_text=normalize_arabic_search_text("SYNTHETIC: شُرُوطُ الْوُضُوءِ الإِسْلَامُ"),
            indonesian_translation="Syarat sintetis wudhu adalah Islam.",
            translation_verification_status=VerificationStatus.VERIFIED.value,
            text_transcription_verified=True,
            scholarly_attribution_verified=True,
            verification_status=VerificationStatus.VERIFIED.value,
            madhhab=Madhhab.SHAFII.value,
            content_hash=hashlib.sha256(b"p_ok").hexdigest(),
        )
        # Ineligible: verified transcription WITHOUT scholarly attribution
        p_no_attr = Passage(
            source_id=approved_src.id,
            edition_id=ed_ok.id,
            volume_id=vol_ok.id,
            page_id=pg_ok.id,
            original_arabic_text="SYNTHETIC: شروط الوضوء غير منسوبة",
            normalized_search_text=normalize_arabic_search_text("SYNTHETIC: شروط الوضوء غير منسوبة"),
            text_transcription_verified=True,
            scholarly_attribution_verified=False,
            verification_status=VerificationStatus.VERIFIED.value,
            madhhab=Madhhab.SHAFII.value,
            content_hash=hashlib.sha256(b"p_no_attr").hexdigest(),
        )
        # Ineligible: edition references a restricted document
        p_rdoc = Passage(
            source_id=approved_src.id,
            edition_id=ed_restricted_doc.id,
            volume_id=vol_rdoc.id,
            page_id=pg_rdoc.id,
            original_arabic_text="SYNTHETIC: شروط الوضوء وثيقة مقيدة",
            normalized_search_text=normalize_arabic_search_text("SYNTHETIC: شروط الوضوء وثيقة مقيدة"),
            text_transcription_verified=True,
            scholarly_attribution_verified=True,
            verification_status=VerificationStatus.VERIFIED.value,
            madhhab=Madhhab.SHAFII.value,
            content_hash=hashlib.sha256(b"p_rdoc").hexdigest(),
        )
        # Ineligible: unverified Indonesian translation
        p_unver_id = Passage(
            source_id=approved_src.id,
            locator_type=LocatorType.DECISION_NUMBER.value,
            locator_value="SYNTHETIC-002",
            original_arabic_text="SYNTHETIC: نص بترجمة غير مراجعة",
            normalized_search_text=normalize_arabic_search_text("SYNTHETIC: نص بترجمة غير مراجعة"),
            indonesian_translation="Syarat sintetis wudhu terjemahan belum diverifikasi.",
            translation_verification_status=VerificationStatus.PENDING.value,
            text_transcription_verified=True,
            scholarly_attribution_verified=True,
            verification_status=VerificationStatus.VERIFIED.value,
            madhhab=Madhhab.SHAFII.value,
            content_hash=hashlib.sha256(b"p_unver_id").hexdigest(),
        )
        # Eligible Hanafi passage (must not appear under default Shafi'i filter)
        p_hanafi = Passage(
            source_id=approved_src.id,
            edition_id=ed_hanafi.id,
            volume_id=vol_hanafi.id,
            page_id=pg_hanafi.id,
            original_arabic_text="SYNTHETIC: شروط الوضوء عند الحنفية",
            normalized_search_text=normalize_arabic_search_text("SYNTHETIC: شروط الوضوء عند الحنفية"),
            text_transcription_verified=True,
            scholarly_attribution_verified=True,
            verification_status=VerificationStatus.VERIFIED.value,
            madhhab=Madhhab.HANAFI.value,
            content_hash=hashlib.sha256(b"p_hanafi").hexdigest(),
        )
        session.add_all([p_ok, p_no_attr, p_rdoc, p_unver_id, p_hanafi])
        session.commit()

        retriever = LexicalRetriever(session)

        # 1. Default Shafi'i Arabic search returns ONLY p_ok
        res_ar = retriever.search("شروط الوضوء")
        assert [r.passage_id for r in res_ar] == [p_ok.id]

        # 2. Explicit cross-madhhab returns p_ok + p_hanafi (still excludes ineligible rows)
        res_all = retriever.search("شروط الوضوء", include_all_madhhabs=True)
        assert {r.passage_id for r in res_all} == {p_ok.id, p_hanafi.id}

        # 3. Indonesian search matches ONLY verified translation (excludes p_unver_id)
        res_id = retriever.search("syarat sintetis wudhu")
        assert [r.passage_id for r in res_id] == [p_ok.id]
        assert res_id[0].translation_verified is True

        # 4. No-evidence query returns empty list
        assert retriever.search("kata kunci tidak ada sama sekali xyz123") == []
