"""Read-only public Living References REST API endpoints."""

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.schemas.reference import (
    LivingReferenceResponse,
    PublicPageDetailResponse,
    ReferenceContextResponse,
    ReferencePagesResponse,
)
from app.services.reference_service import ReferenceService

router = APIRouter(prefix="/references")


@router.get(
    "/pages/{page_id}",
    response_model=PublicPageDetailResponse,
    summary="Get a publicly licensed scanned page with its verified passages and anchors",
)
def get_public_page(
    page_id: uuid.UUID,
    db: Annotated[Session, Depends(get_db)],
) -> PublicPageDetailResponse:
    service = ReferenceService(db)
    return service.get_page_detail(page_id)


@router.get(
    "/{passage_id}",
    response_model=LivingReferenceResponse,
    summary="Get complete Living Reference view for a verified passage",
)
def get_living_reference(
    passage_id: uuid.UUID,
    db: Annotated[Session, Depends(get_db)],
) -> LivingReferenceResponse:
    service = ReferenceService(db)
    return service.get_reference(passage_id)


@router.get(
    "/{passage_id}/pages",
    response_model=ReferencePagesResponse,
    summary="Get ordered scanned pages and verified highlight anchors for a passage",
)
def get_reference_pages(
    passage_id: uuid.UUID,
    db: Annotated[Session, Depends(get_db)],
) -> ReferencePagesResponse:
    service = ReferenceService(db)
    return service.get_reference_pages(passage_id)


@router.get(
    "/{passage_id}/context",
    response_model=ReferenceContextResponse,
    summary="Get surrounding verified context before and after a cited passage",
)
def get_reference_context(
    passage_id: uuid.UUID,
    db: Annotated[Session, Depends(get_db)],
    limit: int = Query(default=2, ge=1, le=5),
) -> ReferenceContextResponse:
    service = ReferenceService(db)
    return service.get_reference_context(passage_id, limit=limit)
