"""Administrative registry read endpoints (protected by admin access gate)."""

import uuid
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.metrics import metrics_registry
from app.core.security import ActorContext, require_admin_write_access, require_roles
from app.db.session import get_db
from app.models.book import Book
from app.models.enums import (
    LicenseStatus,
    Madhhab,
    SourceType,
    StagingStatus,
    UserRole,
    VerificationStatus,
)
from app.models.ingestion import IngestionStagingRecord
from app.models.knowledge import Passage
from app.models.retrieval import PassageEmbedding
from app.models.source import Source
from app.models.system import AuditEvent
from app.retrieval.eligibility import apply_public_passage_eligibility
from app.schemas.book import BookListResponse, BookRead
from app.schemas.source import SourceListResponse, SourceRead
from app.services.book_service import BookService
from app.services.source_service import SourceService

router = APIRouter(prefix="/admin")


@router.get(
    "/sources",
    response_model=SourceListResponse,
    summary="List all registered sources including pending/rejected (admin protected)",
)
def admin_list_sources(
    db: Annotated[Session, Depends(get_db)],
    _actor: Annotated[ActorContext, Depends(require_admin_write_access)],
    source_type: SourceType | None = None,
    license_status: LicenseStatus | None = None,
    verification_status: VerificationStatus | None = None,
    madhhab: Madhhab | None = None,
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
) -> SourceListResponse:
    service = SourceService(db)
    items, total = service.list_sources(
        source_type=source_type,
        license_status=license_status,
        verification_status=verification_status,
        madhhab=madhhab,
        limit=limit,
        offset=offset,
    )
    return SourceListResponse(
        items=[SourceRead.model_validate(item) for item in items],
        total=total,
        limit=limit,
        offset=offset,
    )


@router.get(
    "/sources/{source_id}",
    response_model=SourceRead,
    summary="Get full administrative source record by ID (admin protected)",
)
def admin_get_source(
    source_id: uuid.UUID,
    db: Annotated[Session, Depends(get_db)],
    _actor: Annotated[ActorContext, Depends(require_admin_write_access)],
) -> SourceRead:
    service = SourceService(db)
    return SourceRead.model_validate(service.get_source(source_id))


@router.get(
    "/books",
    response_model=BookListResponse,
    summary="List all registered books including pending/rejected (admin protected)",
)
def admin_list_books(
    db: Annotated[Session, Depends(get_db)],
    _actor: Annotated[ActorContext, Depends(require_admin_write_access)],
    source_id: uuid.UUID | None = None,
    madhhab: Madhhab | None = None,
    verification_status: VerificationStatus | None = None,
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
) -> BookListResponse:
    service = BookService(db)
    items, total = service.list_books(
        source_id=source_id,
        madhhab=madhhab,
        verification_status=verification_status,
        limit=limit,
        offset=offset,
    )
    return BookListResponse(
        items=[BookRead.model_validate(item) for item in items],
        total=total,
        limit=limit,
        offset=offset,
    )


@router.get(
    "/books/{book_id}",
    response_model=BookRead,
    summary="Get full administrative book metadata by ID (admin protected)",
)
def admin_get_book(
    book_id: uuid.UUID,
    db: Annotated[Session, Depends(get_db)],
    _actor: Annotated[ActorContext, Depends(require_admin_write_access)],
) -> BookRead:
    service = BookService(db)
    return BookRead.model_validate(service.get_book(book_id))


@router.get(
    "/metrics",
    summary="Get in-process operational request, error, and latency metrics (admin RBAC)",
)
def admin_get_metrics(
    _actor: Annotated[ActorContext, Depends(require_roles(UserRole.ADMIN))],
) -> dict[str, Any]:
    return metrics_registry.snapshot()


@router.get(
    "/stats",
    summary="Get real database knowledge base, staging queue, and audit counts (RBAC)",
)
def admin_get_stats(
    db: Annotated[Session, Depends(get_db)],
    _actor: Annotated[
        ActorContext,
        Depends(require_roles(UserRole.ADMIN, UserRole.CURATOR, UserRole.SCHOLAR_REVIEWER)),
    ],
) -> dict[str, Any]:
    sources_total = int(db.scalar(select(func.count(Source.id))) or 0)
    sources_public_eligible = int(
        db.scalar(
            select(func.count(Source.id)).where(
                Source.license_status == LicenseStatus.APPROVED.value,
                Source.verification_status == VerificationStatus.VERIFIED.value,
            )
        )
        or 0
    )
    books_total = int(db.scalar(select(func.count(Book.id))) or 0)
    passages_total = int(db.scalar(select(func.count(Passage.id))) or 0)
    passages_public_eligible = int(
        db.scalar(apply_public_passage_eligibility(select(func.count(Passage.id)))) or 0
    )
    embeddings_total = int(db.scalar(select(func.count(PassageEmbedding.id))) or 0)
    audit_events_total = int(db.scalar(select(func.count(AuditEvent.id))) or 0)

    staging_counts: dict[str, int] = {status_val.value: 0 for status_val in StagingStatus}
    grouped = db.execute(
        select(
            IngestionStagingRecord.staging_status,
            func.count(IngestionStagingRecord.id),
        ).group_by(IngestionStagingRecord.staging_status)
    ).all()
    for st_status, cnt in grouped:
        if st_status in staging_counts:
            staging_counts[st_status] = int(cnt)

    return {
        "sources_total": sources_total,
        "sources_public_eligible": sources_public_eligible,
        "books_total": books_total,
        "passages_total": passages_total,
        "passages_public_eligible": passages_public_eligible,
        "embeddings_total": embeddings_total,
        "staging_by_status": staging_counts,
        "audit_events_total": audit_events_total,
    }
