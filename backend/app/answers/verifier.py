"""Post-generation Citation Integrity Guard for Grounded AI Answers.

Validates every `cited_passage_id` against the actually retrieved eligible
passages, strips fabricated IDs, computes citation coverage, flags/filters
unsupported claims, and builds 100% database-sourced citation cards.
"""

import uuid
from collections.abc import Sequence
from dataclasses import dataclass

from app.answers.gemini_client import GeneratedAnswerPayload
from app.answers.labels import REVIEW_LEVEL_TEXT, authority_of, review_level_of, source_type_of
from app.retrieval.hybrid import HybridEvidenceItem
from app.schemas.answers import AnswerCitationRead, VerifiedClaimRead


@dataclass(frozen=True)
class VerificationResult:
    """Output of the post-generation Citation Integrity Guard."""

    claims: list[VerifiedClaimRead]
    citations: list[AnswerCitationRead]
    citation_coverage: float
    verified_claim_count: int
    dropped_fabricated_id_count: int
    has_grounded_support: bool


def build_db_citation_card(item: HybridEvidenceItem) -> AnswerCitationRead:
    """Construct a public-safe citation card strictly from DB-retrieved evidence."""
    review_level = review_level_of(item)
    source_type = source_type_of(item)
    authority_type, authority_label = authority_of(source_type)
    return AnswerCitationRead(
        passage_id=item.passage_id,
        original_arabic_text=item.original_arabic_text,
        indonesian_translation=(
            item.indonesian_translation if item.translation_verified else None
        ),
        translation_verified=item.translation_verified,
        madhhab=item.madhhab,
        source_name=item.source_name,
        book_title_arabic=item.book_title_arabic,
        book_title_latin=item.book_title_latin,
        edition_identifier=item.edition_identifier,
        volume_number=item.volume_number,
        printed_page_labels=list(item.printed_page_labels),
        locator_value=item.locator_value,
        living_reference_path=item.living_reference_path,
        review_level=review_level,
        review_label=REVIEW_LEVEL_TEXT[review_level],
        source_type=source_type,
        authority_type=authority_type,
        authority_label=authority_label,
    )


def verify_generated_answer(
    generated: GeneratedAnswerPayload,
    retrieved_items: Sequence[HybridEvidenceItem],
) -> VerificationResult:
    """Validate LLM claims and attach strictly DB-sourced citation cards."""
    eligible_by_id: dict[str, HybridEvidenceItem] = {
        str(item.passage_id): item for item in retrieved_items
    }

    verified_claims: list[VerifiedClaimRead] = []
    cited_valid_order: list[str] = []
    dropped_fabricated = 0
    verified_count = 0

    for raw_claim in generated.claims:
        valid_uuids: list[uuid.UUID] = []
        seen_in_claim: set[str] = set()
        for raw_pid in raw_claim.cited_passage_ids:
            if raw_pid in eligible_by_id:
                if raw_pid not in seen_in_claim:
                    valid_uuids.append(eligible_by_id[raw_pid].passage_id)
                    seen_in_claim.add(raw_pid)
                if raw_pid not in cited_valid_order:
                    cited_valid_order.append(raw_pid)
            else:
                dropped_fabricated += 1

        is_verified = len(valid_uuids) > 0
        if is_verified:
            verified_count += 1

        # Infer madhhab from cited DB passage if LLM omitted it
        claim_madhhab = raw_claim.madhhab
        if not claim_madhhab and valid_uuids:
            claim_madhhab = eligible_by_id[str(valid_uuids[0])].madhhab

        verified_claims.append(
            VerifiedClaimRead(
                statement=raw_claim.statement,
                cited_passage_ids=valid_uuids,
                madhhab=claim_madhhab,
                verified=is_verified,
            )
        )

    total_claims = len(verified_claims)
    if total_claims > 0:
        coverage = round(verified_count / total_claims, 4)
    else:
        coverage = 0.0

    # Attach DB-sourced citations ONLY for actually cited valid passages (never LLM-invented).
    citations = [build_db_citation_card(eligible_by_id[pid]) for pid in cited_valid_order]
    has_grounded_support = verified_count > 0 and len(citations) > 0

    return VerificationResult(
        claims=verified_claims,
        citations=citations,
        citation_coverage=coverage,
        verified_claim_count=verified_count,
        dropped_fabricated_id_count=dropped_fabricated,
        has_grounded_support=has_grounded_support,
    )
