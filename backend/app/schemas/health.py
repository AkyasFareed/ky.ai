"""Schemas for application and database health endpoints."""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field


class HealthResponse(BaseModel):
    """Application liveness health response."""

    status: Literal["ok"] = "ok"
    service: str
    version: str
    environment: str
    default_madhhab: str
    supported_madhhabs: list[str]
    timestamp: datetime


class DatabaseHealthResponse(BaseModel):
    """Database readiness health response."""

    status: Literal["ok"] = "ok"
    database: Literal["connected"] = "connected"
    dialect: str
    pgvector_enabled: bool | None = Field(
        default=None,
        description="True if pgvector extension is installed on PostgreSQL; null for non-PostgreSQL test backends.",
    )
    latency_ms: float
    timestamp: datetime
