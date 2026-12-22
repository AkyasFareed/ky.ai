"""Administrative endpoints for Shamela MCP, staging, curation, and controlled import.

All endpoints in this router require explicit admin authentication and are
strictly separated from public read endpoints.
"""

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.logging import request_id_ctx
from app.core.security import ActorContext, require_admin_write_access, require_roles
from app.db.session import get_db
from app.integrations.shamela.client import ShamelaMCPClient
from app.integrations.shamela.schemas import ShamelaConnectionStatus
from app.integrations.shamela.tools import ShamelaToolsService
from app.models.enums import LicenseStatus, SourceType, StagingStatus, UserRole
from app.models.knowledge import Passage
from app.models.system import AuditEvent
from app.retrieval.eligibility import apply_public_passage_eligibility
from app.retrieval.embeddings import (
    EmbeddingError,
    EmbeddingPipelineService,
    EmbeddingProvider,
    GeminiEmbeddingProvider,
)
from app.schemas.ingestion import (
    AuditEventRead,
    EmbeddingSyncRequest,
    EmbeddingSyncResponse,
    ImportResultResponse,
    ShamelaOpenPageRequest,
    ShamelaSearchRequest,
    ShamelaSearchResponse,
    ShamelaToolsResponse,
    StagingAuditHistoryResponse,
    StagingDecisionRequest,
    StagingRecordCreate,
    StagingRecordListResponse,
    StagingRecordRead,
    StagingValidationUpdate,
)
from app.services.curation_service import CurationService
from app.services.importer_service import KnowledgeImporterService

router = APIRouter(prefix="/admin/ingestion")


def get_shamela_client() -> ShamelaMCPClient:
    """FastAPI dependency returning a configured Shamela MCP client."""
    return ShamelaMCPClient()


def get_embedding_provider() -> EmbeddingProvider:
    """FastAPI dependency returning the active semantic embedding provider."""
    return GeminiEmbeddingProvider()


@router.get(
    "/shamela/status",
    response_model=ShamelaConnectionStatus,
    summary="Check Shamela MCP server connectivity (admin protected)",
)
async def shamela_status(
    _actor: Annotated[ActorContext, Depends(require_admin_write_access)],
    client: Annotated[ShamelaMCPClient, Depends(get_shamela_client)],
) -> ShamelaConnectionStatus:
    return await client.check_connection()


@router.get(
    "/shamela/tools",
    response_model=ShamelaToolsResponse,
    summary="Discover available Shamela MCP tools dynamically (admin protected)",
)
async def shamela_tools(
    _actor: Annotated[ActorContext, Depends(require_admin_write_access)],
    client: Annotated[ShamelaMCPClient, Depends(get_shamela_client)],
) -> ShamelaToolsResponse:
    tools = await client.list_tools()
    return ShamelaToolsResponse(endpoint=client.config.endpoint_url, tools=tools)


@router.post(
    "/shamela/search",
    response_model=ShamelaSearchResponse,
    summary="Read-only Shamela MCP book search with optional staging (admin protected)",
)
async def shamela_search(
    payload: ShamelaSearchRequest,
    db: Annotated[Session, Depends(get_db)],
    actor: Annotated[ActorContext, Depends(require_admin_write_access)],
    client: Annotated[ShamelaMCPClient, Depends(get_shamela_client)],
) -> ShamelaSearchResponse:
    tools_service = ShamelaToolsService(client=client)
    discovered_tool, records = await tools_service.search_books(
        keywords=payload.keywords,
        book_queries=payload.book_queries,
        author_queries=payload.author_queries,
        difficulty=payload.difficulty,
        field=payload.field,
        include_raw_payload=payload.store_raw_payload,
    )

    staged_new = 0
    staged_dup = 0
    staged_ids: list[uuid.UUID] = []
    if payload.stage_results and records:
        curation = CurationService(db)
        staged_records, staged_new, staged_dup = curation.stage_shamela_records(
            records,
            actor,
            store_raw_payload=payload.store_raw_payload,
        )
        staged_ids = [rec.id for rec in staged_records]

    return ShamelaSearchResponse(
        discovered_tool=discovered_tool,
        results_count=len(records),
        staged_new_count=staged_new,
        staged_duplicate_count=staged_dup,
        records=records,
        staged_record_ids=staged_ids,
    )


@router.post(
    "/shamela/open",
    response_model=ShamelaSearchResponse,
    summary="Read-only Shamela MCP page reader with optional staging (admin protected)",
)
async def shamela_open_page(
    payload: ShamelaOpenPageRequest,
    db: Annotated[Session, Depends(get_db)],
    actor: Annotated[ActorContext, Depends(require_admin_write_access)],
    client: Annotated[ShamelaMCPClient, Depends(get_shamela_client)],
) -> ShamelaSearchResponse:
    tools_service = ShamelaToolsService(client=client)
    discovered_tool, records = await tools_service.read_page(
        book_id=payload.book_id,
        page_id=payload.page_id,
        field=payload.field,
        include_raw_payload=payload.store_raw_payload,
    )

    staged_new = 0
    staged_dup = 0
    staged_ids: list[uuid.UUID] = []
    if payload.stage_results and records:
        curation = CurationService(db)
        staged_records, staged_new, staged_dup = curation.stage_shamela_records(
            records,
            actor,
            store_raw_payload=payload.store_raw_payload,
        )
        staged_ids = [rec.id for rec in staged_records]

    return ShamelaSearchResponse(
        discovered_tool=discovered_tool,
        results_count=len(records),
        staged_new_count=staged_new,
        staged_duplicate_count=staged_dup,
        records=records,
        staged_record_ids=staged_ids,
    )


@router.post(
    "/embeddings/sync",
    response_model=EmbeddingSyncResponse,
    summary="Generate or refresh pgvector embeddings for verified public passages (admin/curator)",
)
def sync_passage_embeddings(
    payload: EmbeddingSyncRequest,
    db: Annotated[Session, Depends(get_db)],
    actor: Annotated[ActorContext, Depends(require_roles(UserRole.ADMIN, UserRole.CURATOR))],
    provider: Annotated[EmbeddingProvider, Depends(get_embedding_provider)],
) -> EmbeddingSyncResponse:
    stmt = apply_public_passage_eligibility(select(Passage))
    if payload.passage_ids is not None:
        if not payload.passage_ids:
            spec = provider.spec
            return EmbeddingSyncResponse(
                model_name=spec.model_name,
                model_version=spec.model_version,
                dimensions=spec.dimensions,
                updated_count=0,
                skipped_count=0,
                failed_count=0,
            )
        stmt = stmt.where(Passage.id.in_(payload.passage_ids))
    stmt = stmt.order_by(Passage.created_at.desc()).limit(payload.limit)
    passages = list(db.scalars(stmt).all())

    pipeline = EmbeddingPipelineService(db, provider)
    updated_count = 0
    skipped_count = 0
    failed_count = 0

    for passage in passages:
        try:
            _row, changed = pipeline.upsert_passage_embedding(passage, force=payload.force)
            if changed:
                updated_count += 1
            else:
                skipped_count += 1
        except EmbeddingError:
            failed_count += 1

    spec = provider.spec
    db.add(
        AuditEvent(
            event_type="ingestion.embeddings_synced",
            actor_type=actor.actor_type,
            actor_id=actor.actor_id,
            resource_type="passage_embedding",
            request_id=request_id_ctx.get(),
            payload={
                "model_name": spec.model_name,
                "model_version": spec.model_version,
                "dimensions": spec.dimensions,
                "updated_count": updated_count,
                "skipped_count": skipped_count,
                "failed_count": failed_count,
            },
        )
    )
    db.commit()

    return EmbeddingSyncResponse(
        model_name=spec.model_name,
        model_version=spec.model_version,
        dimensions=spec.dimensions,
        updated_count=updated_count,
        skipped_count=skipped_count,
        failed_count=failed_count,
    )


@router.get(
    "/staging",
    response_model=StagingRecordListResponse,
    summary="List ingestion staging records (admin protected)",
)
def list_staging_records(
    db: Annotated[Session, Depends(get_db)],
    _actor: Annotated[ActorContext, Depends(require_admin_write_access)],
    provider: str | None = None,
    source_type: SourceType | None = None,
    staging_status: StagingStatus | None = None,
    license_status: LicenseStatus | None = None,
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
) -> StagingRecordListResponse:
    curation = CurationService(db)
    items, total = curation.list_records(
        provider=provider,
        source_type=source_type,
        staging_status=staging_status,
        license_status=license_status,
        limit=limit,
        offset=offset,
    )
    return StagingRecordListResponse(
        items=[StagingRecordRead.model_validate(item) for item in items],
        total=total,
        limit=limit,
        offset=offset,
    )


@router.post(
    "/staging",
    response_model=StagingRecordRead,
    status_code=status.HTTP_201_CREATED,
    summary="Create an ingestion staging record manually (admin protected)",
)
def create_staging_record(
    payload: StagingRecordCreate,
    db: Annotated[Session, Depends(get_db)],
    actor: Annotated[ActorContext, Depends(require_admin_write_access)],
) -> StagingRecordRead:
    curation = CurationService(db)
    record, _is_dup = curation.create_staging_record(payload, actor)
    return StagingRecordRead.model_validate(record)


@router.get(
    "/staging/{record_id}",
    response_model=StagingRecordRead,
    summary="Get ingestion staging record detail (admin protected)",
)
def get_staging_record(
    record_id: uuid.UUID,
    db: Annotated[Session, Depends(get_db)],
    _actor: Annotated[ActorContext, Depends(require_admin_write_access)],
) -> StagingRecordRead:
    curation = CurationService(db)
    return StagingRecordRead.model_validate(curation.get_record(record_id))


@router.patch(
    "/staging/{record_id}/validation",
    response_model=StagingRecordRead,
    summary="Update granular verification flags, licensing, and metadata (admin protected)",
)
def update_staging_validation(
    record_id: uuid.UUID,
    payload: StagingValidationUpdate,
    db: Annotated[Session, Depends(get_db)],
    actor: Annotated[ActorContext, Depends(require_admin_write_access)],
) -> StagingRecordRead:
    curation = CurationService(db)
    updated = curation.update_validation(record_id, payload, actor)
    return StagingRecordRead.model_validate(updated)


@router.post(
    "/staging/{record_id}/decision",
    response_model=StagingRecordRead,
    summary="Approve, reject, or request correction on a staging record (admin protected)",
)
def decide_staging_record(
    record_id: uuid.UUID,
    payload: StagingDecisionRequest,
    db: Annotated[Session, Depends(get_db)],
    actor: Annotated[ActorContext, Depends(require_admin_write_access)],
) -> StagingRecordRead:
    curation = CurationService(db)
    decided = curation.apply_decision(record_id, payload, actor)
    return StagingRecordRead.model_validate(decided)


@router.get(
    "/staging/{record_id}/audit",
    response_model=StagingAuditHistoryResponse,
    summary="Get chronological audit history for a staging record and imported passage",
)
def get_staging_audit_history(
    record_id: uuid.UUID,
    db: Annotated[Session, Depends(get_db)],
    _actor: Annotated[ActorContext, Depends(require_admin_write_access)],
) -> StagingAuditHistoryResponse:
    curation = CurationService(db)
    record, events = curation.get_audit_history(record_id)
    return StagingAuditHistoryResponse(
        staging_record_id=record.id,
        imported_passage_id=record.imported_passage_id,
        items=[AuditEventRead.model_validate(ev) for ev in events],
    )


@router.post(
    "/staging/{record_id}/import",
    response_model=ImportResultResponse,
    summary="Execute controlled transactional import into the knowledge base (admin protected)",
)
def import_staging_record(
    record_id: uuid.UUID,
    db: Annotated[Session, Depends(get_db)],
    actor: Annotated[ActorContext, Depends(require_admin_write_access)],
) -> ImportResultResponse:
    importer = KnowledgeImporterService(db)
    return importer.import_staging_record(record_id, actor)
