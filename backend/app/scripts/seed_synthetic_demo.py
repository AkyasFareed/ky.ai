"""Idempotent SYNTHETIC-DEMO database seeder for end-to-end UI & workflow demos.

IMPORTANT DISCLAIMER:
Every record created by this script is explicitly labeled `SYNTHETIC-DEMO` in
its name, metadata, and text prefix. These records are synthetic placeholders
for software demonstration and testing ONLY — they are NOT real classical
kitab citations and must NEVER be presented as real fiqh scholarship.

Usage:
    cd backend && .venv/bin/python -m app.scripts.seed_synthetic_demo
"""

import hashlib
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.session import get_session_factory
from app.integrations.shamela.adapter import compute_content_hash, compute_dedup_key
from app.models.book import Book, Edition, Volume
from app.models.enums import (
    LicenseStatus,
    Madhhab,
    SourceType,
    StagingStatus,
    VerificationStatus,
)
from app.models.ingestion import IngestionStagingRecord
from app.models.knowledge import Page, Passage, PassagePage
from app.models.source import Source
from app.models.system import AuditEvent
from app.retrieval.normalization import normalize_arabic_search_text


@dataclass(frozen=True)
class SyntheticDemoSeedSummary:
    """Summary of records created vs already present during idempotent seeding."""

    passages_created: int
    passages_existing: int
    staging_created: int
    staging_existing: int
    public_passage_ids: tuple[uuid.UUID, ...]
    staging_record_ids: tuple[uuid.UUID, ...]


def _get_or_create_demo_source(db: Session) -> Source:
    name = "SYNTHETIC-DEMO-SOURCE"
    existing = db.scalar(select(Source).where(Source.name == name))
    if existing is not None:
        return existing

    src = Source(
        name=name,
        source_type=SourceType.CLASSICAL_BOOK.value,
        institution_or_publisher="SYNTHETIC-DEMO-PUBLISHER",
        author_or_organization="SYNTHETIC-DEMO-AUTHOR",
        madhhab=Madhhab.SHAFII.value,
        license_status=LicenseStatus.APPROVED.value,
        license_notes="SYNTHETIC-DEMO placeholder fixture (not real kitab content).",
        verification_status=VerificationStatus.VERIFIED.value,
        metadata_json={"synthetic_demo": True},
    )
    db.add(src)
    db.flush()
    return src


def _get_or_create_demo_book_hierarchy(
    db: Session,
    *,
    source: Source,
    madhhab: str,
    title_arabic: str,
    title_latin: str,
    edition_identifier: str,
) -> tuple[Book, Edition, Volume, Page, Page]:
    book = db.scalar(
        select(Book).where(Book.source_id == source.id, Book.title_latin == title_latin)
    )
    if book is None:
        book = Book(
            source_id=source.id,
            title_arabic=title_arabic,
            title_latin=title_latin,
            author_arabic="مؤلف تجريبي اصطناعي",
            author_latin="SYNTHETIC-DEMO Author",
            madhhab=madhhab,
            verification_status=VerificationStatus.VERIFIED.value,
        )
        db.add(book)
        db.flush()

    fingerprint = hashlib.sha256(f"SYNTHETIC-DEMO|{edition_identifier}".encode()).hexdigest()
    edition = db.scalar(select(Edition).where(Edition.edition_fingerprint == fingerprint))
    if edition is None:
        edition = Edition(
            book_id=book.id,
            edition_identifier=edition_identifier,
            edition_fingerprint=fingerprint,
            publisher="SYNTHETIC-DEMO Press",
            publication_year=2025,
            total_volumes=1,
            license_status=LicenseStatus.APPROVED.value,
            verification_status=VerificationStatus.VERIFIED.value,
        )
        db.add(edition)
        db.flush()

    volume = db.scalar(
        select(Volume).where(Volume.edition_id == edition.id, Volume.volume_number == 1)
    )
    if volume is None:
        volume = Volume(edition_id=edition.id, volume_number=1)
        db.add(volume)
        db.flush()

    pages: list[Page] = []
    for p_num in (10, 11):
        pg = db.scalar(select(Page).where(Page.volume_id == volume.id, Page.page_number == p_num))
        if pg is None:
            pg = Page(
                edition_id=edition.id,
                volume_id=volume.id,
                page_number=p_num,
                printed_page_label=str(p_num),
            )
            db.add(pg)
            db.flush()
        pages.append(pg)

    return book, edition, volume, pages[0], pages[1]


def seed_synthetic_demo(db: Session) -> SyntheticDemoSeedSummary:
    """Idempotently seed SYNTHETIC-DEMO public passages and reviewer staging records."""
    source = _get_or_create_demo_source(db)
    _, ed_s, vol_s, pg_s1, pg_s2 = _get_or_create_demo_book_hierarchy(
        db,
        source=source,
        madhhab=Madhhab.SHAFII.value,
        title_arabic="كتاب تجريبي اصطناعي (الشافعية) - SYNTHETIC-DEMO",
        title_latin="SYNTHETIC-DEMO Shafi'i Fiqh Fixture",
        edition_identifier="SYNTHETIC-DEMO-ED-SHAFII",
    )
    _, ed_h, vol_h, pg_h1, _pg_h2 = _get_or_create_demo_book_hierarchy(
        db,
        source=source,
        madhhab=Madhhab.HANAFI.value,
        title_arabic="كتاب تجريبي اصطناعي (الحنفية) - SYNTHETIC-DEMO",
        title_latin="SYNTHETIC-DEMO Hanafi Fiqh Fixture",
        edition_identifier="SYNTHETIC-DEMO-ED-HANAFI",
    )

    passage_specs = [
        {
            "edition": ed_s,
            "volume": vol_s,
            "pages": [pg_s1, pg_s2],
            "madhhab": Madhhab.SHAFII.value,
            "arabic": "SYNTHETIC-DEMO: شُرُوطُ الْوُضُوءِ الإِسْلَامُ وَالتَّمْيِيزُ وَالْمَاءُ الطَّهُورُ",
            "indonesian": (
                "SYNTHETIC-DEMO: Syarat wudhu meliputi Islam, tamyiz, dan air yang suci menyucikan."
            ),
            "translation_verified": True,
        },
        {
            "edition": ed_h,
            "volume": vol_h,
            "pages": [pg_h1],
            "madhhab": Madhhab.HANAFI.value,
            "arabic": "SYNTHETIC-DEMO: شروط الوضوء عند الحنفية غسل الأعضاء الأربعة",
            "indonesian": (
                "SYNTHETIC-DEMO: Syarat wudhu menurut Hanafi mencakup membasuh empat anggota."
            ),
            "translation_verified": True,
        },
    ]

    passages_created = 0
    passages_existing = 0
    public_passage_ids: list[uuid.UUID] = []

    for spec in passage_specs:
        c_hash = compute_content_hash(spec["arabic"])
        existing = db.scalar(select(Passage).where(Passage.content_hash == c_hash))
        if existing is not None:
            passages_existing += 1
            public_passage_ids.append(existing.id)
            continue

        pages = spec["pages"]
        passage = Passage(
            source_id=source.id,
            edition_id=spec["edition"].id,
            volume_id=spec["volume"].id,
            page_id=pages[0].id,
            original_arabic_text=spec["arabic"],
            normalized_search_text=normalize_arabic_search_text(spec["arabic"]),
            indonesian_translation=spec["indonesian"],
            translation_verification_status=(
                VerificationStatus.VERIFIED.value
                if spec["translation_verified"]
                else VerificationStatus.PENDING.value
            ),
            text_transcription_verified=True,
            scholarly_attribution_verified=True,
            verification_status=VerificationStatus.VERIFIED.value,
            madhhab=spec["madhhab"],
            content_hash=c_hash,
        )
        db.add(passage)
        db.flush()

        for order_idx, page in enumerate(pages, start=1):
            db.add(
                PassagePage(
                    passage_id=passage.id,
                    page_id=page.id,
                    edition_id=spec["edition"].id,
                    volume_id=spec["volume"].id,
                    page_order=order_idx,
                    sequence_on_page=order_idx,
                )
            )
        passages_created += 1
        public_passage_ids.append(passage.id)

    staging_specs = [
        {
            "status": StagingStatus.PENDING.value,
            "license_status": LicenseStatus.PENDING.value,
            "source_metadata_verified": False,
            "text_transcription_verified": False,
            "translation_verified": False,
            "scholarly_attribution_verified": False,
            "arabic": "SYNTHETIC-DEMO: التَّيَمُّمُ بِالتُّرَابِ الطَّاهِرِ عِنْدَ فَقْدِ الْمَاءِ",
            "indonesian": "SYNTHETIC-DEMO: Tayammum dengan debu suci saat tidak ada air.",
            "printed_page_label": "15",
            "page_numbers": [15],
            "correction_notes": None,
            "ext_ref": "SYNTHETIC-DEMO-STAGING-PENDING-1",
        },
        {
            "status": StagingStatus.CORRECTION_REQUESTED.value,
            "license_status": LicenseStatus.PENDING.value,
            "source_metadata_verified": True,
            "text_transcription_verified": False,
            "translation_verified": False,
            "scholarly_attribution_verified": False,
            "arabic": "SYNTHETIC-DEMO: نِصَابُ الذَّهَبِ عِشْرُونَ مِثْقَالاً",
            "indonesian": "SYNTHETIC-DEMO: Nishab emas dua puluh mitsqal (perlu cek catatan).",
            "printed_page_label": "42",
            "page_numbers": [42],
            "correction_notes": "SYNTHETIC-DEMO: Mohon verifikasi bukti lisensi dan halaman cetak.",
            "ext_ref": "SYNTHETIC-DEMO-STAGING-CORRECTION-1",
        },
        {
            "status": StagingStatus.APPROVED.value,
            "license_status": LicenseStatus.APPROVED.value,
            "source_metadata_verified": True,
            "text_transcription_verified": True,
            "translation_verified": True,
            "scholarly_attribution_verified": True,
            "arabic": "SYNTHETIC-DEMO: يُسَنُّ الْقُنُوتُ فِي اعْتِدَالِ الرَّكْعَةِ الثَّانِيَةِ مِنَ الصُّبْحِ",
            "indonesian": "SYNTHETIC-DEMO: Qunut subuh disunnahkan pada iktidal rakaat kedua.",
            "printed_page_label": "88",
            "page_numbers": [88],
            "correction_notes": None,
            "ext_ref": "SYNTHETIC-DEMO-STAGING-APPROVED-1",
        },
    ]

    staging_created = 0
    staging_existing = 0
    staging_record_ids: list[uuid.UUID] = []

    for s_spec in staging_specs:
        c_hash = compute_content_hash(s_spec["arabic"])
        d_key = compute_dedup_key(
            provider="synthetic_demo_seeder",
            content_hash=c_hash,
            locator_value=s_spec["printed_page_label"],
        )
        existing_st = db.scalar(
            select(IngestionStagingRecord).where(IngestionStagingRecord.dedup_key == d_key)
        )
        if existing_st is not None:
            staging_existing += 1
            staging_record_ids.append(existing_st.id)
            continue

        rec = IngestionStagingRecord(
            provider="synthetic_demo_seeder",
            source_type=SourceType.CLASSICAL_BOOK.value,
            staging_status=s_spec["status"],
            source_metadata_verified=s_spec["source_metadata_verified"],
            text_transcription_verified=s_spec["text_transcription_verified"],
            translation_verified=s_spec["translation_verified"],
            scholarly_attribution_verified=s_spec["scholarly_attribution_verified"],
            license_status=s_spec["license_status"],
            license_evidence=(
                "SYNTHETIC-DEMO-LICENSE-OK"
                if s_spec["license_status"] == LicenseStatus.APPROVED.value
                else None
            ),
            metadata_only=False,
            original_arabic_text=s_spec["arabic"],
            normalized_search_text=normalize_arabic_search_text(s_spec["arabic"]),
            indonesian_translation=s_spec["indonesian"],
            book_title_arabic="كتاب تجريبي اصطناعي - SYNTHETIC-DEMO",
            book_title_latin="SYNTHETIC-DEMO Reviewer Queue Fixture",
            author_name="SYNTHETIC-DEMO Author",
            edition_identifier="SYNTHETIC-DEMO-ED-QUEUE",
            publisher="SYNTHETIC-DEMO Press",
            publication_year=2025,
            volume_number=1,
            printed_page_label=s_spec["printed_page_label"],
            page_numbers_json=s_spec["page_numbers"],
            madhhab=Madhhab.SHAFII.value,
            external_reference_id=s_spec["ext_ref"],
            retrieved_at=datetime.now(UTC),
            content_hash=c_hash,
            dedup_key=d_key,
            correction_notes=s_spec["correction_notes"],
        )
        db.add(rec)
        db.flush()
        db.add(
            AuditEvent(
                event_type="ingestion.synthetic_demo_seeded",
                actor_type="system",
                actor_id="seed_synthetic_demo",
                resource_type="ingestion_staging_record",
                resource_id=str(rec.id),
                payload={"synthetic_demo": True, "staging_status": rec.staging_status},
            )
        )
        staging_created += 1
        staging_record_ids.append(rec.id)

    db.commit()
    return SyntheticDemoSeedSummary(
        passages_created=passages_created,
        passages_existing=passages_existing,
        staging_created=staging_created,
        staging_existing=staging_existing,
        public_passage_ids=tuple(public_passage_ids),
        staging_record_ids=tuple(staging_record_ids),
    )


def main() -> None:
    session_factory = get_session_factory()
    with session_factory() as db:
        summary = seed_synthetic_demo(db)
        print(
            "SYNTHETIC-DEMO seed complete: "
            f"passages_created={summary.passages_created}, "
            f"passages_existing={summary.passages_existing}, "
            f"staging_created={summary.staging_created}, "
            f"staging_existing={summary.staging_existing}"
        )


if __name__ == "__main__":
    main()
