"""Public read-only Hybrid Retrieval REST API endpoints."""

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.retrieval.embeddings import EmbeddingProvider
from app.retrieval.hybrid import HybridEvidenceItem, HybridRetrievalEngine
from app.schemas.reference import BibliographicMetadataRead, VerificationBreakdown
from app.schemas.retrieval import (
    DetectedLanguageType,
    LanguagePreferenceParam,
    RetrievalEvidenceItemRead,
    RetrievalQueryMetadata,
    RetrievalSearchRequest,
    RetrievalSearchResponse,
)

router = APIRouter(prefix="/retrieval")

_NO_EVIDENCE_MESSAGE_ID = (
    "Belum ditemukan rujukan yang cukup dari sumber terverifikasi dan berlisensi "
    "untuk pertanyaan ini."
)
_NO_EVIDENCE_MESSAGE_AR = (
    "لم يتم العثور على دليل كافٍ من المصادر المعتمدة والموثّقة لهذا الاستعلام."
)


def get_embedding_provider() -> EmbeddingProvider | None:
    """Dependency hook allowing tests to inject a deterministic embedding provider."""
    return None


def _select_no_evidence_message(
    *,
    language_preference: LanguagePreferenceParam,
    detected_language: DetectedLanguageType,
) -> str:
    if language_preference == "ar":
        return _NO_EVIDENCE_MESSAGE_AR
    if language_preference == "id":
        return _NO_EVIDENCE_MESSAGE_ID
    if detected_language == "ar":
        return _NO_EVIDENCE_MESSAGE_AR
    return _NO_EVIDENCE_MESSAGE_ID


def _to_evidence_item_read(item: HybridEvidenceItem) -> RetrievalEvidenceItemRead:
    printed_labels = list(item.printed_page_labels)
    # Every item returned by HybridRetrievalEngine has passed apply_public_passage_eligibility,
    # guaranteeing verified source/book metadata and approved licensing.
    # Human-reviewed items passed source/book metadata verification; auto-checked items
    # only passed automated provenance checks, so they must not claim human verification.
    is_auto_checked = getattr(item, "review_level", None) == "auto_checked"
    verification = VerificationBreakdown(
        source_metadata_verified=not is_auto_checked,
        arabic_transcription_verified=item.text_transcription_verified,
        translation_verified=item.translation_verified,
        scholarly_attribution_verified=item.scholarly_attribution_verified,
        license_approved=True,
    )
    bibliographic = BibliographicMetadataRead(
        source_id=item.source_id,
        source_name=item.source_name or "",
        source_type=item.source_type or "",
        institution_or_publisher=item.institution_or_publisher,
        madhhab=item.madhhab,
        book_id=item.book_id,
        title_arabic=item.book_title_arabic,
        title_latin=item.book_title_latin,
        author_arabic=item.author_arabic,
        author_latin=item.author_latin,
        edition_id=item.edition_id,
        edition_identifier=item.edition_identifier,
        publisher=item.publisher,
        publication_year=item.publication_year,
        volume_id=item.volume_id,
        volume_number=item.volume_number,
        printed_page_labels=printed_labels,
        locator_type=item.locator_type,
        locator_value=item.locator_value,
    )
    return RetrievalEvidenceItemRead(
        passage_id=item.passage_id,
        final_score=item.final_score,
        rrf_score=item.rrf_score,
        lexical_score=item.lexical_score,
        lexical_rank=item.lexical_rank,
        semantic_similarity=item.semantic_similarity,
        semantic_rank=item.semantic_rank,
        retrieval_methods=list(item.retrieval_methods),
        lexical_match_types=list(item.lexical_match_types),
        rerank_signals=dict(item.rerank_signals),
        original_arabic_text=item.original_arabic_text,
        indonesian_translation=item.indonesian_translation if item.translation_verified else None,
        verification=verification,
        madhhab=item.madhhab,
        bibliographic=bibliographic,
        source_id=item.source_id,
        source_name=item.source_name,
        source_type=item.source_type,
        book_id=item.book_id,
        book_title_arabic=item.book_title_arabic,
        book_title_latin=item.book_title_latin,
        edition_id=item.edition_id,
        edition_identifier=item.edition_identifier,
        volume_number=item.volume_number,
        chapter_id=item.chapter_id,
        printed_page_labels=printed_labels,
        page_ids=list(item.page_ids),
        review_level=getattr(item, "review_level", None),
        risk_level=getattr(item, "risk_level", None),
        locator_type=item.locator_type,
        locator_value=item.locator_value,
        previous_passage_id=item.previous_passage_id,
        next_passage_id=item.next_passage_id,
        living_reference_path=item.living_reference_path,
    )


@router.post(
    "/search",
    response_model=RetrievalSearchResponse,
    summary="Search verified, licensed Islamic fiqh passages via hybrid retrieval",
)
def search_retrieval(
    payload: RetrievalSearchRequest,
    db: Annotated[Session, Depends(get_db)],
    embedding_provider: Annotated[EmbeddingProvider | None, Depends(get_embedding_provider)],
) -> RetrievalSearchResponse:
    engine = HybridRetrievalEngine(db, embedding_provider=embedding_provider)
    try:
        hybrid_resp = engine.search(
            payload.query,
            madhhab=payload.madhhab,
            include_all_madhhabs=payload.include_all_madhhabs,
            limit=payload.limit,
            offset=payload.offset,
            use_semantic=payload.use_semantic,
        )
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=str(exc),
        ) from exc

    no_evidence_message: str | None = None
    if hybrid_resp.evidence_status == "insufficient_evidence":
        no_evidence_message = _select_no_evidence_message(
            language_preference=payload.language_preference,
            detected_language=hybrid_resp.query.language,
        )

    items = [_to_evidence_item_read(item) for item in hybrid_resp.results]
    return RetrievalSearchResponse(
        query=RetrievalQueryMetadata(
            raw_query=hybrid_resp.query.raw_query,
            detected_language=hybrid_resp.query.language,
            is_exact_phrase=hybrid_resp.query.is_exact_phrase,
            language_preference=payload.language_preference,
        ),
        madhhab_filter=hybrid_resp.madhhab_filter,
        include_all_madhhabs=hybrid_resp.include_all_madhhabs,
        evidence_status=hybrid_resp.evidence_status,
        config_version=hybrid_resp.config_version,
        total_returned=len(items),
        results=items,
        stage_timings_ms=dict(hybrid_resp.stage_timings_ms),
        no_evidence_message=no_evidence_message,
    )
