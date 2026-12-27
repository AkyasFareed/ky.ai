"""Grounded answer generator providers (Gemini only) with structured JSON output."""

import json
import logging
from dataclasses import dataclass, field
from typing import Any, Protocol

from app.core.config import Settings, get_settings
from app.llm.gemini import GEMINI_BASE_URL, GeminiClient
from app.llm.prompts import GROUNDED_ANSWER_ID, GROUNDED_ANSWER_SCHEMA, GROUNDED_ANSWER_VERSION
from app.llm.provider import LLMBudgetExceededError, LLMError, LLMRequest, StructuredLLMProvider

logger = logging.getLogger(__name__)


class AnswerGenerationError(RuntimeError):
    """Raised when the answer generation provider fails or returns invalid output."""


class AnswerBudgetExceededError(AnswerGenerationError):
    """Raised when the daily Gemini request budget is exhausted."""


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
    return parse_generated_payload(data)


def parse_generated_payload(data: Any) -> GeneratedAnswerPayload:
    """Validate a decoded JSON object into a GeneratedAnswerPayload."""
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
        if not isinstance(raw_ids, list):
            raw_ids = []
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


class LLMGroundedAnswerProvider:
    """Grounded answer generation on top of the shared (tracked) Gemini LLM layer."""

    def __init__(
        self,
        llm: StructuredLLMProvider,
        *,
        model: str,
        timeout_sec: float,
        thinking_level: str | None = None,
    ) -> None:
        self._llm = llm
        self._model = model
        self._timeout = timeout_sec
        self._thinking = thinking_level
        self.deadline: float | None = None

    def generate_answer(
        self,
        *,
        system_instruction: str,
        user_prompt: str,
    ) -> GeneratedAnswerPayload:
        try:
            resp = self._llm.generate_json(
                LLMRequest(
                    purpose="grounded_answer",
                    model=self._model,
                    prompt_id=GROUNDED_ANSWER_ID,
                    prompt_version=GROUNDED_ANSWER_VERSION,
                    system_instruction=system_instruction,
                    user_prompt=user_prompt,
                    response_schema=GROUNDED_ANSWER_SCHEMA,
                    temperature=0.1,
                    timeout_sec=self._timeout,
                    thinking_level=self._thinking,
                    deadline=self.deadline,
                )
            )
        except LLMBudgetExceededError as exc:
            raise AnswerBudgetExceededError(str(exc)) from exc
        except LLMError as exc:
            raise AnswerGenerationError(str(exc)) from exc
        return parse_generated_payload(resp.data)


class GeminiAnswerProvider:
    """Legacy-compatible Gemini grounded answer provider (delegates to app.llm.GeminiClient).

    Untracked: prefer LLMGroundedAnswerProvider(TrackedLLM(...)) inside the answer
    service so usage rows and the daily budget apply.
    """

    BASE_URL = GEMINI_BASE_URL

    def __init__(self, settings: Settings | None = None) -> None:
        self._settings = settings or get_settings()
        self._client = GeminiClient(self._settings)

    def is_configured(self) -> bool:
        return self._client.is_configured()

    def generate_answer(
        self,
        *,
        system_instruction: str,
        user_prompt: str,
    ) -> GeneratedAnswerPayload:
        if not self.is_configured():
            raise AnswerGenerationError("GEMINI_API_KEY is not configured for answer generation.")
        return LLMGroundedAnswerProvider(
            self._client,
            model=self._settings.GEMINI_ANSWER_MODEL.strip(),
            timeout_sec=self._settings.GEMINI_ANSWER_TIMEOUT_SEC,
        ).generate_answer(system_instruction=system_instruction, user_prompt=user_prompt)
