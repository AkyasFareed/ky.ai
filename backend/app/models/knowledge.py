"""Knowledge content and visual reference ORM models.

Includes pages, passages, passage_pages (multi-page passages), page_anchors
(Living References), and passage_relations.

Supports both classical multi-volume/multi-page books and non-book sources
(institutional fatwas, Bahtsul Masail, scholarly articles, digital documents)
via document-based locators and conditional relational constraints.
"""

import uuid

from sqlalchemy import (
    JSON,
    Boolean,
    CheckConstraint,
    Float,
    ForeignKey,
    ForeignKeyConstraint,
    Integer,
    String,
    Text,
    UniqueConstraint,
    false,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy.types import Uuid

from app.db.base import Base, TimestampMixin, UUIDPrimaryKeyMixin
from app.models.enums import (
    CoordinateSystem,
    LocatorType,
    Madhhab,
    PassageRelationType,
    VerificationStatus,
    sql_enum_values,
)


class Page(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Individual page belonging to a specific volume and edition, with scan metadata."""

    __tablename__ = "pages"
    __table_args__ = (
        UniqueConstraint("volume_id", "page_number", name="uq_pages_volume_page_number"),
        UniqueConstraint("id", "edition_id", "volume_id", name="uq_pages_id_edition_volume"),
        ForeignKeyConstraint(
            ["volume_id", "edition_id"],
            ["volumes.id", "volumes.edition_id"],
            name="fk_pages_volume_matches_edition",
            ondelete="RESTRICT",
        ),
        CheckConstraint("page_number >= 1", name="page_number_positive"),
        CheckConstraint("image_width IS NULL OR image_width > 0", name="image_width_positive"),
        CheckConstraint("image_height IS NULL OR image_height > 0", name="image_height_positive"),
    )

    edition_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("editions.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    volume_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("volumes.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    page_number: Mapped[int] = mapped_column(Integer, nullable=False)
    printed_page_label: Mapped[str | None] = mapped_column(String(32), nullable=True)
    image_uri: Mapped[str | None] = mapped_column(Text, nullable=True)
    image_width: Mapped[int | None] = mapped_column(Integer, nullable=True)
    image_height: Mapped[int | None] = mapped_column(Integer, nullable=True)
    image_mime_type: Mapped[str | None] = mapped_column(String(64), nullable=True)
    image_checksum_sha256: Mapped[str | None] = mapped_column(String(64), nullable=True)
    image_metadata: Mapped[dict[str, object] | None] = mapped_column(JSON, nullable=True)

    passage_links: Mapped[list["PassagePage"]] = relationship(
        back_populates="page",
        foreign_keys="PassagePage.page_id",
        passive_deletes=True,
    )
    anchors: Mapped[list["PageAnchor"]] = relationship(
        back_populates="page",
        foreign_keys="PageAnchor.page_id",
        passive_deletes=True,
    )


class Passage(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Curated knowledge unit supporting both book editions and non-book sources.

    Original Arabic text is immutable and never overwritten by normalization or OCR.
    Translations are stored separately with independent verification status.
    Multi-page book passages link to pages via `passage_pages`.
    """

    __tablename__ = "passages"
    __table_args__ = (
        ForeignKeyConstraint(
            ["volume_id", "edition_id"],
            ["volumes.id", "volumes.edition_id"],
            name="fk_passages_volume_matches_edition",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["page_id", "edition_id", "volume_id"],
            ["pages.id", "pages.edition_id", "pages.volume_id"],
            name="fk_passages_page_edition_volume",
            ondelete="RESTRICT",
        ),
        CheckConstraint(
            "edition_id IS NOT NULL OR document_id IS NOT NULL OR locator_value IS NOT NULL",
            name="has_book_or_document_locator",
        ),
        CheckConstraint(
            "volume_id IS NULL OR edition_id IS NOT NULL",
            name="volume_requires_edition",
        ),
        CheckConstraint(
            "page_id IS NULL OR (edition_id IS NOT NULL AND volume_id IS NOT NULL)",
            name="page_requires_edition_and_volume",
        ),
        CheckConstraint(
            "sequence_on_page IS NULL OR sequence_on_page >= 1",
            name="sequence_positive",
        ),
        CheckConstraint(
            f"locator_type IS NULL OR locator_type IN ({sql_enum_values(LocatorType)})",
            name="locator_type_valid",
        ),
        CheckConstraint("length(trim(original_arabic_text)) > 0", name="arabic_text_non_empty"),
        CheckConstraint(
            f"verification_status IN ({sql_enum_values(VerificationStatus)})",
            name="verification_status_valid",
        ),
        CheckConstraint(
            f"translation_verification_status IN ({sql_enum_values(VerificationStatus)})",
            name="translation_verification_status_valid",
        ),
        CheckConstraint(
            f"madhhab IS NULL OR madhhab IN ({sql_enum_values(Madhhab)})",
            name="madhhab_valid",
        ),
        CheckConstraint(
            "previous_passage_id IS NULL OR previous_passage_id != id",
            name="no_self_previous",
        ),
        CheckConstraint(
            "next_passage_id IS NULL OR next_passage_id != id",
            name="no_self_next",
        ),
        CheckConstraint(
            "review_level IN ('unreviewed', 'auto_checked', 'scholar_reviewed')",
            name="review_level_valid",
        ),
    )

    source_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("sources.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    document_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("documents.id", ondelete="RESTRICT"),
        nullable=True,
        index=True,
    )
    edition_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("editions.id", ondelete="RESTRICT"),
        nullable=True,
        index=True,
    )
    volume_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("volumes.id", ondelete="RESTRICT"),
        nullable=True,
        index=True,
    )
    page_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("pages.id", ondelete="RESTRICT"),
        nullable=True,
        index=True,
    )
    chapter_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("chapters.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    sequence_on_page: Mapped[int | None] = mapped_column(Integer, nullable=True)

    # Non-book / document locator metadata (fatwa number, decision number, article section, etc.)
    locator_type: Mapped[str | None] = mapped_column(String(32), nullable=True, index=True)
    locator_value: Mapped[str | None] = mapped_column(String(255), nullable=True)

    # Original Arabic text is authoritative and must never be overwritten by normalization/OCR.
    original_arabic_text: Mapped[str] = mapped_column(Text, nullable=False)
    normalized_search_text: Mapped[str] = mapped_column(Text, nullable=False)

    # Translations are stored separately with their own verification lifecycle.
    indonesian_translation: Mapped[str | None] = mapped_column(Text, nullable=True)
    translation_verification_status: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        default=VerificationStatus.PENDING.value,
    )

    language: Mapped[str] = mapped_column(String(16), nullable=False, default="ar")
    madhhab: Mapped[str | None] = mapped_column(String(32), nullable=True, index=True)
    # Granular verification gates preserved independently from ingestion staging
    text_transcription_verified: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=False,
    )
    scholarly_attribution_verified: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=False,
    )
    verification_status: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        default=VerificationStatus.PENDING.value,
        index=True,
    )
    content_hash: Mapped[str] = mapped_column(String(64), nullable=False, index=True)

    # How this passage was reviewed. "scholar_reviewed" = human gates (four-eyes) passed;
    # "auto_checked" = passed automated acquisition checks only (never a human claim);
    # "unreviewed" = neither. Human verification flags above are never set by machines.
    review_level: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        default="unreviewed",
        server_default="unreviewed",
        index=True,
    )
    auto_checks_passed: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default=false()
    )
    auto_check_report: Mapped[dict[str, object] | None] = mapped_column(JSON, nullable=True)
    risk_level: Mapped[str | None] = mapped_column(String(16), nullable=True)

    previous_passage_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("passages.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    next_passage_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("passages.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )

    page_links: Mapped[list["PassagePage"]] = relationship(
        back_populates="passage",
        order_by="PassagePage.page_order",
        passive_deletes=True,
    )
    anchors: Mapped[list["PageAnchor"]] = relationship(
        back_populates="passage",
        foreign_keys="PageAnchor.passage_id",
        passive_deletes=True,
    )


class PassagePage(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Ordered many-to-many association linking a passage to one or more book pages."""

    __tablename__ = "passage_pages"
    __table_args__ = (
        UniqueConstraint("passage_id", "page_id", name="uq_passage_pages_passage_page"),
        UniqueConstraint("passage_id", "page_order", name="uq_passage_pages_passage_order"),
        UniqueConstraint("page_id", "sequence_on_page", name="uq_passage_pages_page_sequence"),
        UniqueConstraint(
            "id",
            "page_id",
            "passage_id",
            name="uq_passage_pages_id_page_passage",
        ),
        ForeignKeyConstraint(
            ["page_id", "edition_id", "volume_id"],
            ["pages.id", "pages.edition_id", "pages.volume_id"],
            name="fk_passage_pages_page_edition_volume",
            ondelete="RESTRICT",
        ),
        CheckConstraint("page_order >= 1", name="page_order_positive"),
        CheckConstraint("sequence_on_page >= 1", name="sequence_on_page_positive"),
    )

    passage_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("passages.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    page_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("pages.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    edition_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("editions.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    volume_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("volumes.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    page_order: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    sequence_on_page: Mapped[int] = mapped_column(Integer, nullable=False, default=1)

    passage: Mapped["Passage"] = relationship(back_populates="page_links")
    page: Mapped["Page"] = relationship(
        back_populates="passage_links",
        foreign_keys=[page_id],
    )
    anchors: Mapped[list["PageAnchor"]] = relationship(
        back_populates="passage_page",
        foreign_keys="PageAnchor.passage_page_id",
        passive_deletes=True,
    )


class PageAnchor(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Visual highlight coordinates bound strictly to a verified passage-page link."""

    __tablename__ = "page_anchors"
    __table_args__ = (
        ForeignKeyConstraint(
            ["passage_page_id", "page_id", "passage_id"],
            ["passage_pages.id", "passage_pages.page_id", "passage_pages.passage_id"],
            name="fk_page_anchors_matches_passage_page",
            ondelete="CASCADE",
        ),
        CheckConstraint(
            f"coordinate_system IN ({sql_enum_values(CoordinateSystem)})",
            name="coordinate_system_valid",
        ),
        CheckConstraint(
            f"verification_status IN ({sql_enum_values(VerificationStatus)})",
            name="verification_status_valid",
        ),
        CheckConstraint("x >= 0 AND y >= 0 AND width > 0 AND height > 0", name="box_positive"),
        CheckConstraint(
            "coordinate_system != 'normalized_0_1' OR "
            "(x <= 1.0 AND y <= 1.0 AND width <= 1.0 AND height <= 1.0 "
            "AND (x + width) <= 1.0 AND (y + height) <= 1.0)",
            name="normalized_bounds_valid",
        ),
    )

    passage_page_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("passage_pages.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    page_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("pages.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    passage_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("passages.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    coordinate_system: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        default=CoordinateSystem.NORMALIZED_0_1.value,
    )
    x: Mapped[float] = mapped_column(Float, nullable=False)
    y: Mapped[float] = mapped_column(Float, nullable=False)
    width: Mapped[float] = mapped_column(Float, nullable=False)
    height: Mapped[float] = mapped_column(Float, nullable=False)
    polygon_coordinates: Mapped[list[list[float]] | None] = mapped_column(JSON, nullable=True)
    verification_status: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        default=VerificationStatus.PENDING.value,
        index=True,
    )

    passage_page: Mapped["PassagePage"] = relationship(
        back_populates="anchors",
        foreign_keys=[passage_page_id],
    )
    page: Mapped["Page"] = relationship(
        back_populates="anchors",
        foreign_keys=[page_id],
    )
    passage: Mapped["Passage"] = relationship(
        back_populates="anchors",
        foreign_keys=[passage_id],
    )


class PassageRelation(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Explicit graph relation between two passages (sequence, commentary, cross-ref)."""

    __tablename__ = "passage_relations"
    __table_args__ = (
        UniqueConstraint(
            "from_passage_id",
            "to_passage_id",
            "relation_type",
            name="uq_passage_relations_pair_type",
        ),
        CheckConstraint(
            f"relation_type IN ({sql_enum_values(PassageRelationType)})",
            name="relation_type_valid",
        ),
        CheckConstraint("from_passage_id != to_passage_id", name="no_self_relation"),
    )

    from_passage_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("passages.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    to_passage_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("passages.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    relation_type: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
