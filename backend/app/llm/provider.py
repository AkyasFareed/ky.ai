"""Provider-neutral request/response types for the Gemini intelligence layer.

Ky.ai uses Gemini as its ONLY production LLM. The protocol below exists so that
tests can inject deterministic fakes; there is deliberately no fallback chain to
another provider. When Gemini is unavailable, callers must degrade honestly
(abstain with an Indonesian service-unavailable message).
"""

from dataclasses import dataclass, field
from typing import Any, Literal, Protocol

LLMPurpose = Literal[
    "classify_question",
    "rewrite_followup",
    "general_explanation",
    "ruling_general_context",
    "grounded_answer",
    "query_embedding",
    "models_list",
]


class LLMError(RuntimeError):
    """Base class for all LLM provider failures (safe messages only, never secrets)."""

    status: str = "error"


class LLMNotConfiguredError(LLMError):
    status = "not_configured"


class LLMUnavailableError(LLMError):
    """Network failure, timeout, 5xx, or exhausted retries."""

    status = "unavailable"


class LLMRateLimitedError(LLMUnavailableError):
    status = "rate_limited"


class LLMInvalidOutputError(LLMError):
    """Model returned non-JSON, empty, blocked, or schema-violating output."""

    status = "invalid_output"


class LLMBudgetExceededError(LLMError):
    """The configured daily Gemini request budget has been exhausted."""

    status = "budget_exceeded"


@dataclass(frozen=True)
class LLMRequest:
    purpose: LLMPurpose
    model: str
    prompt_id: str
    prompt_version: str
    system_instruction: str
    user_prompt: str
    response_schema: dict[str, Any] | None = None
    temperature: float = 0.1
    timeout_sec: float = 30.0
    thinking_level: str | None = None
    max_output_tokens: int | None = None
    # Absolute time.monotonic() deadline for the whole call incl. retries (None = no cap).
    deadline: float | None = None

    @property
    def prompt_ref(self) -> str:
        return f"{self.prompt_id}@{self.prompt_version}"


@dataclass(frozen=True)
class LLMResponse:
    data: dict[str, Any]
    model: str
    model_version: str | None = None
    input_tokens: int | None = None
    output_tokens: int | None = None
    thoughts_tokens: int | None = None
    latency_ms: float = 0.0
    finish_reason: str | None = None
    extra: dict[str, Any] = field(default_factory=dict)


class StructuredLLMProvider(Protocol):
    """Anything that can return schema-constrained JSON for an LLMRequest."""

    def generate_json(self, request: LLMRequest) -> LLMResponse: ...
