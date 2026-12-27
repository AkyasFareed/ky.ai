"""Read-only repository queries for publicly eligible Living References data."""

import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.book import Book, Edition, Volume
from app.models.enums import LicenseStatus, VerificationStatus
from app.models.knowledge import Page, PageAnchor, Passage, PassagePage
from app.models.source import Document, Source
from app.retrieval.eligibility import apply_public_passage_eligibility


class ReferenceRepository:
    """Queries publicly approved and verified passages, pages, and anchors."""

    def __init__(self, db: Session) -> None:
        self._db = db

    def get_public_passage_bundle(
        self,
        passage_id: uuid.UUID,
    ) -> tuple[Passage, Source, Document | None, Book | None, Edition | None, Volume | None] | None:
        """Fetch a passage only when its source, book/edition, and passage are publicly eligible."""
        # Single source of truth for public eligibility (human-reviewed OR auto-checked path).
        eligible_id = self._db.scalar(
            apply_public_passage_eligibility(select(Passage.id).where(Passage.id == passage_id))
        )
        if eligible_id is None:
            return None
        passage = self._db.get(Passage, passage_id)
        if passage is None:
            return None

        source = self._db.get(Source, passage.source_id)
        is_auto_checked = getattr(passage, "review_level", None) == "auto_checked"
        if (
            source is None
            or source.license_status != LicenseStatus.APPROVED.value
            or (
                not is_auto_checked
                and source.verification_status != VerificationStatus.VERIFIED.value
            )
        ):
            return None

        document = self._db.get(Document, passage.document_id) if passage.document_id else None
        if document is not None and document.license_status != LicenseStatus.APPROVED.value:
            return None

        edition = self._db.get(Edition, passage.edition_id) if passage.edition_id else None
        book: Book | None = None
        if edition is not None:
            if edition.license_status != LicenseStatus.APPROVED.value:
                return None
            if edition.document_id:
                edition_doc = self._db.get(Document, edition.document_id)
                if (
                    edition_doc is not None
                    and edition_doc.license_status != LicenseStatus.APPROVED.value
                ):
                    return None
                if document is None:
                    document = edition_doc
            book = self._db.get(Book, edition.book_id)
            if book is None or book.verification_status != VerificationStatus.VERIFIED.value:
                return None

        volume = self._db.get(Volume, passage.volume_id) if passage.volume_id else None
        return passage, source, document, book, edition, volume

    def get_ordered_passage_pages(
        self,
        passage_id: uuid.UUID,
    ) -> list[tuple[PassagePage, Page]]:
        stmt = (
            select(PassagePage, Page)
            .join(Page, PassagePage.page_id == Page.id)
            .where(PassagePage.passage_id == passage_id)
            .order_by(PassagePage.page_order.asc())
        )
        return [(row[0], row[1]) for row in self._db.execute(stmt).all()]

    def get_verified_anchors_for_passage_page(
        self,
        passage_page_id: uuid.UUID,
    ) -> list[PageAnchor]:
        stmt = (
            select(PageAnchor)
            .where(
                PageAnchor.passage_page_id == passage_page_id,
                PageAnchor.verification_status == VerificationStatus.VERIFIED.value,
            )
            .order_by(PageAnchor.y.asc(), PageAnchor.x.asc())
        )
        return list(self._db.scalars(stmt).all())

    def get_public_page_bundle(
        self,
        page_id: uuid.UUID,
    ) -> tuple[Page, Volume, Edition, Book, Source, Document | None] | None:
        """Fetch a scanned page only when its edition, book, and source are publicly eligible."""
        page = self._db.get(Page, page_id)
        if page is None:
            return None
        volume = self._db.get(Volume, page.volume_id)
        edition = self._db.get(Edition, page.edition_id)
        if volume is None or edition is None:
            return None
        if edition.license_status != LicenseStatus.APPROVED.value:
            return None

        book = self._db.get(Book, edition.book_id)
        if book is None or book.verification_status != VerificationStatus.VERIFIED.value:
            return None

        source = self._db.get(Source, book.source_id)
        if (
            source is None
            or source.license_status != LicenseStatus.APPROVED.value
            or source.verification_status != VerificationStatus.VERIFIED.value
        ):
            return None

        document = self._db.get(Document, edition.document_id) if edition.document_id else None
        return page, volume, edition, book, source, document

    def get_public_passages_on_page(
        self,
        page_id: uuid.UUID,
    ) -> list[tuple[PassagePage, Passage]]:
        stmt = (
            select(PassagePage, Passage)
            .join(Passage, PassagePage.passage_id == Passage.id)
            .where(
                PassagePage.page_id == page_id,
                Passage.verification_status == VerificationStatus.VERIFIED.value,
            )
            .order_by(PassagePage.sequence_on_page.asc())
        )
        return [(row[0], row[1]) for row in self._db.execute(stmt).all()]

    def get_neighbor_passages_by_page(
        self,
        passage: Passage,
        *,
        limit: int = 2,
    ) -> tuple[list[Passage], list[Passage]]:
        """Resolve surrounding verified passages using explicit prev/next links or page order."""
        prev_items: list[Passage] = []
        next_items: list[Passage] = []

        # 1. Traverse explicit previous_passage_id chain if present
        cursor_id = passage.previous_passage_id
        seen: set[uuid.UUID] = {passage.id}
        while cursor_id and len(prev_items) < limit and cursor_id not in seen:
            seen.add(cursor_id)
            bundle = self.get_public_passage_bundle(cursor_id)
            if bundle is None:
                break
            prev_p = bundle[0]
            prev_items.insert(0, prev_p)
            cursor_id = prev_p.previous_passage_id

        # 2. Traverse explicit next_passage_id chain if present
        cursor_id = passage.next_passage_id
        while cursor_id and len(next_items) < limit and cursor_id not in seen:
            seen.add(cursor_id)
            bundle = self.get_public_passage_bundle(cursor_id)
            if bundle is None:
                break
            next_p = bundle[0]
            next_items.append(next_p)
            cursor_id = next_p.next_passage_id

        # 3. Fallback to ordered passages on the same volume/page if explicit links are absent
        if not prev_items and not next_items and passage.page_id is not None:
            on_page = self.get_public_passages_on_page(passage.page_id)
            idx = next((i for i, (_pp, p) in enumerate(on_page) if p.id == passage.id), None)
            if idx is not None:
                prev_items = [p for _pp, p in on_page[max(0, idx - limit) : idx]]
                next_items = [p for _pp, p in on_page[idx + 1 : idx + 1 + limit]]

        return prev_items, next_items
