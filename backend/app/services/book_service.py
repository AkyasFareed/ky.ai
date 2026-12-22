"""Business logic for canonical book metadata management."""

import uuid

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.exceptions import ConflictError, NotFoundError
from app.core.logging import request_id_ctx
from app.core.security import ActorContext
from app.models.book import Book
from app.models.enums import LicenseStatus, Madhhab, VerificationStatus
from app.models.system import AuditEvent
from app.repositories.book_repository import BookRepository
from app.repositories.source_repository import SourceRepository
from app.schemas.book import BookCreate


class BookService:
    """Coordinates transactional book metadata operations and source validation."""

    def __init__(self, db: Session) -> None:
        self._db = db
        self._books = BookRepository(db)
        self._sources = SourceRepository(db)

    def list_books(
        self,
        *,
        source_id: uuid.UUID | None = None,
        madhhab: Madhhab | None = None,
        verification_status: VerificationStatus | None = None,
        limit: int = 50,
        offset: int = 0,
    ) -> tuple[list[Book], int]:
        return self._books.list_books(
            source_id=source_id,
            madhhab=madhhab,
            verification_status=verification_status,
            limit=limit,
            offset=offset,
        )

    def list_public_books(
        self,
        *,
        source_id: uuid.UUID | None = None,
        madhhab: Madhhab | None = None,
        limit: int = 50,
        offset: int = 0,
    ) -> tuple[list[Book], int]:
        return self._books.list_public_books(
            source_id=source_id,
            madhhab=madhhab,
            limit=limit,
            offset=offset,
        )

    def get_public_book(self, book_id: uuid.UUID) -> Book:
        book = self._books.get_public_by_id(book_id)
        if book is None:
            raise NotFoundError(f"Book '{book_id}' was not found.")
        return book

    def get_book(self, book_id: uuid.UUID) -> Book:
        book = self._books.get_by_id(book_id)
        if book is None:
            raise NotFoundError(f"Book '{book_id}' was not found.")
        return book

    def create_book(self, payload: BookCreate, actor: ActorContext) -> Book:
        source = self._sources.get_by_id(payload.source_id)
        if source is None:
            raise NotFoundError(f"Referenced source '{payload.source_id}' was not found.")
        if source.license_status == LicenseStatus.REJECTED.value:
            raise ConflictError(
                "Cannot register a book under a source whose license_status is 'rejected'."
            )

        book = Book(
            source_id=payload.source_id,
            title_arabic=payload.title_arabic,
            title_latin=payload.title_latin,
            author_arabic=payload.author_arabic,
            author_latin=payload.author_latin,
            madhhab=payload.madhhab.value if payload.madhhab else None,
            original_language=payload.original_language,
            description=payload.description,
            verification_status=payload.verification_status.value,
        )
        try:
            self._books.add(book)
            self._db.add(
                AuditEvent(
                    event_type="book.created",
                    actor_type=actor.actor_type,
                    actor_id=actor.actor_id,
                    resource_type="book",
                    resource_id=str(book.id),
                    request_id=request_id_ctx.get(),
                    payload={
                        "source_id": str(book.source_id),
                        "madhhab": book.madhhab,
                        "verification_status": book.verification_status,
                    },
                )
            )
            self._db.commit()
            self._db.refresh(book)
            return book
        except IntegrityError as exc:
            self._db.rollback()
            raise ConflictError("Book could not be created due to a constraint conflict.") from exc
