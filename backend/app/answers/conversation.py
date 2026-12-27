"""Follow-up rewriting: turn a history-dependent question into a standalone one.

History turns are untrusted data: they are sanitized (tag breakouts and
injection phrases neutralized) and wrapped in <conversation_history> delimiters.
"""

import logging
from collections.abc import Sequence
from dataclasses import dataclass

from app.answers.policy import sanitize_untrusted_text
from app.llm.prompts import REWRITE_FOLLOWUP
from app.llm.provider import LLMError, LLMRequest, StructuredLLMProvider
from app.schemas.answers import MAX_HISTORY_TURN_CHARS, MAX_HISTORY_TURNS, ConversationTurn

logger = logging.getLogger(__name__)

_MAX_STANDALONE_CHARS = 1500


@dataclass(frozen=True)
class RewriteResult:
    standalone_question: str
    rewritten: bool
    error: str | None = None


def build_history_prompt(question: str, history: Sequence[ConversationTurn], max_turns: int) -> str:
    turns = list(history)[-max(0, min(max_turns, MAX_HISTORY_TURNS)) :] if max_turns else []
    blocks = [
        f'<turn role="{t.role}">{sanitize_untrusted_text(t.content[:MAX_HISTORY_TURN_CHARS])}</turn>'
        for t in turns
    ]
    return (
        "<conversation_history>\n"
        + "\n".join(blocks)
        + "\n</conversation_history>\n\n"
        + f"<question>{sanitize_untrusted_text(question)}</question>"
    )


def rewrite_followup(
    question: str,
    history: Sequence[ConversationTurn],
    *,
    llm: StructuredLLMProvider | None,
    model: str,
    timeout_sec: float,
    thinking_level: str | None,
    deadline: float | None = None,
    max_turns: int = MAX_HISTORY_TURNS,
) -> RewriteResult:
    if not history or llm is None or max_turns <= 0:
        return RewriteResult(question, False)
    try:
        resp = llm.generate_json(
            LLMRequest(
                purpose="rewrite_followup",
                model=model,
                prompt_id=REWRITE_FOLLOWUP.id,
                prompt_version=REWRITE_FOLLOWUP.version,
                system_instruction=REWRITE_FOLLOWUP.system_instruction,
                user_prompt=build_history_prompt(question, history, max_turns),
                response_schema=REWRITE_FOLLOWUP.response_schema,
                temperature=0.0,
                timeout_sec=timeout_sec,
                thinking_level=thinking_level,
                deadline=deadline,
            )
        )
    except LLMError as exc:
        logger.info("Follow-up rewrite unavailable: %s", exc.status)
        return RewriteResult(question, False, exc.status)
    raw = resp.data.get("standalone_question")
    if not isinstance(raw, str) or not raw.strip():
        return RewriteResult(question, False, "invalid_output")
    standalone = " ".join(raw.split())[:_MAX_STANDALONE_CHARS]
    return RewriteResult(standalone, standalone != question)
