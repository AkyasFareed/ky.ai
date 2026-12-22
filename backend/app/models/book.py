"""Book metadata ORM models: books, editions, volumes, and chapters."""

import uuid

from sqlalchemy import (
    CheckConstraint,
    ForeignKey,
    ForeignKeyConstraint,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy.types import Uuid

from app.db.base import Base, TimestampMixin, UUIDPrimaryKeyMixin
from app.models.enums import LicenseStatus, Madhhab, VerificationStatus, sql_enum_values


class Book(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Canonical bibliographic work (independent of specific printed editions)."""

    __tablename__ = "books"
    __table_args__ = (
        CheckConstraint(
            f"madhhab IS NULL OR madhhab IN ({sql_enum_values(Madhhab)})",
            name="madhhab_valid",
        ),
        CheckConstraint(
            f"verification_status IN ({sql_enum_values(VerificationStatus)})",
            name="verification_status_valid",
        ),
    )

    source_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("sources.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    title_arabic: Mapped[str] = mapped_column(String(500), nullable=False, index=True)
    title_latin: Mapped[str] = mapped_column(String(500), nullable=False, index=True)
    author_arabic: Mapped[str | None] = mapped_column(String(255), nullable=True)
    author_latin: Mapped[str] = mapped_column(String(255), nullable=False, index=True)
    madhhab: Mapped[str | None] = mapped_column(String(32), nullable=True, index=True)
    original_language: Mapped[str] = mapped_column(String(16), nullable=False, default="ar")
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    verification_status: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        default=VerificationStatus.PENDING.value,
        index=True,
    )

    editions: Mapped[list["Edition"]] = relationship(
        back_populates="book",
        passive_deletes=True,
    )


class Edition(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Specific published edition of a book; pagination is edition-scoped."""

    __tablename__ = "editions"
    __table_args__ = (
        UniqueConstraint("book_id", "edition_identifier", name="uq_editions_book_identifier"),
        UniqueConstraint("edition_fingerprint", name="uq_editions_edition_fingerprint"),
        CheckConstraint(
            "publication_year IS NULL OR (publication_year >= 1 AND publication_year <= 3000)",
            name="publication_year_range",
        ),
        CheckConstraint("total_volumes >= 1", name="total_volumes_positive"),
        CheckConstraint(
            f"license_status IN ({sql_enum_values(LicenseStatus)})",
            name="license_status_valid",
        ),
        CheckConstraint(
            f"verification_status IN ({sql_enum_values(VerificationStatus)})",
            name="verification_status_valid",
        ),
    )

    book_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("books.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    document_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("documents.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    edition_identifier: Mapped[str] = mapped_column(String(128), nullable=False)
    edition_fingerprint: Mapped[str] = mapped_column(String(128), nullable=False, index=True)
    publisher: Mapped[str] = mapped_column(String(255), nullable=False)
    publication_year: Mapped[int | None] = mapped_column(Integer, nullable=True)
    publication_place: Mapped[str | None] = mapped_column(String(255), nullable=True)
    editor_or_muhaqqiq: Mapped[str | None] = mapped_column(String(255), nullable=True)
    isbn: Mapped[str | None] = mapped_column(String(32), nullable=True)
    total_volumes: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    license_status: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        default=LicenseStatus.PENDING.value,
        index=True,
    )
    verification_status: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        default=VerificationStatus.PENDING.value,
        index=True,
    )

    book: Mapped["Book"] = relationship(back_populates="editions")
    volumes: Mapped[list["Volume"]] = relationship(
        back_populates="edition",
        passive_deletes=True,
    )


class Volume(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Physical or logical volume within a specific book edition."""

    __tablename__ = "volumes"
    __table_args__ = (
        UniqueConstraint("edition_id", "volume_number", name="uq_volumes_edition_number"),
        UniqueConstraint("id", "edition_id", name="uq_volumes_id_edition"),
        CheckConstraint("volume_number >= 1", name="volume_number_positive"),
        CheckConstraint("page_count IS NULL OR page_count >= 1", name="page_count_positive"),
    )

    edition_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("editions.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    volume_number: Mapped[int] = mapped_column(Integer, nullable=False)
    title_arabic: Mapped[str | None] = mapped_column(String(500), nullable=True)
    title_latin: Mapped[str | None] = mapped_column(String(500), nullable=True)
    page_count: Mapped[int | None] = mapped_column(Integer, nullable=True)

    edition: Mapped["Edition"] = relationship(back_populates="volumes")


class Chapter(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Hierarchical chapter or section (kitab/bab/fasl) within an edition."""

    __tablename__ = "chapters"
    __table_args__ = (
        ForeignKeyConstraint(
            ["volume_id", "edition_id"],
            ["volumes.id", "volumes.edition_id"],
            name="fk_chapters_volume_matches_edition",
            ondelete="RESTRICT",
        ),
        CheckConstraint("chapter_order >= 1", name="chapter_order_positive"),
        CheckConstraint("depth >= 0", name="depth_non_negative"),
        CheckConstraint(
            "start_page_number IS NULL OR start_page_number >= 1",
            name="start_page_positive",
        ),
        CheckConstraint(
            "end_page_number IS NULL OR end_page_number >= 1",
            name="end_page_positive",
        ),
        CheckConstraint(
            "start_page_number IS NULL OR end_page_number IS NULL OR end_page_number >= start_page_number",
            name="page_range_valid",
        ),
        CheckConstraint(
            "parent_chapter_id IS NULL OR parent_chapter_id != id",
            name="no_self_parent",
        ),
    )

    edition_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("editions.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    volume_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("volumes.id", ondelete="RESTRICT"),
        nullable=True,
        index=True,
    )
    parent_chapter_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("chapters.id", ondelete="RESTRICT"),
        nullable=True,
        index=True,
    )
    chapter_order: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    depth: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    title_arabic: Mapped[str] = mapped_column(String(500), nullable=False)
    title_latin: Mapped[str | None] = mapped_column(String(500), nullable=True)
    start_page_number: Mapped[int | None] = mapped_column(Integer, nullable=True)
    end_page_number: Mapped[int | None] = mapped_column(Integer, nullable=True)
