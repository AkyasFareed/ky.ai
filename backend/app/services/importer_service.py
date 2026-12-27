"""Controlled transactional importer from approved staging records into Ky.ai KB."""

import hashlib
import uuid
from datetime import UTC, datetime

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.exceptions import ConflictError, NotFoundError
from app.core.logging import request_id_ctx
from app.core.security import ActorContext
from app.integrations.shamela.adapter import compute_content_hash
from app.models.book import Book, Edition, Volume
from app.models.enums import LicenseStatus, SourceType, StagingStatus, VerificationStatus
from app.models.ingestion import IngestionStagingRecord
from app.models.knowledge import Page, Passage, PassagePage
from app.models.source import Document, Source
from app.models.system import AuditEvent
from app.repositories.ingestion_repository import IngestionRepository
from app.schemas.ingestion import ImportResultResponse
from app.services.curation_service import four_eyes_violations, validate_staging_record


class KnowledgeImporterService:
    """Imports only eligible, licensed, approved staging records into the curated KB."""

    def __init__(self, db: Session) -> None:
        self._db = db
        self._staging = IngestionRepository(db)

    def _get_or_create_source(self, record: IngestionStagingRecord) -> Source:
        source_name = (
            record.book_title_latin
            or record.book_title_arabic
            or record.publisher
            or f"{record.provider}:{record.source_type}"
        )
        stmt = select(Source).where(
            Source.name == source_name,
            Source.source_type == record.source_type,
        )
        existing = self._db.scalar(stmt)
        if existing is not None:
            return existing

        source = Source(
            name=source_name,
            source_type=record.source_type,
            institution_or_publisher=record.publisher,
            author_or_organization=record.author_name,
            madhhab=record.madhhab,
            url_or_storage_ref=record.external_source_url,
            license_status=LicenseStatus.APPROVED.value,
            license_notes=record.license_evidence,
            verification_status=VerificationStatus.VERIFIED.value,
            metadata_json={"provider": record.provider},
        )
        self._db.add(source)
        self._db.flush()
        return source

    def _get_or_create_document(
        self,
        record: IngestionStagingRecord,
        source: Source,
    ) -> Document | None:
        if not record.document_storage_uri:
            return None
        checksum = record.document_checksum_sha256 or hashlib.sha256(
            record.document_storage_uri.encode("utf-8")
        ).hexdigest()
        existing = self._db.scalar(select(Document).where(Document.checksum_sha256 == checksum))
        if existing is not None:
            return existing

        doc = Document(
            source_id=source.id,
            title=record.book_title_latin or record.book_title_arabic or source.name,
            storage_uri=record.document_storage_uri,
            mime_type=record.document_mime_type or "application/octet-stream",
            checksum_sha256=checksum,
            license_status=LicenseStatus.APPROVED.value,
            verification_status=VerificationStatus.VERIFIED.value,
        )
        self._db.add(doc)
        self._db.flush()
        return doc

    def _get_or_create_book_hierarchy(
        self,
        record: IngestionStagingRecord,
        source: Source,
        document: Document | None,
    ) -> tuple[Book, Edition, Volume, list[Page]]:
        title_ar = record.book_title_arabic or record.book_title_latin or source.name
        title_lat = record.book_title_latin or record.book_title_arabic or source.name
        author_lat = record.author_name or "Unknown Author"

        book = self._db.scalar(
            select(Book).where(
                Book.source_id == source.id,
                Book.title_arabic == title_ar,
            )
        )
        if book is None:
            book = Book(
                source_id=source.id,
                title_arabic=title_ar,
                title_latin=title_lat,
                author_arabic=record.author_name,
                author_latin=author_lat,
                madhhab=record.madhhab,
                verification_status=VerificationStatus.VERIFIED.value,
            )
            self._db.add(book)
            self._db.flush()

        ed_id_str = record.edition_identifier or "default-verified-edition"
        fingerprint = hashlib.sha256(
            f"{book.id}|{ed_id_str}|{record.publisher or ''}".encode()
        ).hexdigest()
        edition = self._db.scalar(
            select(Edition).where(Edition.edition_fingerprint == fingerprint)
        )
        if edition is None:
            edition = Edition(
                book_id=book.id,
                document_id=document.id if document else None,
                edition_identifier=ed_id_str,
                edition_fingerprint=fingerprint,
                publisher=record.publisher or "Verified Publisher",
                publication_year=record.publication_year,
                total_volumes=max(1, record.volume_number or 1),
                license_status=LicenseStatus.APPROVED.value,
                verification_status=VerificationStatus.VERIFIED.value,
            )
            self._db.add(edition)
            self._db.flush()

        vol_num = record.volume_number or 1
        volume = self._db.scalar(
            select(Volume).where(
                Volume.edition_id == edition.id,
                Volume.volume_number == vol_num,
            )
        )
        if volume is None:
            volume = Volume(edition_id=edition.id, volume_number=vol_num)
            self._db.add(volume)
            self._db.flush()

        page_numbers: list[int] = list(record.page_numbers_json or [])
        if not page_numbers:
            if record.printed_page_label and record.printed_page_label.isdigit():
                page_numbers = [int(record.printed_page_label)]
            else:
                page_numbers = [1]

        pages: list[Page] = []
        for p_num in page_numbers:
            page = self._db.scalar(
                select(Page).where(
                    Page.volume_id == volume.id,
                    Page.page_number == p_num,
                )
            )
            if page is None:
                page = Page(
                    edition_id=edition.id,
                    volume_id=volume.id,
                    page_number=p_num,
                    printed_page_label=str(p_num),
                )
                self._db.add(page)
                self._db.flush()
            pages.append(page)

        return book, edition, volume, pages

    def import_staging_record(
        self,
        record_id: uuid.UUID,
        actor: ActorContext,
    ) -> ImportResultResponse:
        """Execute a controlled transactional import for an approved staging record."""
        record = self._staging.get_by_id(record_id)
        if record is None:
            raise NotFoundError(f"Staging record '{record_id}' was not found.")

        if record.imported_passage_id is not None:
            raise ConflictError(
                f"Staging record '{record_id}' has already been imported as passage "
                f"'{record.imported_passage_id}'."
            )
        if record.staging_status != StagingStatus.APPROVED.value:
            raise ConflictError(
                f"Only 'approved' staging records can be imported (current: '{record.staging_status}')."
            )
        if record.license_status != LicenseStatus.APPROVED.value:
            raise ConflictError(
                f"Cannot import record with license_status='{record.license_status}'."
            )
        if record.metadata_only:
            raise ConflictError(
                "Restricted metadata_only records cannot be imported into full passage tables."
            )
        if not record.source_metadata_verified or not record.text_transcription_verified:
            raise ConflictError(
                "Import requires source_metadata_verified and text_transcription_verified."
            )

        errors = validate_staging_record(record)
        if errors:
            raise ConflictError(f"Staging record failed curation validation: {errors}")
        four_eyes = four_eyes_violations(record)
        if four_eyes:
            raise ConflictError(" ".join(four_eyes))

        try:
            source = self._get_or_create_source(record)
            document = self._get_or_create_document(record, source)

            book_id: uuid.UUID | None = None
            edition_id: uuid.UUID | None = None
            volume_id: uuid.UUID | None = None
            pages: list[Page] = []

            if record.source_type == SourceType.CLASSICAL_BOOK.value:
                book, edition, volume, pages = self._get_or_create_book_hierarchy(
                    record,
                    source,
                    document,
                )
                book_id = book.id
                edition_id = edition.id
                volume_id = volume.id

            passage_verif = (
                VerificationStatus.VERIFIED.value
                if (
                    record.source_metadata_verified
                    and record.text_transcription_verified
                    and record.scholarly_attribution_verified
                )
                else VerificationStatus.PENDING.value
            )
            translation_verif = (
                VerificationStatus.VERIFIED.value
                if record.translation_verified
                else VerificationStatus.PENDING.value
            )

            passage = Passage(
                source_id=source.id,
                document_id=document.id if document else None,
                edition_id=edition_id,
                volume_id=volume_id,
                page_id=pages[0].id if pages else None,
                locator_type=record.locator_type,
                locator_value=record.locator_value,
                original_arabic_text=record.original_arabic_text,
                normalized_search_text=record.normalized_search_text,
                indonesian_translation=record.indonesian_translation,
                translation_verification_status=translation_verif,
                madhhab=record.madhhab,
                text_transcription_verified=record.text_transcription_verified,
                scholarly_attribution_verified=record.scholarly_attribution_verified,
                verification_status=passage_verif,
                content_hash=record.content_hash,
                review_level=(
                    "scholar_reviewed"
                    if record.text_transcription_verified and record.scholarly_attribution_verified
                    else "unreviewed"
                ),
            )
            self._db.add(passage)
            self._db.flush()

            # Create ordered passage_pages rows for single- or multi-page book passages
            for order_idx, page in enumerate(pages, start=1):
                max_seq = self._db.scalar(
                    select(func.coalesce(func.max(PassagePage.sequence_on_page), 0)).where(
                        PassagePage.page_id == page.id
                    )
                )
                self._db.add(
                    PassagePage(
                        passage_id=passage.id,
                        page_id=page.id,
                        edition_id=edition_id,
                        volume_id=volume_id,
                        page_order=order_idx,
                        sequence_on_page=int(max_seq or 0) + 1,
                    )
                )

            record.imported_passage_id = passage.id
            record.imported_at = datetime.now(UTC)
            record.last_error = None

            self._db.add(
                AuditEvent(
                    event_type="ingestion.imported",
                    actor_type=actor.actor_type,
                    actor_id=actor.actor_id,
                    resource_type="passage",
                    resource_id=str(passage.id),
                    request_id=request_id_ctx.get(),
                    payload={
                        "staging_record_id": str(record.id),
                        "source_id": str(source.id),
                        "source_type": record.source_type,
                        "page_count": len(pages),
                        "scholarly_attribution_verified": record.scholarly_attribution_verified,
                        "translation_verified": record.translation_verified,
                    },
                )
            )
            self._db.commit()

            return ImportResultResponse(
                staging_record_id=record.id,
                source_id=source.id,
                book_id=book_id,
                edition_id=edition_id,
                volume_id=volume_id,
                page_ids=[p.id for p in pages],
                document_id=document.id if document else None,
                passage_id=passage.id,
                metadata_only=record.metadata_only,
                details={
                    "passage_verification_status": passage_verif,
                    "translation_verification_status": translation_verif,
                },
            )
        except Exception:
            self._db.rollback()
            raise


    # ------------------------------------------------------------------------------
    # Automated path (knowledge acquisition). Separate from the human path above:
    # it never sets human verification flags and never reuses human-path sources.
    # ------------------------------------------------------------------------------
    def import_auto_checked(
        self,
        record: IngestionStagingRecord,
        *,
        source_key: str,
        book_title: str,
        author_name: str,
        license_evidence: str | None,
        check_report: dict[str, object],
        risk_level: str,
        actor: ActorContext,
        commit: bool = False,
    ) -> Passage:
        """Import a record that passed all automated checks with an approved book licence.

        Creates a dedicated Source/Book/Edition (keyed by ``source_key``, e.g.
        ``shamela:9851``) with verification_status='pending' (no human verified it) and
        license_status='approved' (book-level licence decision). The passage gets
        review_level='auto_checked'; human flags stay False.
        """
        if record.imported_passage_id is not None:
            raise ConflictError(f"Staging record '{record.id}' has already been imported.")
        if record.license_status != LicenseStatus.APPROVED.value or record.metadata_only:
            raise ConflictError("Automated import requires an approved, non-metadata-only licence.")
        if record.content_hash != compute_content_hash(record.original_arabic_text):
            raise ConflictError("content_hash does not match original_arabic_text.")

        source_name = f"{book_title} [{source_key}]"[:255]
        source = self._db.scalar(
            select(Source).where(Source.name == source_name, Source.source_type == record.source_type)
        )
        if source is None:
            source = Source(
                name=source_name,
                source_type=record.source_type,
                institution_or_publisher=record.publisher,
                author_or_organization=author_name,
                madhhab=record.madhhab,
                url_or_storage_ref=record.external_source_url,
                license_status=LicenseStatus.APPROVED.value,
                license_notes=license_evidence,
                verification_status=VerificationStatus.PENDING.value,
                metadata_json={
                    "provider": record.provider,
                    "acquisition_source_key": source_key,
                    "review_level": "auto_checked",
                },
            )
            self._db.add(source)
            self._db.flush()

        edition_id = volume_id = None
        pages: list[Page] = []
        if record.source_type == SourceType.CLASSICAL_BOOK.value:
            book = self._db.scalar(
                select(Book).where(Book.source_id == source.id, Book.title_arabic == book_title)
            )
            if book is None:
                book = Book(
                    source_id=source.id,
                    title_arabic=book_title,
                    # No transliteration is fabricated: the supplied (Arabic) title is reused.
                    title_latin=book_title,
                    author_arabic=author_name,
                    author_latin=author_name,
                    madhhab=record.madhhab,
                    verification_status=VerificationStatus.PENDING.value,
                )
                self._db.add(book)
                self._db.flush()
            ed_ident = record.edition_identifier or source_key
            fingerprint = hashlib.sha256(f"auto|{book.id}|{ed_ident}".encode()).hexdigest()
            edition = self._db.scalar(select(Edition).where(Edition.edition_fingerprint == fingerprint))
            if edition is None:
                edition = Edition(
                    book_id=book.id,
                    edition_identifier=ed_ident,
                    edition_fingerprint=fingerprint,
                    publisher=record.publisher or f"{record.provider} (edisi digital)",
                    total_volumes=max(1, record.volume_number or 1),
                    license_status=LicenseStatus.APPROVED.value,
                    verification_status=VerificationStatus.PENDING.value,
                )
                self._db.add(edition)
                self._db.flush()
            vol_num = record.volume_number or 1
            volume = self._db.scalar(
                select(Volume).where(Volume.edition_id == edition.id, Volume.volume_number == vol_num)
            )
            if volume is None:
                volume = Volume(edition_id=edition.id, volume_number=vol_num)
                self._db.add(volume)
                self._db.flush()
            for p_num in list(record.page_numbers_json or []):
                page = self._db.scalar(
                    select(Page).where(Page.volume_id == volume.id, Page.page_number == p_num)
                )
                if page is None:
                    page = Page(
                        edition_id=edition.id,
                        volume_id=volume.id,
                        page_number=p_num,
                        printed_page_label=record.printed_page_label or str(p_num),
                    )
                    self._db.add(page)
                    self._db.flush()
                pages.append(page)
            edition_id, volume_id = edition.id, volume.id

        passage = Passage(
            source_id=source.id,
            edition_id=edition_id,
            volume_id=volume_id,
            page_id=pages[0].id if pages else None,
            locator_type=record.locator_type,
            locator_value=record.locator_value or record.external_reference_id,
            original_arabic_text=record.original_arabic_text,
            normalized_search_text=record.normalized_search_text,
            indonesian_translation=None,
            translation_verification_status=VerificationStatus.PENDING.value,
            madhhab=record.madhhab,
            text_transcription_verified=False,
            scholarly_attribution_verified=False,
            verification_status=VerificationStatus.PENDING.value,
            content_hash=record.content_hash,
            review_level="auto_checked",
            auto_checks_passed=True,
            auto_check_report=check_report,
            risk_level=risk_level,
        )
        self._db.add(passage)
        self._db.flush()
        for order_idx, page in enumerate(pages, start=1):
            max_seq = self._db.scalar(
                select(func.coalesce(func.max(PassagePage.sequence_on_page), 0)).where(
                    PassagePage.page_id == page.id
                )
            )
            self._db.add(
                PassagePage(
                    passage_id=passage.id,
                    page_id=page.id,
                    edition_id=edition_id,
                    volume_id=volume_id,
                    page_order=order_idx,
                    sequence_on_page=int(max_seq or 0) + 1,
                )
            )
        record.imported_passage_id = passage.id
        record.imported_at = datetime.now(UTC)
        self._db.add(
            AuditEvent(
                event_type="acquisition.auto_imported",
                actor_type=actor.actor_type,
                actor_id=actor.actor_id,
                resource_type="passage",
                resource_id=str(passage.id),
                request_id=request_id_ctx.get(),
                payload={
                    "staging_record_id": str(record.id),
                    "source_key": source_key,
                    "review_level": "auto_checked",
                    "risk_level": risk_level,
                },
            )
        )
        self._db.flush()
        if commit:
            self._db.commit()
        return passage
