"""Gemini intelligence-layer settings (separate from app.core.config).

Gemini is the ONLY production LLM provider for Ky.ai. These settings tune model
selection, timeouts, retries, caching, budgets and price estimates. Core
settings (``GEMINI_API_KEY``, ``GEMINI_ANSWER_MODEL``, ``EMBEDDING_MODEL_NAME``)
remain in ``app.core.config`` and are read from there.

Model defaults were chosen from the live ``models.list`` response on 2026-12-27
(see docs/GEMINI_INTEGRATION_REPORT.md): ``gemini-3.5-flash-lite`` is a stable,
non-preview, low-latency model suited to classification and query rewriting.
"""

import os
import re
from functools import lru_cache
from typing import Literal

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

ThinkingLevel = Literal["minimal", "low", "medium", "high"]

_PRICE_KEY_SANITIZER = re.compile(r"[^A-Z0-9]+")


class LLMSettings(BaseSettings):
    """Validated settings for the Gemini provider layer, caching and usage tracking."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=True,
        extra="allow",
    )

    # Model routing (answer model comes from core GEMINI_ANSWER_MODEL)
    GEMINI_CLASSIFIER_MODEL: str = "gemini-3.5-flash-lite"
    # Mode A (general explanation) + ruling general_context. Empty -> GEMINI_ANSWER_MODEL.
    # Default flash-lite: live 2026-12-27 gemini-3.5-flash took 20-120 s+ per call.
    GEMINI_GENERAL_MODEL: str | None = "gemini-3.5-flash-lite"
    # Grounded answers (Mode B). Flash-Lite by owner decision 2026-12-29: on the free tier
    # gemini-3.5-flash allows only 20 requests/day, Flash-Lite far more. Empty -> core
    # GEMINI_ANSWER_MODEL. When it differs from GEMINI_ANSWER_MODEL, that model is the
    # one reported fallback attempt.
    GEMINI_GROUNDED_MODEL: str | None = "gemini-3.5-flash-lite"
    GEMINI_GROUNDED_THINKING_LEVEL: ThinkingLevel | None = None
    # Thinking level per purpose (None -> omit thinkingConfig; model default).
    # "minimal": measured 2026-12-29 on gemini-3.5-flash, grounded answers took ~16 s with
    # citation coverage 1.0, vs ~42 s (timeouts) at "low" once live Shamela lookup is added.
    GEMINI_ANSWER_THINKING_LEVEL: ThinkingLevel | None = "minimal"
    GEMINI_CLASSIFIER_THINKING_LEVEL: ThinkingLevel | None = None

    # Transport
    GEMINI_CLASSIFIER_TIMEOUT_SEC: float = Field(default=20.0, gt=0.0, le=120.0)
    # Per-attempt cap for grounded answers so an overloaded call cannot eat the whole
    # request (GEMINI_ANSWER_TIMEOUT_SEC may be larger in older deployments).
    GEMINI_GROUNDED_ATTEMPT_TIMEOUT_SEC: float = Field(default=24.0, gt=0.0, le=120.0)
    GEMINI_RETRY_BASE_DELAY_SEC: float = Field(default=0.5, ge=0.0, le=10.0)
    GEMINI_RETRY_MAX_DELAY_SEC: float = Field(default=8.0, ge=0.0, le=60.0)
    # Total LLM time per /answers/ask request; keep below REQUEST_TIMEOUT_SECONDS so the
    # API returns an honest 200 "abstained" instead of a 504.
    LLM_REQUEST_DEADLINE_SEC: float = Field(default=50.0, gt=1.0, le=300.0)
    # Hard limit of the hosting platform (Vercel maxDuration). A request served by a
    # freshly started process loses the start-up seconds from its own deadline.
    LLM_PLATFORM_LIMIT_SEC: float = Field(default=56.0, gt=5.0, le=900.0)
    GEMINI_MODELS_CHECK_TTL_SEC: int = Field(default=300, ge=0, le=86400)

    # Behaviour switches
    LLM_USE_MODEL_CLASSIFIER: bool = True
    LLM_GENERAL_EXPLANATION_ENABLED: bool = True
    LLM_RULING_GENERAL_CONTEXT_ENABLED: bool = True
    LLM_MAX_HISTORY_TURNS: int = Field(default=10, ge=0, le=10)

    # Live source lookup at question time (Shamela MCP pages + PISS-KTB pointers).
    LLM_LIVE_LOOKUP_ENABLED: bool = True
    LLM_LIVE_PISS_KTB_ENABLED: bool = True
    # Only search Shamela live when at least this much of the request deadline remains,
    # so a grounded answer can still be generated afterwards.
    LLM_LIVE_MIN_REMAINING_SEC: float = Field(default=36.0, ge=5.0, le=120.0)
    LLM_LIVE_TIME_BUDGET_SEC: float = Field(default=16.0, ge=2.0, le=60.0)
    LLM_LIVE_MAX_PAGES: int = Field(default=4, ge=1, le=10)

    # Daily request budget (Gemini calls per UTC day). None/0 -> unlimited.
    LLM_DAILY_REQUEST_BUDGET: int | None = Field(default=None, ge=0)

    # DB-backed caches (serverless-safe)
    LLM_ANSWER_CACHE_ENABLED: bool = True
    LLM_ANSWER_CACHE_TTL_SEC: int = Field(default=86400, ge=0, le=30 * 86400)
    LLM_QUERY_EMBEDDING_CACHE_ENABLED: bool = True
    LLM_QUERY_EMBEDDING_CACHE_TTL_SEC: int = Field(default=30 * 86400, ge=0, le=365 * 86400)

    # Usage tracking
    LLM_USAGE_TRACKING_ENABLED: bool = True

    @field_validator("GEMINI_GENERAL_MODEL", "GEMINI_GROUNDED_MODEL", mode="before")
    @classmethod
    def _blank_to_none(cls, value: object) -> object:
        if isinstance(value, str) and not value.strip():
            return None
        return value

    @field_validator(
        "GEMINI_ANSWER_THINKING_LEVEL", "GEMINI_CLASSIFIER_THINKING_LEVEL", "GEMINI_GROUNDED_THINKING_LEVEL",
        mode="before",
    )
    @classmethod
    def _thinking_blank_to_none(cls, value: object) -> object:
        if isinstance(value, str) and value.strip().lower() in {"", "none", "off", "default"}:
            return None
        return value

    @property
    def daily_budget(self) -> int | None:
        budget = self.LLM_DAILY_REQUEST_BUDGET
        return budget if budget else None

    def price_per_mtok(self, model: str, kind: Literal["INPUT", "OUTPUT"]) -> float | None:
        """Return the configured USD price per 1M tokens, or None when not configured.

        Env var name: ``GEMINI_PRICE_<MODEL>_<INPUT|OUTPUT>_PER_MTOK`` where
        ``<MODEL>`` is the model id upper-cased with non-alphanumerics replaced by
        ``_`` (``models/`` prefix dropped), e.g.
        ``GEMINI_PRICE_GEMINI_3_5_FLASH_INPUT_PER_MTOK``. Prices are NEVER invented.
        """
        key = price_env_key(model, kind)
        raw = os.environ.get(key)
        if raw is None and self.model_extra:
            raw = self.model_extra.get(key)
        if raw is None:
            return None
        try:
            value = float(str(raw).strip())
        except ValueError:
            return None
        return value if value >= 0 else None


def price_env_key(model: str, kind: str) -> str:
    bare = model.strip().removeprefix("models/").upper()
    return f"GEMINI_PRICE_{_PRICE_KEY_SANITIZER.sub('_', bare).strip('_')}_{kind}_PER_MTOK"


@lru_cache
def get_llm_settings() -> LLMSettings:
    return LLMSettings()
