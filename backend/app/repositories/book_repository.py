"""Repository operations for the books table."""

import uuid

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.book import Book
from app.models.enums import LicenseStatus, Madhhab, VerificationStatus
from app.models.source import Source


class BookRepository:
    """Encapsulates SQLAlchemy persistence for Book records."""

    def __init__(self, db: Session) -> None:
        self._db = db

    def get_by_id(self, book_id: uuid.UUID) -> Book | None:
        return self._db.get(Book, book_id)

    def get_public_by_id(self, book_id: uuid.UUID) -> Book | None:
        stmt = (
            select(Book)
            .join(Source, Book.source_id == Source.id)
            .where(
                Book.id == book_id,
                Book.verification_status == VerificationStatus.VERIFIED.value,
                Source.license_status == LicenseStatus.APPROVED.value,
                Source.verification_status == VerificationStatus.VERIFIED.value,
            )
        )
        return self._db.scalar(stmt)

    def list_public_books(
        self,
        *,
        source_id: uuid.UUID | None = None,
        madhhab: Madhhab | None = None,
        limit: int = 50,
        offset: int = 0,
    ) -> tuple[list[Book], int]:
        filters = [
            Book.verification_status == VerificationStatus.VERIFIED.value,
            Source.license_status == LicenseStatus.APPROVED.value,
            Source.verification_status == VerificationStatus.VERIFIED.value,
        ]
        if source_id is not None:
            filters.append(Book.source_id == source_id)
        if madhhab is not None:
            filters.append(Book.madhhab == madhhab.value)

        total_stmt = (
            select(func.count())
            .select_from(Book)
            .join(Source, Book.source_id == Source.id)
            .where(*filters)
        )
        total = int(self._db.scalar(total_stmt) or 0)

        items_stmt = (
            select(Book)
            .join(Source, Book.source_id == Source.id)
            .where(*filters)
            .order_by(Book.created_at.desc(), Book.title_latin.asc())
            .limit(limit)
            .offset(offset)
        )
        items = list(self._db.scalars(items_stmt).all())
        return items, total

    def list_books(
        self,
        *,
        source_id: uuid.UUID | None = None,
        madhhab: Madhhab | None = None,
        verification_status: VerificationStatus | None = None,
        limit: int = 50,
        offset: int = 0,
    ) -> tuple[list[Book], int]:
        filters = []
        if source_id is not None:
            filters.append(Book.source_id == source_id)
        if madhhab is not None:
            filters.append(Book.madhhab == madhhab.value)
        if verification_status is not None:
            filters.append(Book.verification_status == verification_status.value)

        total_stmt = select(func.count()).select_from(Book).where(*filters)
        total = int(self._db.scalar(total_stmt) or 0)

        items_stmt = (
            select(Book)
            .where(*filters)
            .order_by(Book.created_at.desc(), Book.title_latin.asc())
            .limit(limit)
            .offset(offset)
        )
        items = list(self._db.scalars(items_stmt).all())
        return items, total

    def add(self, book: Book) -> Book:
        self._db.add(book)
        self._db.flush()
        return book
