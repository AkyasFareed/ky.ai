"""Admin endpoints for the Gemini intelligence layer: model availability and usage/cost."""

import threading
import time
from datetime import UTC, datetime
from typing import Annotated, Any

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.security import ActorContext, require_roles
from app.db.session import get_db
from app.llm.config import LLMSettings, get_llm_settings
from app.llm.gemini import GeminiClient
from app.llm.provider import LLMError
from app.llm.usage import UsageTracker
from app.models.enums import UserRole

router = APIRouter(prefix="/admin/llm")

_models_cache: dict[str, Any] = {}
_models_lock = threading.Lock()


def get_llm_admin_client() -> GeminiClient | None:
    """Dependency hook so tests can inject a GeminiClient with a mock transport."""
    return None


def get_llm_admin_settings() -> LLMSettings:
    return get_llm_settings()


def _bare(model: str) -> str:
    return model.strip().removeprefix("models/")


def reset_models_cache() -> None:
    with _models_lock:
        _models_cache.clear()


@router.get("/models", summary="Configured Gemini models and live availability (models.list)")
def llm_models(
    _actor: Annotated[ActorContext, Depends(require_roles(UserRole.ADMIN, UserRole.CURATOR))],
    settings: Annotated[Settings, Depends(get_settings)],
    llm_settings: Annotated[LLMSettings, Depends(get_llm_admin_settings)],
    db: Annotated[Session, Depends(get_db)],
    client: Annotated[GeminiClient | None, Depends(get_llm_admin_client)],
) -> dict[str, Any]:
    configured = {
        "answer_model": settings.GEMINI_ANSWER_MODEL.strip(),
        "classifier_model": llm_settings.GEMINI_CLASSIFIER_MODEL.strip(),
        "embedding_model": settings.EMBEDDING_MODEL_NAME.strip(),
    }
    if llm_settings.GEMINI_GENERAL_MODEL:
        configured["general_model"] = llm_settings.GEMINI_GENERAL_MODEL.strip()
    cache_key = "|".join(sorted(configured.values()))
    ttl = llm_settings.GEMINI_MODELS_CHECK_TTL_SEC
    with _models_lock:
        hit = _models_cache.get(cache_key)
        if hit and ttl > 0 and time.monotonic() - hit["_t"] < ttl:
            return {k: v for k, v in hit.items() if k != "_t"}

    gemini = client or GeminiClient(settings, llm_settings)
    error: str | None = None
    available_names: set[str] = set()
    t0 = time.perf_counter()
    try:
        for m in gemini.list_models():
            available_names.add(_bare(m["name"]))
        status = "ok"
    except LLMError as exc:
        error = str(exc)
        status = exc.status
    if status != "not_configured":
        UsageTracker(db, llm_settings).record(
            model="models.list",
            purpose="models_list",
            status=status,
            latency_ms=round((time.perf_counter() - t0) * 1000, 2),
        )
    result = {
        "configured": configured,
        "available": {
            key: (_bare(name) in available_names) if error is None else False
            for key, name in configured.items()
        },
        "checked_at": datetime.now(UTC).isoformat(),
        "error": error,
    }
    if error is None:
        with _models_lock:
            _models_cache[cache_key] = {**result, "_t": time.monotonic()}
    return result


@router.get("/usage", summary="Gemini usage, tokens and estimated cost (today + last 7 days)")
def llm_usage(
    _actor: Annotated[ActorContext, Depends(require_roles(UserRole.ADMIN, UserRole.CURATOR))],
    settings: Annotated[Settings, Depends(get_settings)],
    llm_settings: Annotated[LLMSettings, Depends(get_llm_admin_settings)],
    db: Annotated[Session, Depends(get_db)],
) -> dict[str, Any]:
    summary = UsageTracker(db, llm_settings).summary(
        days=7,
        reference_models=(
            settings.GEMINI_ANSWER_MODEL.strip(),
            llm_settings.GEMINI_CLASSIFIER_MODEL.strip(),
        ),
    )
    summary["models"] = {
        "answer_model": settings.GEMINI_ANSWER_MODEL.strip(),
        "embedding_model": settings.EMBEDDING_MODEL_NAME.strip(),
        "classifier_model": llm_settings.GEMINI_CLASSIFIER_MODEL.strip(),
        "general_model": (llm_settings.GEMINI_GENERAL_MODEL or settings.GEMINI_ANSWER_MODEL).strip(),
    }
    summary["daily_request_budget"] = llm_settings.daily_budget
    summary["cost_note"] = (
        None
        if summary["today"]["estimated_cost_usd"] is not None
        else "tidak diketahui (harga model belum dikonfigurasi lewat GEMINI_PRICE_*)"
    )
    return summary
