"""Source registry REST API endpoints (public read + admin write)."""

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from app.core.security import ActorContext, require_admin_write_access
from app.db.session import get_db
from app.models.enums import Madhhab, SourceType
from app.schemas.source import (
    SourceCreate,
    SourcePublicListResponse,
    SourcePublicRead,
    SourceRead,
    SourceUpdate,
)
from app.services.source_service import SourceService

router = APIRouter(prefix="/sources")


@router.get(
    "",
    response_model=SourcePublicListResponse,
    summary="List publicly approved and verified knowledge sources",
)
def list_public_sources(
    db: Annotated[Session, Depends(get_db)],
    source_type: SourceType | None = None,
    madhhab: Madhhab | None = None,
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
) -> SourcePublicListResponse:
    service = SourceService(db)
    items, total = service.list_public_sources(
        source_type=source_type,
        madhhab=madhhab,
        limit=limit,
        offset=offset,
    )
    return SourcePublicListResponse(
        items=[SourcePublicRead.model_validate(item) for item in items],
        total=total,
        limit=limit,
        offset=offset,
    )


@router.post(
    "",
    response_model=SourceRead,
    status_code=status.HTTP_201_CREATED,
    summary="Register a new knowledge source (admin/dev write protected)",
)
def create_source(
    payload: SourceCreate,
    db: Annotated[Session, Depends(get_db)],
    actor: Annotated[ActorContext, Depends(require_admin_write_access)],
) -> SourceRead:
    service = SourceService(db)
    source = service.create_source(payload, actor)
    return SourceRead.model_validate(source)


@router.get(
    "/{source_id}",
    response_model=SourcePublicRead,
    summary="Get a publicly approved and verified source by ID",
)
def get_public_source(
    source_id: uuid.UUID,
    db: Annotated[Session, Depends(get_db)],
) -> SourcePublicRead:
    service = SourceService(db)
    return SourcePublicRead.model_validate(service.get_public_source(source_id))


@router.patch(
    "/{source_id}",
    response_model=SourceRead,
    summary="Update a registered source (admin/dev write protected)",
)
def update_source(
    source_id: uuid.UUID,
    payload: SourceUpdate,
    db: Annotated[Session, Depends(get_db)],
    actor: Annotated[ActorContext, Depends(require_admin_write_access)],
) -> SourceRead:
    service = SourceService(db)
    updated = service.update_source(source_id, payload, actor)
    return SourceRead.model_validate(updated)
