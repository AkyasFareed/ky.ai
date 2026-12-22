"""Public read-only Grounded AI Answer Engine REST API endpoints."""

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.answers.gemini_client import AnswerGeneratorProvider
from app.answers.service import GroundedAnswerService
from app.db.session import get_db
from app.retrieval.embeddings import EmbeddingProvider
from app.schemas.answers import AnswerAskRequest, AnswerAskResponse

router = APIRouter(prefix="/answers")


def get_answer_provider() -> AnswerGeneratorProvider | None:
    """Dependency hook allowing tests to inject a deterministic answer provider."""
    return None


def get_answer_embedding_provider() -> EmbeddingProvider | None:
    """Dependency hook allowing tests to inject a deterministic embedding provider."""
    return None


@router.post(
    "/ask",
    response_model=AnswerAskResponse,
    summary="Ask a fiqh question answered strictly from verified, licensed retrieved sources",
)
def ask_grounded_answer(
    payload: AnswerAskRequest,
    db: Annotated[Session, Depends(get_db)],
    answer_provider: Annotated[AnswerGeneratorProvider | None, Depends(get_answer_provider)],
    embedding_provider: Annotated[
        EmbeddingProvider | None,
        Depends(get_answer_embedding_provider),
    ],
) -> AnswerAskResponse:
    service = GroundedAnswerService(
        db,
        embedding_provider=embedding_provider,
        answer_provider=answer_provider,
    )
    try:
        return service.ask(payload)
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=str(exc),
        ) from exc
