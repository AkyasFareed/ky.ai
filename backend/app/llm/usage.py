"""Gemini usage tracking, cost estimation, daily budget, and the tracked LLM wrapper."""

import logging
import time
from collections import defaultdict
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.llm.config import LLMSettings, get_llm_settings
from app.llm.provider import (
    LLMBudgetExceededError,
    LLMError,
    LLMRequest,
    LLMResponse,
    StructuredLLMProvider,
)
from app.models.llm import LLMUsageEvent

logger = logging.getLogger(__name__)

_NON_REQUEST_STATUSES = ("cache_hit",)


def _utc_day_start(day: date) -> datetime:
    return datetime(day.year, day.month, day.day, tzinfo=UTC)


def estimate_cost_usd(
    llm_settings: LLMSettings,
    model: str,
    input_tokens: int | None,
    output_tokens: int | None,
) -> float | None:
    """Return a USD estimate, or None when prices are not configured (never invented)."""
    in_price = llm_settings.price_per_mtok(model, "INPUT")
    out_price = llm_settings.price_per_mtok(model, "OUTPUT")
    if in_price is None or out_price is None:
        return None
    return ((input_tokens or 0) * in_price + (output_tokens or 0) * out_price) / 1_000_000


class UsageTracker:
    """Persists usage rows and computes budget/usage aggregates. Failures never break answers."""

    def __init__(
        self,
        db: Session | None,
        llm_settings: LLMSettings | None = None,
        *,
        clock: Any = None,
    ) -> None:
        self._db = db
        self._llm = llm_settings or get_llm_settings()
        self._clock = clock or (lambda: datetime.now(UTC))

    def now(self) -> datetime:
        return self._clock()

    def record(
        self,
        *,
        model: str,
        purpose: str,
        status: str,
        prompt_version: str | None = None,
        model_version: str | None = None,
        input_tokens: int | None = None,
        output_tokens: int | None = None,
        thoughts_tokens: int | None = None,
        latency_ms: float | None = None,
        cache_hit: bool = False,
    ) -> None:
        if self._db is None or not self._llm.LLM_USAGE_TRACKING_ENABLED:
            return
        try:
            self._db.add(
                LLMUsageEvent(
                    created_at=self.now(),
                    model=model[:128],
                    model_version=(model_version or None) and model_version[:128],
                    purpose=purpose[:48],
                    prompt_version=(prompt_version or None) and prompt_version[:96],
                    input_tokens=input_tokens,
                    output_tokens=output_tokens,
                    thoughts_tokens=thoughts_tokens,
                    latency_ms=latency_ms,
                    status=status[:32],
                    cache_hit=cache_hit,
                )
            )
            self._db.commit()
        except SQLAlchemyError as exc:
            logger.warning("LLM usage row could not be persisted: %s", type(exc).__name__)
            try:
                self._db.rollback()
            except SQLAlchemyError:
                pass

    def requests_today(self) -> int:
        if self._db is None:
            return 0
        start = _utc_day_start(self.now().date())
        try:
            return int(
                self._db.scalar(
                    select(func.count(LLMUsageEvent.id)).where(
                        LLMUsageEvent.created_at >= start,
                        LLMUsageEvent.cache_hit.is_(False),
                    )
                )
                or 0
            )
        except SQLAlchemyError as exc:
            logger.warning("LLM budget count unavailable: %s", type(exc).__name__)
            try:
                self._db.rollback()
            except SQLAlchemyError:
                pass
            return 0

    def budget_exhausted(self) -> bool:
        budget = self._llm.daily_budget
        if budget is None:
            return False
        return self.requests_today() >= budget

    def summary(self, *, days: int = 7, reference_models: tuple[str, ...] = ()) -> dict[str, Any]:
        """Aggregate usage for today and the last ``days`` UTC days (oldest first)."""
        assert self._db is not None
        today = self.now().date()
        first_day = today - timedelta(days=days - 1)
        rows = self._db.execute(
            select(
                LLMUsageEvent.created_at,
                LLMUsageEvent.model,
                LLMUsageEvent.input_tokens,
                LLMUsageEvent.output_tokens,
                LLMUsageEvent.status,
                LLMUsageEvent.cache_hit,
            ).where(LLMUsageEvent.created_at >= _utc_day_start(first_day))
        ).all()

        per_day: dict[date, dict[str, Any]] = defaultdict(
            lambda: {
                "requests": 0,
                "input_tokens": 0,
                "output_tokens": 0,
                "cost": 0.0,
                "cost_unknown": False,
                "cache_hits": 0,
                "errors": 0,
            }
        )
        for created_at, model, in_tok, out_tok, status, cache_hit in rows:
            ts = created_at if created_at.tzinfo else created_at.replace(tzinfo=UTC)
            bucket = per_day[ts.astimezone(UTC).date()]
            if cache_hit:
                bucket["cache_hits"] += 1
                continue
            bucket["requests"] += 1
            bucket["input_tokens"] += in_tok or 0
            bucket["output_tokens"] += out_tok or 0
            if status != "ok":
                bucket["errors"] += 1
            if in_tok or out_tok:
                cost = estimate_cost_usd(self._llm, model, in_tok, out_tok)
                if cost is None:
                    bucket["cost_unknown"] = True
                else:
                    bucket["cost"] += cost

        prices_known = all(
            self._llm.price_per_mtok(m, "INPUT") is not None
            and self._llm.price_per_mtok(m, "OUTPUT") is not None
            for m in reference_models
        )

        def _cost(bucket: dict[str, Any]) -> float | None:
            if bucket["cost_unknown"]:
                return None
            if not (bucket["input_tokens"] or bucket["output_tokens"]) and not prices_known:
                return None
            return round(bucket["cost"], 6)

        t = per_day[today]
        last_days = []
        for offset in range(days):
            day = first_day + timedelta(days=offset)
            b = per_day[day]
            last_days.append(
                {
                    "date": day.isoformat(),
                    "requests": b["requests"],
                    "input_tokens": b["input_tokens"],
                    "output_tokens": b["output_tokens"],
                    "estimated_cost_usd": _cost(b),
                }
            )
        return {
            "today": {
                "requests": t["requests"],
                "input_tokens": t["input_tokens"],
                "output_tokens": t["output_tokens"],
                "estimated_cost_usd": _cost(t),
                "cache_hits": t["cache_hits"],
                "errors": t["errors"],
            },
            "last_7_days": last_days,
        }


@dataclass
class CallRecord:
    purpose: str
    model: str
    prompt_version: str
    status: str
    latency_ms: float
    input_tokens: int | None
    output_tokens: int | None


class TrackedLLM:
    """Wraps any StructuredLLMProvider with budget enforcement + usage persistence."""

    def __init__(self, inner: StructuredLLMProvider, tracker: UsageTracker) -> None:
        self._inner = inner
        self._tracker = tracker
        self.calls: list[CallRecord] = []

    @property
    def tracker(self) -> UsageTracker:
        return self._tracker

    def generate_json(self, request: LLMRequest) -> LLMResponse:
        if self._tracker.budget_exhausted():
            raise LLMBudgetExceededError("Daily Gemini request budget exhausted.")
        t0 = time.perf_counter()
        try:
            resp = self._inner.generate_json(request)
        except LLMError as exc:
            latency = round((time.perf_counter() - t0) * 1000, 2)
            if exc.status != "not_configured":
                self._tracker.record(
                    model=request.model,
                    purpose=request.purpose,
                    prompt_version=request.prompt_ref,
                    status=exc.status,
                    latency_ms=latency,
                )
            self.calls.append(
                CallRecord(request.purpose, request.model, request.prompt_ref, exc.status, latency, None, None)
            )
            raise
        latency = resp.latency_ms or round((time.perf_counter() - t0) * 1000, 2)
        self._tracker.record(
            model=request.model,
            purpose=request.purpose,
            prompt_version=request.prompt_ref,
            status="ok",
            model_version=resp.model_version,
            input_tokens=resp.input_tokens,
            output_tokens=resp.output_tokens,
            thoughts_tokens=resp.thoughts_tokens,
            latency_ms=latency,
        )
        self.calls.append(
            CallRecord(
                request.purpose,
                request.model,
                request.prompt_ref,
                "ok",
                latency,
                resp.input_tokens,
                resp.output_tokens,
            )
        )
        return resp
