"""Admin + cron endpoints for the autonomous knowledge acquisition pipeline."""

import hmac
import uuid
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, Header, HTTPException, Query, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.acquisition.config import AcquisitionSettings, get_acquisition_settings
from app.acquisition.service import SYSTEM_ACTOR, AcquisitionService
from app.core.security import ActorContext, require_roles
from app.db.session import get_db
from app.models.enums import UserRole

router = APIRouter(prefix="/admin/acquisition")
cron_router = APIRouter()

_ADMIN_OR_CURATOR = require_roles(UserRole.ADMIN, UserRole.CURATOR)
_ADMIN_ONLY = require_roles(UserRole.ADMIN)


class PauseRequest(BaseModel):
    reason: str = Field(..., min_length=1, max_length=1000)


class ResumeRequest(BaseModel):
    pass


class RunRequest(BaseModel):
    max_jobs: int = Field(default=20, ge=1, le=100)


class LicenseDecisionRequest(BaseModel):
    decision: Literal["approved", "restricted", "rejected"]
    evidence: str = Field(..., min_length=10, max_length=4000)


def get_acquisition_connectors() -> dict[str, Any]:
    """Connector overrides (tests inject fakes); empty = registry defaults."""
    return {}


def get_acquisition_embedding_provider() -> Any | None:
    from app.retrieval.embeddings import GeminiEmbeddingProvider

    provider = GeminiEmbeddingProvider()
    return provider if provider.is_configured() else None


def _service(
    db: Session,
    settings: AcquisitionSettings,
    connectors: dict[str, Any] | None = None,
    provider: Any | None = None,
) -> AcquisitionService:
    return AcquisitionService(db, settings=settings, connectors=connectors, embedding_provider=provider)


Db = Annotated[Session, Depends(get_db)]
Settings_ = Annotated[AcquisitionSettings, Depends(get_acquisition_settings)]


@router.get("/status", summary="Acquisition status, counts and budgets")
def acquisition_status(db: Db, settings: Settings_,
                       _actor: Annotated[ActorContext, Depends(_ADMIN_OR_CURATOR)]) -> dict[str, Any]:
    return _service(db, settings).status()


@router.post("/pause", summary="Emergency stop: pause all acquisition (admin)")
def acquisition_pause(payload: PauseRequest, db: Db, settings: Settings_,
                      actor: Annotated[ActorContext, Depends(_ADMIN_ONLY)]) -> dict[str, Any]:
    return _service(db, settings).pause(payload.reason, actor)


@router.post("/resume", summary="Resume acquisition (admin)")
def acquisition_resume(db: Db, settings: Settings_,
                       actor: Annotated[ActorContext, Depends(_ADMIN_ONLY)],
                       payload: ResumeRequest | None = None) -> dict[str, Any]:
    return _service(db, settings).resume(actor)


@router.post("/run", summary="Run one bounded acquisition batch now")
async def acquisition_run(
    db: Db,
    settings: Settings_,
    actor: Annotated[ActorContext, Depends(_ADMIN_OR_CURATOR)],
    connectors: Annotated[dict[str, Any], Depends(get_acquisition_connectors)],
    provider: Annotated[Any, Depends(get_acquisition_embedding_provider)],
    payload: RunRequest | None = None,
) -> dict[str, Any]:
    max_jobs = (payload or RunRequest()).max_jobs
    result = await _service(db, settings, connectors, provider).run(max_jobs=max_jobs, actor=actor, trigger="admin")
    return result.as_dict()


@router.get("/coverage", summary="Knowledge coverage per subject")
def acquisition_coverage(db: Db, settings: Settings_,
                         _actor: Annotated[ActorContext, Depends(_ADMIN_OR_CURATOR)]) -> dict[str, Any]:
    return _service(db, settings).coverage()


@router.get("/jobs", summary="List acquisition jobs")
def acquisition_jobs(
    db: Db,
    settings: Settings_,
    _actor: Annotated[ActorContext, Depends(_ADMIN_OR_CURATOR)],
    status_: Annotated[str | None, Query(alias="status")] = None,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> dict[str, Any]:
    return _service(db, settings).list_jobs(status=status_ or None, limit=limit, offset=offset)


@router.get("/quarantine", summary="Records that failed automated checks, with reasons")
def acquisition_quarantine(
    db: Db,
    settings: Settings_,
    _actor: Annotated[ActorContext, Depends(_ADMIN_OR_CURATOR)],
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> dict[str, Any]:
    return _service(db, settings).list_quarantine(limit=limit, offset=offset)


@router.get("/books", summary="Discovered books and their licence status")
def acquisition_books(
    db: Db,
    settings: Settings_,
    _actor: Annotated[ActorContext, Depends(_ADMIN_OR_CURATOR)],
    license_status: Annotated[Literal["pending", "approved", "restricted", "rejected"] | None, Query()] = None,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> dict[str, Any]:
    return _service(db, settings).list_books(license_status=license_status, limit=limit, offset=offset)


@router.post("/books/{book_id}/license", summary="Approve/restrict/reject a whole book's licence (admin)")
def acquisition_book_license(
    book_id: uuid.UUID,
    payload: LicenseDecisionRequest,
    db: Db,
    settings: Settings_,
    actor: Annotated[ActorContext, Depends(_ADMIN_ONLY)],
) -> dict[str, Any]:
    return _service(db, settings).decide_book_license(book_id, payload.decision, payload.evidence, actor)


@cron_router.get("/cron/acquisition", summary="Scheduled acquisition run (Vercel Cron / GitHub Actions)")
async def acquisition_cron(
    db: Db,
    settings: Settings_,
    connectors: Annotated[dict[str, Any], Depends(get_acquisition_connectors)],
    provider: Annotated[Any, Depends(get_acquisition_embedding_provider)],
    authorization: Annotated[str | None, Header()] = None,
) -> dict[str, Any]:
    secret = settings.ACQUISITION_CRON_SECRET.get_secret_value() if settings.ACQUISITION_CRON_SECRET else ""
    if not secret.strip():
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, "ACQUISITION_CRON_SECRET belum diatur.")
    expected = f"Bearer {secret}"
    if not authorization or not hmac.compare_digest(authorization.encode(), expected.encode()):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Token cron tidak valid.")
    result = await _service(db, settings, connectors, provider).run(actor=SYSTEM_ACTOR, trigger="cron")
    return result.as_dict()
