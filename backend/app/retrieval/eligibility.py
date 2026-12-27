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

A second, separately labelled path admits automatically checked passages
(review_level == 'auto_checked') when PUBLIC_AUTO_CHECKED_ENABLED is true, the
automated integrity checks passed, and the source / edition / document licences
are approved (a restricted or rejected licence is never public). Such passages are
surfaced with review_level so the UI can label them "dicek otomatis, belum
diperiksa ulama". The human-verified rule above is unchanged.
"""

from sqlalchemy import ColumnElement, Select, and_, or_
from sqlalchemy.orm import aliased

from app.models.book import Book, Edition
from app.models.enums import LicenseStatus, VerificationStatus
from app.models.knowledge import Passage
from app.models.source import Document, Source

PassageDocument = aliased(Document, name="passage_document")
EditionDocument = aliased(Document, name="edition_document")


def _auto_checked_enabled() -> bool:
    from app.acquisition.config import get_acquisition_settings

    return get_acquisition_settings().PUBLIC_AUTO_CHECKED_ENABLED


def public_passage_condition(*, include_auto_checked: bool | None = None) -> ColumnElement[bool]:
    """WHERE condition for public passages (requires the joins of apply_public_passage_eligibility)."""
    human = and_(
        Passage.verification_status == VerificationStatus.VERIFIED.value,
        Passage.text_transcription_verified.is_(True),
        Passage.scholarly_attribution_verified.is_(True),
        Source.license_status == LicenseStatus.APPROVED.value,
        Source.verification_status == VerificationStatus.VERIFIED.value,
        or_(
            Passage.edition_id.is_(None),
            and_(
                Edition.license_status == LicenseStatus.APPROVED.value,
                Book.verification_status == VerificationStatus.VERIFIED.value,
            ),
        ),
    )
    if include_auto_checked is None:
        include_auto_checked = _auto_checked_enabled()
    if not include_auto_checked:
        return human
    auto = and_(
        Passage.review_level == "auto_checked",
        Passage.auto_checks_passed.is_(True),
        Source.license_status == LicenseStatus.APPROVED.value,
        or_(Passage.edition_id.is_(None), Edition.license_status == LicenseStatus.APPROVED.value),
    )
    return or_(human, auto)


def apply_public_passage_eligibility(stmt: Select) -> Select:
    """Join required provenance tables and enforce all public eligibility rules."""
    return (
        stmt.join(Source, Passage.source_id == Source.id)
        .outerjoin(Edition, Passage.edition_id == Edition.id)
        .outerjoin(Book, Edition.book_id == Book.id)
        .outerjoin(PassageDocument, Passage.document_id == PassageDocument.id)
        .outerjoin(EditionDocument, Edition.document_id == EditionDocument.id)
        .where(
            public_passage_condition(),
            # Document licences apply to both paths
            or_(
                Passage.document_id.is_(None),
                PassageDocument.license_status == LicenseStatus.APPROVED.value,
            ),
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


def is_passage_public_auto_checked(passage: Passage, source_license: str, edition_license: str | None) -> bool:
    """Python mirror of the auto-checked branch (used by non-SQL paths)."""
    return (
        _auto_checked_enabled()
        and passage.review_level == "auto_checked"
        and bool(passage.auto_checks_passed)
        and source_license == LicenseStatus.APPROVED.value
        and (passage.edition_id is None or edition_license == LicenseStatus.APPROVED.value)
    )
