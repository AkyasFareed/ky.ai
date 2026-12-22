"""Health and database readiness endpoints."""

from datetime import UTC, datetime
from typing import Annotated

from fastapi import APIRouter, Depends

from app.core.config import SUPPORTED_MADHHABS, Settings, get_settings
from app.core.exceptions import DatabaseUnavailableError
from app.db.session import check_database_health
from app.schemas.health import DatabaseHealthResponse, HealthResponse

router = APIRouter()


@router.get("/health", response_model=HealthResponse, summary="Application liveness check")
def health_check(settings: Annotated[Settings, Depends(get_settings)]) -> HealthResponse:
    """Return service metadata and liveness status."""
    return HealthResponse(
        status="ok",
        service=settings.APP_NAME,
        version=settings.APP_VERSION,
        environment=settings.APP_ENV,
        default_madhhab=settings.DEFAULT_MADHHAB,
        supported_madhhabs=list(SUPPORTED_MADHHABS),
        timestamp=datetime.now(UTC),
    )


@router.get(
    "/health/db",
    response_model=DatabaseHealthResponse,
    summary="Database connectivity and pgvector readiness check",
)
def database_health_check() -> DatabaseHealthResponse:
    """Verify PostgreSQL connectivity and pgvector extension status."""
    result = check_database_health()
    if not result.connected:
        raise DatabaseUnavailableError()

    return DatabaseHealthResponse(
        status="ok",
        database="connected",
        dialect=result.dialect,
        pgvector_enabled=result.pgvector_enabled,
        latency_ms=result.latency_ms,
        timestamp=datetime.now(UTC),
    )
