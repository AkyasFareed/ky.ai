"""Shared public eligibility enforcement for all Ky.ai retrieval and reference paths.

Ensures that public queries ONLY return knowledge that satisfies:
- passage.verification_status == 'verified'
- passage.text_transcription_verified IS TRUE
- passage.scholarly_attribution_verified IS TRUE
- source.license_status == 'approved'
- source.verification_status == 'verified'
- if passage.edition_id is set: edition.license_status == 'approved' AND book.verification_status == 'verified'
- if passage.document_id OR edition.document_id is set: document.license_status == 'approved'
- Translations are only eligible when translation_verification_status == 'verified'
"""

from sqlalchemy import Select, and_, or_
from sqlalchemy.orm import aliased

from app.models.book import Book, Edition
from app.models.enums import LicenseStatus, VerificationStatus
from app.models.knowledge import Passage
from app.models.source import Document, Source

PassageDocument = aliased(Document, name="passage_document")
EditionDocument = aliased(Document, name="edition_document")


def apply_public_passage_eligibility(stmt: Select) -> Select:
    """Join required provenance tables and enforce all public eligibility rules."""
    return (
        stmt.join(Source, Passage.source_id == Source.id)
        .outerjoin(Edition, Passage.edition_id == Edition.id)
        .outerjoin(Book, Edition.book_id == Book.id)
        .outerjoin(PassageDocument, Passage.document_id == PassageDocument.id)
        .outerjoin(EditionDocument, Edition.document_id == EditionDocument.id)
        .where(
            Passage.verification_status == VerificationStatus.VERIFIED.value,
            Passage.text_transcription_verified.is_(True),
            Passage.scholarly_attribution_verified.is_(True),
            Source.license_status == LicenseStatus.APPROVED.value,
            Source.verification_status == VerificationStatus.VERIFIED.value,
            # If tied to a book edition, both edition license and book verification must pass
            or_(
                Passage.edition_id.is_(None),
                and_(
                    Edition.license_status == LicenseStatus.APPROVED.value,
                    Book.verification_status == VerificationStatus.VERIFIED.value,
                ),
            ),
            # If tied directly to a document, its license must be approved
            or_(
                Passage.document_id.is_(None),
                PassageDocument.license_status == LicenseStatus.APPROVED.value,
            ),
            # If the book's edition references a document, its license must ALSO be approved
            or_(
                Edition.document_id.is_(None),
                EditionDocument.license_status == LicenseStatus.APPROVED.value,
            ),
        )
    )


def verified_translation_or_none(passage: Passage) -> tuple[str | None, bool]:
    """Return Indonesian translation ONLY when independently verified."""
    if (
        passage.indonesian_translation
        and passage.translation_verification_status == VerificationStatus.VERIFIED.value
    ):
        return passage.indonesian_translation, True
    return None, False
