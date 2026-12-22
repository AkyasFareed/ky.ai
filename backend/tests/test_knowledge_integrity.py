"""Tests for relational integrity, edition uniqueness, passage-page FKs, and page anchors."""

import hashlib
import uuid

import pytest
from pydantic import ValidationError
from sqlalchemy import Engine
from sqlalchemy.exc import IntegrityError

from app.db.session import create_session_factory
from app.models.book import Book, Chapter, Edition, Volume
from app.models.enums import (
    CoordinateSystem,
    LicenseStatus,
    LocatorType,
    Madhhab,
    SourceType,
    VerificationStatus,
)
from app.models.knowledge import Page, PageAnchor, Passage, PassagePage, PassageRelation
from app.models.source import Document, Source
from app.schemas.book import PageAnchorInput


def _seed_book_hierarchy(session) -> dict[str, object]:
    source = Source(
        name="Dar al-Minhaj Registry",
        source_type=SourceType.CLASSICAL_BOOK.value,
        institution_or_publisher="Dar al-Minhaj",
        madhhab=Madhhab.SHAFII.value,
        license_status=LicenseStatus.APPROVED.value,
        verification_status=VerificationStatus.VERIFIED.value,
    )
    session.add(source)
    session.flush()

    doc = Document(
        source_id=source.id,
        title="Minhaj Scan Vol 1",
        storage_uri="s3://ky-ai-archive/minhaj-v1.pdf",
        mime_type="application/pdf",
        file_size_bytes=102400,
        checksum_sha256=hashlib.sha256(b"minhaj-v1").hexdigest(),
        license_status=LicenseStatus.RESTRICTED.value,
        verification_status=VerificationStatus.VERIFIED.value,
    )
    book = Book(
        source_id=source.id,
        title_arabic="منهاج الطالبين",
        title_latin="Minhaj al-Talibin",
        author_latin="Imam al-Nawawi",
        madhhab=Madhhab.SHAFII.value,
    )
    session.add_all([doc, book])
    session.flush()

    edition_a = Edition(
        book_id=book.id,
        document_id=doc.id,
        edition_identifier="dar-minhaj-2005-1st",
        edition_fingerprint=hashlib.sha256(b"minhaj-dar-minhaj-2005").hexdigest(),
        publisher="Dar al-Minhaj",
        publication_year=2005,
        total_volumes=1,
    )
    edition_b = Edition(
        book_id=book.id,
        edition_identifier="dar-fikr-1998-2nd",
        edition_fingerprint=hashlib.sha256(b"minhaj-dar-fikr-1998").hexdigest(),
        publisher="Dar al-Fikr",
        publication_year=1998,
        total_volumes=1,
    )
    session.add_all([edition_a, edition_b])
    session.flush()

    vol_a = Volume(edition_id=edition_a.id, volume_number=1, page_count=500)
    vol_b = Volume(edition_id=edition_b.id, volume_number=1, page_count=420)
    session.add_all([vol_a, vol_b])
    session.flush()

    chapter_a = Chapter(
        edition_id=edition_a.id,
        volume_id=vol_a.id,
        chapter_order=1,
        depth=0,
        title_arabic="كتاب الطهارة",
        title_latin="Kitab al-Taharah",
        start_page_number=1,
        end_page_number=50,
    )
    page_a = Page(
        edition_id=edition_a.id,
        volume_id=vol_a.id,
        page_number=12,
        printed_page_label="12",
        image_uri="s3://ky-ai-pages/ed-a/v1/p0012.webp",
        image_width=1600,
        image_height=2400,
        image_mime_type="image/webp",
    )
    page_b = Page(
        edition_id=edition_b.id,
        volume_id=vol_b.id,
        page_number=12,
        printed_page_label="12",
    )
    session.add_all([chapter_a, page_a, page_b])
    session.flush()

    return {
        "source": source,
        "book": book,
        "edition_a": edition_a,
        "edition_b": edition_b,
        "vol_a": vol_a,
        "vol_b": vol_b,
        "chapter_a": chapter_a,
        "page_a": page_a,
        "page_b": page_b,
    }


def test_edition_uniqueness_constraints_prevent_duplicates(test_engine: Engine) -> None:
    session_factory = create_session_factory(test_engine)
    with session_factory() as session:
        seeded = _seed_book_hierarchy(session)
        session.commit()

        # Duplicate edition_fingerprint
        dup_fp = Edition(
            book_id=seeded["book"].id,
            edition_identifier="unique-id-2",
            edition_fingerprint=seeded["edition_a"].edition_fingerprint,
            publisher="Other",
        )
        session.add(dup_fp)
        with pytest.raises(IntegrityError):
            session.flush()
        session.rollback()

        # Duplicate (book_id, edition_identifier)
        dup_id = Edition(
            book_id=seeded["book"].id,
            edition_identifier=seeded["edition_a"].edition_identifier,
            edition_fingerprint=hashlib.sha256(b"different-fp").hexdigest(),
            publisher="Other",
        )
        session.add(dup_id)
        with pytest.raises(IntegrityError):
            session.flush()
        session.rollback()


def test_foreign_key_and_composite_passage_page_integrity(test_engine: Engine) -> None:
    session_factory = create_session_factory(test_engine)
    with session_factory() as session:
        seeded = _seed_book_hierarchy(session)
        session.commit()

        # 1. Page cannot reference volume from a different edition
        bad_page = Page(
            edition_id=seeded["edition_a"].id,
            volume_id=seeded["vol_b"].id,
            page_number=99,
        )
        session.add(bad_page)
        with pytest.raises(IntegrityError):
            session.flush()
        session.rollback()

        # 2. Passage cannot reference page_b with edition_a/vol_a
        arabic_text = "فصل في أسباب الحدث"
        bad_passage = Passage(
            source_id=seeded["source"].id,
            edition_id=seeded["edition_a"].id,
            volume_id=seeded["vol_a"].id,
            page_id=seeded["page_b"].id,
            sequence_on_page=1,
            original_arabic_text=arabic_text,
            normalized_search_text="فصل في اسباب الحدث",
            content_hash=hashlib.sha256(arabic_text.encode("utf-8")).hexdigest(),
        )
        session.add(bad_passage)
        with pytest.raises(IntegrityError):
            session.flush()
        session.rollback()

        # 3. Valid passage preserves Arabic separately from Indonesian translation
        good_passage = Passage(
            source_id=seeded["source"].id,
            edition_id=seeded["edition_a"].id,
            volume_id=seeded["vol_a"].id,
            page_id=seeded["page_a"].id,
            chapter_id=seeded["chapter_a"].id,
            sequence_on_page=1,
            original_arabic_text=arabic_text,
            normalized_search_text="فصل في اسباب الحدث",
            indonesian_translation="Pasal tentang sebab-sebab hadats.",
            translation_verification_status=VerificationStatus.PENDING.value,
            verification_status=VerificationStatus.VERIFIED.value,
            madhhab=Madhhab.SHAFII.value,
            content_hash=hashlib.sha256(arabic_text.encode("utf-8")).hexdigest(),
        )
        session.add(good_passage)
        session.commit()

        assert good_passage.original_arabic_text == arabic_text
        assert good_passage.translation_verification_status == VerificationStatus.PENDING.value
        assert good_passage.verification_status == VerificationStatus.VERIFIED.value

        # 4. PassageRelation rejects self-relation
        self_rel = PassageRelation(
            from_passage_id=good_passage.id,
            to_passage_id=good_passage.id,
            relation_type="cross_reference",
        )
        session.add(self_rel)
        with pytest.raises(IntegrityError):
            session.flush()
        session.rollback()


def test_page_anchor_db_and_schema_validation(test_engine: Engine) -> None:
    session_factory = create_session_factory(test_engine)
    with session_factory() as session:
        seeded = _seed_book_hierarchy(session)
        arabic_text = "باب المياه"
        passage = Passage(
            source_id=seeded["source"].id,
            edition_id=seeded["edition_a"].id,
            volume_id=seeded["vol_a"].id,
            page_id=seeded["page_a"].id,
            sequence_on_page=1,
            original_arabic_text=arabic_text,
            normalized_search_text=arabic_text,
            content_hash=hashlib.sha256(arabic_text.encode("utf-8")).hexdigest(),
        )
        session.add(passage)
        session.commit()

        # Valid normalized anchor bound to passage_pages
        pp = PassagePage(
            passage_id=passage.id,
            page_id=seeded["page_a"].id,
            edition_id=seeded["edition_a"].id,
            volume_id=seeded["vol_a"].id,
            page_order=1,
            sequence_on_page=1,
        )
        session.add(pp)
        session.flush()

        valid_anchor = PageAnchor(
            passage_page_id=pp.id,
            page_id=seeded["page_a"].id,
            passage_id=passage.id,
            coordinate_system=CoordinateSystem.NORMALIZED_0_1.value,
            x=0.1,
            y=0.2,
            width=0.75,
            height=0.15,
            polygon_coordinates=[[0.1, 0.2], [0.85, 0.2], [0.85, 0.35], [0.1, 0.35]],
            verification_status=VerificationStatus.VERIFIED.value,
        )
        session.add(valid_anchor)
        session.commit()

        # Invalid normalized anchor exceeding 1.0 bounds rejected by DB CHECK constraint
        out_of_bounds = PageAnchor(
            passage_page_id=pp.id,
            page_id=seeded["page_a"].id,
            passage_id=passage.id,
            coordinate_system=CoordinateSystem.NORMALIZED_0_1.value,
            x=0.8,
            y=0.2,
            width=0.3,
            height=0.1,
        )
        session.add(out_of_bounds)
        with pytest.raises(IntegrityError):
            session.flush()
        session.rollback()

        # Anchor referencing mismatched page_id rejected by composite FK
        wrong_page_anchor = PageAnchor(
            passage_page_id=pp.id,
            page_id=seeded["page_b"].id,
            passage_id=passage.id,
            coordinate_system=CoordinateSystem.NORMALIZED_0_1.value,
            x=0.1,
            y=0.1,
            width=0.2,
            height=0.2,
        )
        session.add(wrong_page_anchor)
        with pytest.raises(IntegrityError):
            session.flush()
        session.rollback()

    # Pydantic schema validation for Living References anchors
    valid_schema = PageAnchorInput(
        page_id=uuid.uuid4(),
        passage_id=uuid.uuid4(),
        x=0.15,
        y=0.25,
        width=0.5,
        height=0.2,
        polygon_coordinates=[[0.15, 0.25], [0.65, 0.25], [0.65, 0.45]],
    )
    assert valid_schema.coordinate_system == CoordinateSystem.NORMALIZED_0_1

    with pytest.raises(ValidationError):
        PageAnchorInput(
            page_id=uuid.uuid4(),
            passage_id=uuid.uuid4(),
            x=0.7,
            y=0.1,
            width=0.5,
            height=0.2,
        )

    with pytest.raises(ValidationError):
        PageAnchorInput(
            page_id=uuid.uuid4(),
            passage_id=uuid.uuid4(),
            x=0.1,
            y=0.1,
            width=0.2,
            height=0.2,
            polygon_coordinates=[[0.1, 0.1], [0.3, 0.1]],  # fewer than 3 vertices
        )


def test_chapters_composite_fk_multipage_passages_and_nonbook_sources(
    test_engine: Engine,
) -> None:
    session_factory = create_session_factory(test_engine)
    with session_factory() as session:
        seeded = _seed_book_hierarchy(session)
        session.commit()

        # 1. Chapter cannot reference volume from another edition
        bad_chapter = Chapter(
            edition_id=seeded["edition_a"].id,
            volume_id=seeded["vol_b"].id,
            chapter_order=2,
            title_arabic="فصل خاطئ",
        )
        session.add(bad_chapter)
        with pytest.raises(IntegrityError):
            session.flush()
        session.rollback()

        # 2. Multi-page passage spanning page 12 and page 13
        page_13 = Page(
            edition_id=seeded["edition_a"].id,
            volume_id=seeded["vol_a"].id,
            page_number=13,
            printed_page_label="13",
        )
        session.add(page_13)
        session.flush()

        multi_text = "نص يمتد عبر صفحتين متتاليتين"
        multi_passage = Passage(
            source_id=seeded["source"].id,
            edition_id=seeded["edition_a"].id,
            volume_id=seeded["vol_a"].id,
            page_id=seeded["page_a"].id,
            original_arabic_text=multi_text,
            normalized_search_text=multi_text,
            content_hash=hashlib.sha256(multi_text.encode("utf-8")).hexdigest(),
        )
        session.add(multi_passage)
        session.flush()

        pp1 = PassagePage(
            passage_id=multi_passage.id,
            page_id=seeded["page_a"].id,
            edition_id=seeded["edition_a"].id,
            volume_id=seeded["vol_a"].id,
            page_order=1,
            sequence_on_page=1,
        )
        pp2 = PassagePage(
            passage_id=multi_passage.id,
            page_id=page_13.id,
            edition_id=seeded["edition_a"].id,
            volume_id=seeded["vol_a"].id,
            page_order=2,
            sequence_on_page=1,
        )
        session.add_all([pp1, pp2])
        session.commit()
        session.refresh(multi_passage)
        assert [link.page_order for link in multi_passage.page_links] == [1, 2]

        # 3. Non-book source (Institutional Fatwa) without fake edition/volume/page
        fatwa_source = Source(
            name="Fatwa DSN-MUI",
            source_type=SourceType.INSTITUTIONAL_FATWA.value,
            institution_or_publisher="DSN-MUI",
            license_status=LicenseStatus.APPROVED.value,
            verification_status=VerificationStatus.VERIFIED.value,
        )
        session.add(fatwa_source)
        session.flush()

        fatwa_passage = Passage(
            source_id=fatwa_source.id,
            locator_type=LocatorType.FATWA_NUMBER.value,
            locator_value="Fatwa No. 01/DSN-MUI/IV/2000",
            original_arabic_text="قرار الفتوى المؤسسية",
            normalized_search_text="قرار الفتوى المؤسسية",
            indonesian_translation="Keputusan Fatwa Institusional.",
            content_hash=hashlib.sha256(b"fatwa-1").hexdigest(),
        )
        session.add(fatwa_passage)
        session.commit()
        assert fatwa_passage.edition_id is None
        assert fatwa_passage.page_id is None

        # 4. Unanchored passage (neither book nor document/locator) is rejected
        unanchored = Passage(
            source_id=fatwa_source.id,
            original_arabic_text="نص بلا مرجع",
            normalized_search_text="نص بلا مرجع",
            content_hash=hashlib.sha256(b"unanchored").hexdigest(),
        )
        session.add(unanchored)
        with pytest.raises(IntegrityError):
            session.flush()
        session.rollback()
