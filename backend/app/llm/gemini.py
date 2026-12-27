"""Single Gemini REST client used for answers, classification and query rewriting.

Security & robustness properties:
- API key is sent ONLY in the ``x-goog-api-key`` header (never in URLs or logs).
- Prompts and model outputs are never logged (they may contain user PII).
- Exponential backoff with full jitter on 429/5xx/timeouts; honours
  ``Retry-After`` (seconds or HTTP-date) up to ``GEMINI_RETRY_MAX_DELAY_SEC``.
- Structured JSON output via ``responseMimeType=application/json`` +
  ``responseSchema``; output is parsed and validated as a JSON object.
"""

import email.utils
import json
import logging
import random
import time
from collections.abc import Callable
from datetime import UTC, datetime
from typing import Any

import httpx

from app.core.config import Settings, get_settings
from app.llm.config import LLMSettings, get_llm_settings
from app.llm.provider import (
    LLMError,
    LLMInvalidOutputError,
    LLMNotConfiguredError,
    LLMRateLimitedError,
    LLMRequest,
    LLMResponse,
    LLMUnavailableError,
)

logger = logging.getLogger(__name__)

GEMINI_BASE_URL = "https://generativelanguage.googleapis.com/v1beta"
_RETRYABLE_STATUS = frozenset({429, 500, 502, 503, 504})


def _model_path(model: str) -> str:
    model = model.strip()
    return model if model.startswith("models/") else f"models/{model}"


def parse_retry_after(value: str | None, *, now: datetime | None = None) -> float | None:
    """Parse a Retry-After header (delta-seconds or HTTP-date) into seconds."""
    if not value:
        return None
    value = value.strip()
    try:
        return max(0.0, float(value))
    except ValueError:
        pass
    try:
        parsed = email.utils.parsedate_to_datetime(value)
    except (TypeError, ValueError):
        return None
    if parsed is None:
        return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=UTC)
    current = now or datetime.now(UTC)
    return max(0.0, (parsed - current).total_seconds())


def parse_json_object(raw_text: str) -> dict[str, Any]:
    """Parse model text into a JSON object, tolerating a ```json fence."""
    cleaned = raw_text.strip()
    if cleaned.startswith("```"):
        cleaned = cleaned.strip("`").strip()
        if cleaned.lower().startswith("json"):
            cleaned = cleaned[4:].strip()
    try:
        data = json.loads(cleaned)
    except json.JSONDecodeError as exc:
        raise LLMInvalidOutputError("Gemini returned non-JSON output.") from exc
    if not isinstance(data, dict):
        raise LLMInvalidOutputError("Gemini JSON root must be an object.")
    return data


class GeminiClient:
    """Lightweight httpx client for Gemini ``generateContent`` and ``models.list``."""

    def __init__(
        self,
        settings: Settings | None = None,
        llm_settings: LLMSettings | None = None,
        *,
        transport: httpx.BaseTransport | None = None,
        sleep: Callable[[float], None] = time.sleep,
        rng: random.Random | None = None,
    ) -> None:
        self._settings = settings or get_settings()
        self._llm = llm_settings or get_llm_settings()
        self._transport = transport
        self._sleep = sleep
        self._rng = rng or random.Random()

    # -- configuration -------------------------------------------------
    def is_configured(self) -> bool:
        key = self._settings.GEMINI_API_KEY
        return key is not None and bool(key.get_secret_value().strip())

    def _api_key(self) -> str:
        if not self.is_configured():
            raise LLMNotConfiguredError("GEMINI_API_KEY is not configured.")
        assert self._settings.GEMINI_API_KEY is not None
        return self._settings.GEMINI_API_KEY.get_secret_value().strip()

    @property
    def max_attempts(self) -> int:
        return self._settings.GEMINI_ANSWER_MAX_RETRIES + 1

    def _backoff_delay(self, attempt: int, retry_after: float | None) -> float | None:
        """Return the delay before the next attempt, or None if we must give up."""
        cap = self._llm.GEMINI_RETRY_MAX_DELAY_SEC
        if retry_after is not None:
            return retry_after if retry_after <= cap else None
        base = self._llm.GEMINI_RETRY_BASE_DELAY_SEC
        # Full jitter exponential backoff
        return self._rng.uniform(0.0, min(cap, base * (2 ** (attempt - 1))))

    def _client(self, timeout: float) -> httpx.Client:
        return httpx.Client(timeout=timeout, transport=self._transport)

    # -- generateContent -----------------------------------------------
    def build_payload(self, request: LLMRequest) -> dict[str, Any]:
        generation_config: dict[str, Any] = {
            "temperature": request.temperature,
            "responseMimeType": "application/json",
        }
        if request.response_schema is not None:
            generation_config["responseSchema"] = request.response_schema
        if request.thinking_level:
            generation_config["thinkingConfig"] = {"thinkingLevel": request.thinking_level}
        if request.max_output_tokens:
            generation_config["maxOutputTokens"] = request.max_output_tokens
        return {
            "systemInstruction": {"parts": [{"text": request.system_instruction}]},
            "contents": [{"role": "user", "parts": [{"text": request.user_prompt}]}],
            "generationConfig": generation_config,
        }

    def generate_json(self, request: LLMRequest) -> LLMResponse:
        api_key = self._api_key()
        url = f"{GEMINI_BASE_URL}/{_model_path(request.model)}:generateContent"
        payload = self.build_payload(request)
        attempts = self.max_attempts
        last_error: LLMError | None = None
        t_start = time.perf_counter()

        for attempt in range(1, attempts + 1):
            retry_after: float | None = None
            timeout = request.timeout_sec
            if request.deadline is not None:
                remaining = request.deadline - time.monotonic()
                if remaining < 1.0:
                    raise last_error or LLMUnavailableError("Gemini request deadline exceeded.")
                timeout = min(timeout, remaining)
            try:
                with self._client(timeout) as client:
                    resp = client.post(url, headers={"x-goog-api-key": api_key}, json=payload)
            except httpx.TimeoutException:
                last_error = LLMUnavailableError("Gemini request timed out.")
            except (httpx.HTTPError, OSError) as exc:
                last_error = LLMUnavailableError(f"Gemini request failed ({type(exc).__name__}).")
            else:
                if resp.status_code in _RETRYABLE_STATUS:
                    retry_after = parse_retry_after(resp.headers.get("retry-after"))
                    if resp.status_code == 429:
                        last_error = LLMRateLimitedError("Gemini rate limit reached (HTTP 429).")
                    else:
                        last_error = LLMUnavailableError(
                            f"Gemini returned HTTP {resp.status_code}."
                        )
                elif resp.status_code in (401, 403):
                    raise LLMNotConfiguredError(
                        f"Gemini rejected the API key (HTTP {resp.status_code})."
                    )
                elif resp.status_code >= 400:
                    raise LLMUnavailableError(f"Gemini returned HTTP {resp.status_code}.")
                else:
                    return self._parse_response(resp, request, t_start)

            logger.warning(
                "Gemini %s attempt %s/%s failed: %s",
                request.purpose,
                attempt,
                attempts,
                last_error.status if last_error else "unknown",
            )
            if attempt >= attempts:
                break
            delay = self._backoff_delay(attempt, retry_after)
            if delay is None:
                break
            if request.deadline is not None and time.monotonic() + delay + 2.0 >= request.deadline:
                break
            self._sleep(delay)

        raise last_error or LLMUnavailableError("Gemini failed after retries.")

    def _parse_response(
        self, resp: httpx.Response, request: LLMRequest, t_start: float
    ) -> LLMResponse:
        try:
            body = resp.json()
        except ValueError as exc:
            raise LLMInvalidOutputError("Gemini returned a non-JSON HTTP body.") from exc
        usage = body.get("usageMetadata") or {}
        input_tokens = usage.get("promptTokenCount")
        candidate_tokens = usage.get("candidatesTokenCount") or 0
        thoughts = usage.get("thoughtsTokenCount") or 0
        output_tokens = (candidate_tokens + thoughts) if usage else None
        model_version = body.get("modelVersion")
        latency_ms = round((time.perf_counter() - t_start) * 1000, 2)

        block = (body.get("promptFeedback") or {}).get("blockReason")
        if block:
            raise LLMInvalidOutputError(f"Gemini blocked the prompt ({block}).")
        candidates = body.get("candidates") or []
        if not candidates:
            raise LLMInvalidOutputError("Gemini returned no candidates.")
        cand = candidates[0]
        finish = cand.get("finishReason")
        parts = (cand.get("content") or {}).get("parts") or []
        text = "".join(
            str(p.get("text") or "")
            for p in parts
            if isinstance(p, dict) and not p.get("thought")
        )
        if finish in {"SAFETY", "RECITATION", "PROHIBITED_CONTENT", "BLOCKLIST", "SPII"}:
            raise LLMInvalidOutputError(f"Gemini stopped generation ({finish}).")
        if not text.strip():
            raise LLMInvalidOutputError("Gemini returned empty content.")
        data = parse_json_object(text)
        return LLMResponse(
            data=data,
            model=request.model,
            model_version=str(model_version) if model_version else None,
            input_tokens=int(input_tokens) if isinstance(input_tokens, int) else None,
            output_tokens=int(output_tokens) if isinstance(output_tokens, int) else None,
            thoughts_tokens=int(thoughts) if usage else None,
            latency_ms=latency_ms,
            finish_reason=str(finish) if finish else None,
        )

    # -- models.list ---------------------------------------------------
    def list_models(self, *, timeout_sec: float = 15.0) -> list[dict[str, Any]]:
        """Return the live model list (name + supported methods), following pagination."""
        api_key = self._api_key()
        models: list[dict[str, Any]] = []
        page_token: str | None = None
        for _ in range(10):
            params: dict[str, Any] = {"pageSize": 1000}
            if page_token:
                params["pageToken"] = page_token
            try:
                with self._client(timeout_sec) as client:
                    resp = client.get(
                        f"{GEMINI_BASE_URL}/models",
                        headers={"x-goog-api-key": api_key},
                        params=params,
                    )
            except (httpx.HTTPError, OSError) as exc:
                raise LLMUnavailableError(
                    f"Gemini models.list failed ({type(exc).__name__})."
                ) from exc
            if resp.status_code in (401, 403):
                raise LLMNotConfiguredError(
                    f"Gemini rejected the API key (HTTP {resp.status_code})."
                )
            if resp.status_code >= 400:
                raise LLMUnavailableError(f"Gemini models.list returned HTTP {resp.status_code}.")
            body = resp.json()
            for m in body.get("models") or []:
                if isinstance(m, dict) and m.get("name"):
                    models.append(
                        {
                            "name": str(m["name"]),
                            "methods": list(m.get("supportedGenerationMethods") or []),
                        }
                    )
            page_token = body.get("nextPageToken")
            if not page_token:
                break
        return models
