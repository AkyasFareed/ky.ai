"""Book metadata REST API endpoints (public read + admin write)."""

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from app.core.security import ActorContext, require_admin_write_access
from app.db.session import get_db
from app.models.enums import Madhhab
from app.schemas.book import BookCreate, BookPublicListResponse, BookPublicRead, BookRead
from app.services.book_service import BookService

router = APIRouter(prefix="/books")


@router.get(
    "",
    response_model=BookPublicListResponse,
    summary="List publicly verified books from approved sources",
)
def list_public_books(
    db: Annotated[Session, Depends(get_db)],
    source_id: uuid.UUID | None = None,
    madhhab: Madhhab | None = None,
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
) -> BookPublicListResponse:
    service = BookService(db)
    items, total = service.list_public_books(
        source_id=source_id,
        madhhab=madhhab,
        limit=limit,
        offset=offset,
    )
    return BookPublicListResponse(
        items=[BookPublicRead.model_validate(item) for item in items],
        total=total,
        limit=limit,
        offset=offset,
    )


@router.post(
    "",
    response_model=BookRead,
    status_code=status.HTTP_201_CREATED,
    summary="Register a canonical book (admin/dev write protected)",
)
def create_book(
    payload: BookCreate,
    db: Annotated[Session, Depends(get_db)],
    actor: Annotated[ActorContext, Depends(require_admin_write_access)],
) -> BookRead:
    service = BookService(db)
    book = service.create_book(payload, actor)
    return BookRead.model_validate(book)


@router.get(
    "/{book_id}",
    response_model=BookPublicRead,
    summary="Get publicly verified book metadata by ID",
)
def get_public_book(
    book_id: uuid.UUID,
    db: Annotated[Session, Depends(get_db)],
) -> BookPublicRead:
    service = BookService(db)
    return BookPublicRead.model_validate(service.get_public_book(book_id))
