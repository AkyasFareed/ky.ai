"""Service assembling public-safe Living References payloads."""

import uuid

from sqlalchemy.orm import Session

from app.core.exceptions import NotFoundError
from app.models.book import Book, Edition, Volume
from app.models.enums import LicenseStatus, VerificationStatus
from app.models.knowledge import Page, PageAnchor, Passage, PassagePage
from app.models.source import Document, Source
from app.repositories.reference_repository import ReferenceRepository
from app.schemas.reference import (
    BibliographicMetadataRead,
    LivingReferenceResponse,
    PublicAnchorRead,
    PublicPageAssetRead,
    PublicPageDetailResponse,
    PublicPagePassageRead,
    PublicPassageSnippetRead,
    PublicReferencePageRead,
    ReferenceContextResponse,
    ReferencePagesResponse,
    VerificationBreakdown,
)
from app.storage.providers import SignedUrlStorageProvider, resolve_public_page_asset


class ReferenceService:
    """Coordinates read-only Living References assembly with strict licensing gates."""

    def __init__(
        self,
        db: Session,
        storage_provider: SignedUrlStorageProvider | None = None,
    ) -> None:
        self._db = db
        self._repo = ReferenceRepository(db)
        self._storage = storage_provider or SignedUrlStorageProvider()

    @staticmethod
    def _to_anchor_read(anchor: PageAnchor) -> PublicAnchorRead:
        return PublicAnchorRead(
            id=anchor.id,
            passage_page_id=anchor.passage_page_id,
            page_id=anchor.page_id,
            passage_id=anchor.passage_id,
            coordinate_system=anchor.coordinate_system,  # type: ignore[arg-type]
            x=anchor.x,
            y=anchor.y,
            width=anchor.width,
            height=anchor.height,
            polygon_coordinates=anchor.polygon_coordinates,
        )

    def _resolve_asset_read(
        self,
        page: Page,
        source: Source,
        edition: Edition | None,
        document: Document | None,
    ) -> PublicPageAssetRead | None:
        resolved = resolve_public_page_asset(
            image_uri=page.image_uri,
            mime_type=page.image_mime_type,
            width=page.image_width,
            height=page.image_height,
            checksum_sha256=page.image_checksum_sha256,
            source_license_status=source.license_status,
            source_verification_status=source.verification_status,
            edition_license_status=edition.license_status if edition else None,
            document_license_status=document.license_status if document else None,
            provider=self._storage,
        )
        if resolved is None:
            return None
        return PublicPageAssetRead(
            asset_type=resolved.asset_type,
            url=resolved.url,
            expires_at=resolved.expires_at,
            mime_type=resolved.mime_type,
            width=resolved.width,
            height=resolved.height,
            checksum_sha256=resolved.checksum_sha256,
            available=resolved.available,
        )

    def _build_bibliographic(
        self,
        *,
        source: Source,
        book: Book | None,
        edition: Edition | None,
        volume: Volume | None,
        printed_page_labels: list[str],
        passage: Passage | None = None,
    ) -> BibliographicMetadataRead:
        return BibliographicMetadataRead(
            source_id=source.id,
            source_name=source.name,
            source_type=source.source_type,
            institution_or_publisher=source.institution_or_publisher,
            madhhab=(passage.madhhab if passage else None)
            or (book.madhhab if book else None)
            or source.madhhab,
            book_id=book.id if book else None,
            title_arabic=book.title_arabic if book else None,
            title_latin=book.title_latin if book else None,
            author_arabic=book.author_arabic if book else None,
            author_latin=book.author_latin if book else source.author_or_organization,
            edition_id=edition.id if edition else None,
            edition_identifier=edition.edition_identifier if edition else None,
            publisher=edition.publisher if edition else source.institution_or_publisher,
            publication_year=edition.publication_year if edition else None,
            volume_id=volume.id if volume else None,
            volume_number=volume.volume_number if volume else None,
            printed_page_labels=printed_page_labels,
            locator_type=passage.locator_type if passage else None,
            locator_value=passage.locator_value if passage else None,
        )

    def _build_reference_pages(
        self,
        passage_id: uuid.UUID,
        source: Source,
        edition: Edition | None,
        document: Document | None,
    ) -> list[PublicReferencePageRead]:
        ordered_links: list[tuple[PassagePage, Page]] = self._repo.get_ordered_passage_pages(
            passage_id
        )
        result: list[PublicReferencePageRead] = []
        for pp, page in ordered_links:
            anchors = self._repo.get_verified_anchors_for_passage_page(pp.id)
            asset = self._resolve_asset_read(page, source, edition, document)
            result.append(
                PublicReferencePageRead(
                    id=page.id,
                    edition_id=page.edition_id,
                    volume_id=page.volume_id,
                    page_number=page.page_number,
                    printed_page_label=page.printed_page_label,
                    page_order=pp.page_order,
                    sequence_on_page=pp.sequence_on_page,
                    asset=asset,
                    anchors=[self._to_anchor_read(a) for a in anchors],
                )
            )
        return result

    @staticmethod
    def _verified_translation(passage: Passage) -> tuple[str | None, bool]:
        if (
            passage.indonesian_translation
            and passage.translation_verification_status == VerificationStatus.VERIFIED.value
        ):
            return passage.indonesian_translation, True
        return None, False

    def get_reference(self, passage_id: uuid.UUID) -> LivingReferenceResponse:
        bundle = self._repo.get_public_passage_bundle(passage_id)
        if bundle is None:
            raise NotFoundError(f"Public reference for passage '{passage_id}' was not found.")

        passage, source, document, book, edition, volume = bundle
        pages = self._build_reference_pages(passage.id, source, edition, document)
        printed_labels = [
            p.printed_page_label or str(p.page_number) for p in pages
        ]
        translation, translation_verified = self._verified_translation(passage)

        verification = VerificationBreakdown(
            source_metadata_verified=source.verification_status == VerificationStatus.VERIFIED.value
            and (book is None or book.verification_status == VerificationStatus.VERIFIED.value),
            arabic_transcription_verified=passage.text_transcription_verified,
            translation_verified=translation_verified,
            scholarly_attribution_verified=passage.scholarly_attribution_verified,
            license_approved=(
                source.license_status == LicenseStatus.APPROVED.value
                and (edition is None or edition.license_status == LicenseStatus.APPROVED.value)
                and (document is None or document.license_status == LicenseStatus.APPROVED.value)
            ),
        )

        return LivingReferenceResponse(
            passage_id=passage.id,
            original_arabic_text=passage.original_arabic_text,
            indonesian_translation=translation,
            language=passage.language,
            madhhab=passage.madhhab or (book.madhhab if book else None) or source.madhhab,
            content_hash=passage.content_hash,
            bibliographic=self._build_bibliographic(
                source=source,
                book=book,
                edition=edition,
                volume=volume,
                printed_page_labels=printed_labels,
                passage=passage,
            ),
            verification=verification,
            pages=pages,
            previous_passage_id=passage.previous_passage_id,
            next_passage_id=passage.next_passage_id,
        )

    def get_reference_pages(self, passage_id: uuid.UUID) -> ReferencePagesResponse:
        bundle = self._repo.get_public_passage_bundle(passage_id)
        if bundle is None:
            raise NotFoundError(f"Public reference for passage '{passage_id}' was not found.")

        passage, source, document, _book, edition, _volume = bundle
        pages = self._build_reference_pages(passage.id, source, edition, document)
        return ReferencePagesResponse(
            passage_id=passage.id,
            total_pages=len(pages),
            pages=pages,
        )

    def _to_snippet(
        self,
        passage: Passage,
        relation: str,
    ) -> PublicPassageSnippetRead:
        translation, translation_verified = self._verified_translation(passage)
        page_label: str | None = None
        if passage.page_id:
            page = self._db.get(Page, passage.page_id)
            if page is not None:
                page_label = page.printed_page_label or str(page.page_number)
        return PublicPassageSnippetRead(
            id=passage.id,
            original_arabic_text=passage.original_arabic_text,
            indonesian_translation=translation,
            translation_verified=translation_verified,
            language=passage.language,
            madhhab=passage.madhhab,
            page_id=passage.page_id,
            printed_page_label=page_label,
            sequence_on_page=passage.sequence_on_page,
            relation=relation,  # type: ignore[arg-type]
        )

    def get_reference_context(
        self,
        passage_id: uuid.UUID,
        *,
        limit: int = 2,
    ) -> ReferenceContextResponse:
        bundle = self._repo.get_public_passage_bundle(passage_id)
        if bundle is None:
            raise NotFoundError(f"Public reference for passage '{passage_id}' was not found.")

        passage = bundle[0]
        prev_passages, next_passages = self._repo.get_neighbor_passages_by_page(
            passage,
            limit=limit,
        )
        return ReferenceContextResponse(
            passage_id=passage.id,
            previous_passages=[self._to_snippet(p, "previous") for p in prev_passages],
            current_passage=self._to_snippet(passage, "current"),
            next_passages=[self._to_snippet(p, "next") for p in next_passages],
        )

    def get_page_detail(self, page_id: uuid.UUID) -> PublicPageDetailResponse:
        bundle = self._repo.get_public_page_bundle(page_id)
        if bundle is None:
            raise NotFoundError(f"Public page '{page_id}' was not found.")

        page, volume, edition, book, source, document = bundle
        asset = self._resolve_asset_read(page, source, edition, document)
        page_passages = self._repo.get_public_passages_on_page(page.id)

        passages_out: list[PublicPagePassageRead] = []
        for pp, passage in page_passages:
            anchors = self._repo.get_verified_anchors_for_passage_page(pp.id)
            translation, translation_verified = self._verified_translation(passage)
            passages_out.append(
                PublicPagePassageRead(
                    passage_id=passage.id,
                    original_arabic_text=passage.original_arabic_text,
                    indonesian_translation=translation,
                    translation_verified=translation_verified,
                    sequence_on_page=pp.sequence_on_page,
                    anchors=[self._to_anchor_read(a) for a in anchors],
                )
            )

        return PublicPageDetailResponse(
            page_id=page.id,
            edition_id=page.edition_id,
            volume_id=page.volume_id,
            page_number=page.page_number,
            printed_page_label=page.printed_page_label,
            bibliographic=self._build_bibliographic(
                source=source,
                book=book,
                edition=edition,
                volume=volume,
                printed_page_labels=[page.printed_page_label or str(page.page_number)],
            ),
            asset=asset,
            passages=passages_out,
        )
