"""Public Ky.ai answer endpoint (retrieval-first, two answer modes, Gemini only)."""

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.answers.gemini_client import AnswerGeneratorProvider
from app.answers.service import GroundedAnswerService
from app.core.config import Settings, get_settings
from app.db.session import get_db
from app.llm.config import LLMSettings, get_llm_settings
from app.llm.provider import StructuredLLMProvider
from app.retrieval.embeddings import EmbeddingProvider
from app.schemas.answers import AnswerAskRequest, AnswerAskResponse

router = APIRouter(prefix="/answers")


def get_answer_provider() -> AnswerGeneratorProvider | None:
    """Dependency hook allowing tests to inject a deterministic grounded-answer provider."""
    return None


def get_answer_embedding_provider() -> EmbeddingProvider | None:
    """Dependency hook allowing tests to inject a deterministic embedding provider."""
    return None


def get_llm_provider() -> StructuredLLMProvider | None:
    """Dependency hook for the structured LLM (classifier, rewrite, Mode A). None => Gemini."""
    return None


def get_answer_llm_settings() -> LLMSettings:
    """Dependency hook allowing tests to override LLM-layer settings."""
    return get_llm_settings()


@router.post(
    "/ask",
    response_model=AnswerAskResponse,
    summary=(
        "Ask an Islamic knowledge question: evidence-grounded from verified sources, or a "
        "clearly labelled general explanation for concept questions"
    ),
)
def ask_grounded_answer(
    payload: AnswerAskRequest,
    db: Annotated[Session, Depends(get_db)],
    settings: Annotated[Settings, Depends(get_settings)],
    llm_settings: Annotated[LLMSettings, Depends(get_answer_llm_settings)],
    answer_provider: Annotated[AnswerGeneratorProvider | None, Depends(get_answer_provider)],
    embedding_provider: Annotated[
        EmbeddingProvider | None,
        Depends(get_answer_embedding_provider),
    ],
    llm: Annotated[StructuredLLMProvider | None, Depends(get_llm_provider)],
) -> AnswerAskResponse:
    service = GroundedAnswerService(
        db,
        embedding_provider=embedding_provider,
        answer_provider=answer_provider,
        llm=llm,
        settings=settings,
        llm_settings=llm_settings,
    )
    try:
        return service.ask(payload)
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=str(exc),
        ) from exc
