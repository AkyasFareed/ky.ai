"""Explicit public-safe Pydantic schemas for Living References endpoints."""

import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field


class VerificationBreakdown(BaseModel):
    """Five distinct, non-interchangeable scholarly and licensing verification states."""

    source_metadata_verified: bool
    arabic_transcription_verified: bool
    translation_verified: bool
    scholarly_attribution_verified: bool
    license_approved: bool


class PublicPageAssetRead(BaseModel):
    """Access-controlled public descriptor for a scanned page asset."""

    asset_type: Literal["image", "pdf_page"] = "image"
    url: str | None = None
    expires_at: datetime | None = None
    mime_type: str | None = None
    width: int | None = None
    height: int | None = None
    checksum_sha256: str | None = None
    available: bool = False


class PublicAnchorRead(BaseModel):
    """Verified visual highlight region on a scanned page."""

    id: uuid.UUID
    passage_page_id: uuid.UUID
    page_id: uuid.UUID
    passage_id: uuid.UUID
    coordinate_system: Literal["normalized_0_1", "pixel"] = "normalized_0_1"
    x: float
    y: float
    width: float
    height: float
    polygon_coordinates: list[list[float]] | None = None


class PublicReferencePageRead(BaseModel):
    """Ordered scanned page entry belonging to a single- or multi-page passage."""

    id: uuid.UUID
    edition_id: uuid.UUID
    volume_id: uuid.UUID
    page_number: int
    printed_page_label: str | None = None
    page_order: int = 1
    sequence_on_page: int = 1
    asset: PublicPageAssetRead | None = None
    anchors: list[PublicAnchorRead] = Field(default_factory=list)


class BibliographicMetadataRead(BaseModel):
    """Available bibliographic metadata without fabricating missing fields."""

    source_id: uuid.UUID
    source_name: str
    source_type: str
    institution_or_publisher: str | None = None
    madhhab: str | None = None

    book_id: uuid.UUID | None = None
    title_arabic: str | None = None
    title_latin: str | None = None
    author_arabic: str | None = None
    author_latin: str | None = None

    edition_id: uuid.UUID | None = None
    edition_identifier: str | None = None
    publisher: str | None = None
    publication_year: int | None = None

    volume_id: uuid.UUID | None = None
    volume_number: int | None = None
    printed_page_labels: list[str] = Field(default_factory=list)

    locator_type: str | None = None
    locator_value: str | None = None


class PublicPassageSnippetRead(BaseModel):
    """Public-safe passage snippet used in context and page views."""

    id: uuid.UUID
    original_arabic_text: str
    indonesian_translation: str | None = None
    translation_verified: bool = False
    language: str = "ar"
    madhhab: str | None = None
    page_id: uuid.UUID | None = None
    printed_page_label: str | None = None
    sequence_on_page: int | None = None
    relation: Literal["previous", "current", "next"] = "current"


class LivingReferenceResponse(BaseModel):
    """Complete Living References payload for a verified public passage."""

    passage_id: uuid.UUID
    original_arabic_text: str
    indonesian_translation: str | None = None
    language: str = "ar"
    madhhab: str | None = None
    content_hash: str
    bibliographic: BibliographicMetadataRead
    verification: VerificationBreakdown
    pages: list[PublicReferencePageRead] = Field(default_factory=list)
    previous_passage_id: uuid.UUID | None = None
    next_passage_id: uuid.UUID | None = None


class ReferencePagesResponse(BaseModel):
    """Ordered pages, licensed assets, and verified anchors for a passage."""

    passage_id: uuid.UUID
    total_pages: int
    pages: list[PublicReferencePageRead] = Field(default_factory=list)


class ReferenceContextResponse(BaseModel):
    """Surrounding context before and after a cited passage."""

    passage_id: uuid.UUID
    previous_passages: list[PublicPassageSnippetRead] = Field(default_factory=list)
    current_passage: PublicPassageSnippetRead
    next_passages: list[PublicPassageSnippetRead] = Field(default_factory=list)


class PublicPagePassageRead(BaseModel):
    """Verified passage appearing on a specific scanned page with its anchors."""

    passage_id: uuid.UUID
    original_arabic_text: str
    indonesian_translation: str | None = None
    translation_verified: bool = False
    sequence_on_page: int
    anchors: list[PublicAnchorRead] = Field(default_factory=list)


class PublicPageDetailResponse(BaseModel):
    """Public detail view of a single scanned page and its verified passages/anchors."""

    page_id: uuid.UUID
    edition_id: uuid.UUID
    volume_id: uuid.UUID
    page_number: int
    printed_page_label: str | None = None
    bibliographic: BibliographicMetadataRead
    asset: PublicPageAssetRead | None = None
    passages: list[PublicPagePassageRead] = Field(default_factory=list)
