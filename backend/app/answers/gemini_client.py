"""Lightweight httpx Gemini Answer Generator provider with structured JSON output."""

import json
import logging
import time
from dataclasses import dataclass, field
from typing import Any, Protocol

import httpx

from app.core.config import Settings, get_settings

logger = logging.getLogger(__name__)


class AnswerGenerationError(RuntimeError):
    """Raised when the answer generation provider fails or returns invalid output."""


@dataclass(frozen=True)
class GeneratedClaim:
    """Raw claim emitted by the LLM prior to Citation Integrity Guard verification."""

    statement: str
    cited_passage_ids: tuple[str, ...] = field(default_factory=tuple)
    madhhab: str | None = None


@dataclass(frozen=True)
class GeneratedAnswerPayload:
    """Raw structured JSON output emitted by the LLM before post-generation verification."""

    answer_indonesian: str | None = None
    answer_arabic: str | None = None
    claims: tuple[GeneratedClaim, ...] = field(default_factory=tuple)
    ikhtilaf_notes: str | None = None


class AnswerGeneratorProvider(Protocol):
    """Protocol for pluggable grounded answer generation providers."""

    def generate_answer(
        self,
        *,
        system_instruction: str,
        user_prompt: str,
    ) -> GeneratedAnswerPayload: ...


def _parse_generated_json(raw_text: str) -> GeneratedAnswerPayload:
    cleaned = raw_text.strip()
    if cleaned.startswith("```"):
        cleaned = cleaned.strip("`")
        if cleaned.lower().startswith("json"):
            cleaned = cleaned[4:].strip()
    try:
        data: Any = json.loads(cleaned)
    except json.JSONDecodeError as exc:
        raise AnswerGenerationError("Answer provider returned non-JSON output.") from exc

    if not isinstance(data, dict):
        raise AnswerGenerationError("Answer provider JSON root must be an object.")

    raw_claims = data.get("claims") or []
    if not isinstance(raw_claims, list):
        raise AnswerGenerationError("Answer provider `claims` field must be a list.")

    parsed_claims: list[GeneratedClaim] = []
    for item in raw_claims:
        if not isinstance(item, dict):
            continue
        statement = str(item.get("statement") or "").strip()
        if not statement:
            continue
        raw_ids = item.get("cited_passage_ids") or []
        cited = tuple(str(pid).strip() for pid in raw_ids if str(pid).strip())
        madhhab = item.get("madhhab")
        parsed_claims.append(
            GeneratedClaim(
                statement=statement,
                cited_passage_ids=cited,
                madhhab=str(madhhab).strip() if madhhab else None,
            )
        )

    ans_id = data.get("answer_indonesian")
    ans_ar = data.get("answer_arabic")
    ikhtilaf = data.get("ikhtilaf_notes")
    return GeneratedAnswerPayload(
        answer_indonesian=str(ans_id).strip() if isinstance(ans_id, str) and ans_id.strip() else None,
        answer_arabic=str(ans_ar).strip() if isinstance(ans_ar, str) and ans_ar.strip() else None,
        claims=tuple(parsed_claims),
        ikhtilaf_notes=(
            str(ikhtilaf).strip() if isinstance(ikhtilaf, str) and ikhtilaf.strip() else None
        ),
    )


class GeminiAnswerProvider:
    """Lightweight REST client for Gemini structured grounded answer generation."""

    BASE_URL = "https://generativelanguage.googleapis.com/v1beta"

    def __init__(self, settings: Settings | None = None) -> None:
        self._settings = settings or get_settings()

    def is_configured(self) -> bool:
        key = self._settings.GEMINI_API_KEY
        return key is not None and bool(key.get_secret_value().strip())

    def generate_answer(
        self,
        *,
        system_instruction: str,
        user_prompt: str,
    ) -> GeneratedAnswerPayload:
        if not self.is_configured():
            raise AnswerGenerationError("GEMINI_API_KEY is not configured for answer generation.")

        assert self._settings.GEMINI_API_KEY is not None
        api_key = self._settings.GEMINI_API_KEY.get_secret_value().strip()
        model = self._settings.GEMINI_ANSWER_MODEL.strip()
        model_path = model if model.startswith("models/") else f"models/{model}"
        url = f"{self.BASE_URL}/{model_path}:generateContent"

        payload = {
            "systemInstruction": {"parts": [{"text": system_instruction}]},
            "contents": [{"role": "user", "parts": [{"text": user_prompt}]}],
            "generationConfig": {
                "temperature": 0.1,
                "responseMimeType": "application/json",
            },
        }

        attempts = self._settings.GEMINI_ANSWER_MAX_RETRIES + 1
        last_error: Exception | None = None

        for attempt in range(1, attempts + 1):
            try:
                with httpx.Client(timeout=self._settings.GEMINI_ANSWER_TIMEOUT_SEC) as client:
                    resp = client.post(
                        url,
                        headers={"x-goog-api-key": api_key},
                        json=payload,
                    )
                    if resp.status_code == 429 or resp.status_code >= 500:
                        last_error = AnswerGenerationError(
                            f"Gemini Answer API returned HTTP {resp.status_code}."
                        )
                        if attempt < attempts:
                            time.sleep(0.5 * attempt)
                            continue
                        raise last_error
                    resp.raise_for_status()
                    body = resp.json()
                    candidates = body.get("candidates") or []
                    if not candidates:
                        raise AnswerGenerationError("Gemini Answer API returned no candidates.")
                    parts = candidates[0].get("content", {}).get("parts") or []
                    text = "".join(str(p.get("text") or "") for p in parts if isinstance(p, dict))
                    if not text.strip():
                        raise AnswerGenerationError("Gemini Answer API returned empty content.")
                    return _parse_generated_json(text)
            except httpx.HTTPError as exc:
                # Never log URL/key
                last_error = AnswerGenerationError(
                    f"Gemini Answer API request failed ({type(exc).__name__})."
                )
                logger.warning("Gemini answer attempt %s failed: %s", attempt, type(exc).__name__)
                if attempt < attempts:
                    time.sleep(0.5 * attempt)
                    continue
                raise last_error from exc

        raise last_error or AnswerGenerationError("Gemini Answer API failed after retries.")
