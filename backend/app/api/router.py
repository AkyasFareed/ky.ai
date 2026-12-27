"""Top-level API v1 router aggregation."""

from fastapi import APIRouter

from app.api.v1.acquisition import cron_router as acquisition_cron_router
from app.api.v1.acquisition import router as acquisition_router
from app.api.v1.admin import router as admin_router
from app.api.v1.answers import router as answers_router
from app.api.v1.auth import router as auth_router
from app.api.v1.books import router as books_router
from app.api.v1.health import router as health_router
from app.api.v1.ingestion import router as ingestion_router
from app.api.v1.llm_admin import router as llm_admin_router
from app.api.v1.references import router as references_router
from app.api.v1.retrieval import router as retrieval_router
from app.api.v1.sources import router as sources_router

api_v1_router = APIRouter()
api_v1_router.include_router(health_router, tags=["health"])
api_v1_router.include_router(sources_router, tags=["sources"])
api_v1_router.include_router(books_router, tags=["books"])
api_v1_router.include_router(references_router, tags=["references"])
api_v1_router.include_router(retrieval_router, tags=["retrieval"])
api_v1_router.include_router(answers_router, tags=["answers"])
api_v1_router.include_router(auth_router, tags=["auth"])
api_v1_router.include_router(llm_admin_router, tags=["admin-llm"])
api_v1_router.include_router(admin_router, tags=["admin"])
api_v1_router.include_router(ingestion_router, tags=["ingestion"])
api_v1_router.include_router(acquisition_router, tags=["acquisition"])
api_v1_router.include_router(acquisition_cron_router, tags=["acquisition"])
