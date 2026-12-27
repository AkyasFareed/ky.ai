"""Curation validation and staging lifecycle service."""

import uuid
from datetime import UTC, datetime

from sqlalchemy import and_, or_, select
from sqlalchemy.orm import Session

from app.core.exceptions import ConflictError, NotFoundError
from app.core.logging import request_id_ctx
from app.core.security import ActorContext
from app.integrations.notifications.telegram import TelegramReviewerNotifier
from app.integrations.shamela.adapter import (
    compute_content_hash,
    compute_dedup_key,
    normalize_arabic_search_text,
)
from app.integrations.shamela.schemas import NormalizedShamelaRecord
from app.models.enums import LicenseStatus, SourceType, StagingStatus, UserRole
from app.models.ingestion import IngestionStagingRecord
from app.models.system import AuditEvent
from app.repositories.ingestion_repository import IngestionRepository
from app.schemas.ingestion import (
    StagingDecisionRequest,
    StagingRecordCreate,
    StagingValidationUpdate,
)


def validate_staging_record(record: IngestionStagingRecord) -> list[str]:
    """Validate curation invariants across text, bibliography, locators, and licensing.

    Distinct verification flags are never conflated:
    - source_metadata_verified
    - text_transcription_verified
    - translation_verified
    - scholarly_attribution_verified
    - license_status == 'approved'
    """
    errors: list[str] = []

    if not record.original_arabic_text or not record.original_arabic_text.strip():
        errors.append("original_arabic_text is empty.")
    expected_hash = compute_content_hash(record.original_arabic_text or "")
    if record.content_hash != expected_hash:
        errors.append("content_hash does not match original_arabic_text.")

    if record.source_type == SourceType.CLASSICAL_BOOK.value:
        if not (record.book_title_arabic or record.book_title_latin):
            errors.append("Classical book record requires book_title_arabic or book_title_latin.")
        if not record.author_name:
            errors.append("Classical book record requires author_name.")
        if not record.edition_identifier:
            errors.append("Classical book record requires edition_identifier.")
        if record.volume_number is not None and record.volume_number < 1:
            errors.append("volume_number must be >= 1.")
        has_pages = bool(record.page_numbers_json) or bool(record.printed_page_label)
        if not has_pages:
            errors.append("Classical book record requires page_numbers or printed_page_label.")
    else:
        if not (record.document_storage_uri or record.locator_value):
            errors.append("Non-book record requires document_storage_uri or locator_value.")

    if record.translation_verified and not (
        record.indonesian_translation and record.indonesian_translation.strip()
    ):
        errors.append("translation_verified cannot be True when indonesian_translation is empty.")

    if record.license_status != LicenseStatus.APPROVED.value:
        errors.append(
            f"license_status is '{record.license_status}'; explicit 'approved' license is required for import."
        )
    if record.metadata_only:
        errors.append("metadata_only record is restricted from full passage text import.")

    return errors


_GATE_FIELDS: tuple[str, ...] = (
    "source_metadata_verified",
    "text_transcription_verified",
    "translation_verified",
    "scholarly_attribution_verified",
)

# Editing these fields invalidates an earlier verification: the person who checked
# the old value never approved the new one.
_BIBLIOGRAPHIC_FIELDS: frozenset[str] = frozenset(
    {
        "book_title_arabic",
        "book_title_latin",
        "author_name",
        "edition_identifier",
        "publisher",
        "publication_year",
        "volume_number",
        "printed_page_label",
        "page_numbers",
        "locator_type",
        "locator_value",
    }
)
_INVALIDATED_GATES_BY_FIELD: dict[str, tuple[str, ...]] = {
    **{f: ("source_metadata_verified",) for f in _BIBLIOGRAPHIC_FIELDS},
    "indonesian_translation": ("translation_verified", "scholarly_attribution_verified"),
    "madhhab": ("scholarly_attribution_verified",),
}


def four_eyes_violations(record: IngestionStagingRecord) -> list[str]:
    """Return human-readable violations of the two-person rule (empty when compliant).

    1. Arabic transcription and scholarly attribution must be verified by different people.
    2. Whoever approves publication must not be the person who verified the transcription.
    """
    problems: list[str] = []
    text_by = record.text_transcription_verified_by
    scholar_by = record.scholarly_attribution_verified_by
    if (
        record.text_transcription_verified
        and record.scholarly_attribution_verified
        and text_by
        and text_by == scholar_by
    ):
        problems.append(
            "Pemeriksaan teks Arab dan pemeriksaan isi hukum harus dilakukan oleh dua orang berbeda."
        )
    if record.approved_by and text_by and record.approved_by == text_by:
        problems.append(
            "Yang menyetujui penerbitan harus orang yang berbeda dari pemeriksa teks Arab."
        )
    return problems


class CurationService:
    """Manages ingestion staging records, deduplication, validation, and approval."""

    def __init__(
        self,
        db: Session,
        notifier: TelegramReviewerNotifier | None = None,
    ) -> None:
        self._db = db
        self._repo = IngestionRepository(db)
        self._notifier = notifier or TelegramReviewerNotifier()

    def list_records(
        self,
        *,
        provider: str | None = None,
        source_type: SourceType | None = None,
        staging_status: StagingStatus | None = None,
        license_status: LicenseStatus | None = None,
        limit: int = 50,
        offset: int = 0,
    ) -> tuple[list[IngestionStagingRecord], int]:
        return self._repo.list_records(
            provider=provider,
            source_type=source_type,
            staging_status=staging_status,
            license_status=license_status,
            limit=limit,
            offset=offset,
        )

    def get_record(self, record_id: uuid.UUID) -> IngestionStagingRecord:
        record = self._repo.get_by_id(record_id)
        if record is None:
            raise NotFoundError(f"Staging record '{record_id}' was not found.")
        return record

    def stage_shamela_records(
        self,
        records: list[NormalizedShamelaRecord],
        actor: ActorContext,
        *,
        store_raw_payload: bool = False,
    ) -> tuple[list[IngestionStagingRecord], int, int]:
        """Persist normalized Shamela records into staging with deduplication & safe retry."""
        staged: list[IngestionStagingRecord] = []
        new_count = 0
        dup_count = 0

        for item in records:
            existing = self._repo.get_by_dedup_key(item.dedup_key)
            if existing is not None:
                existing.retry_count += 1
                existing.retrieved_at = item.retrieved_at
                staged.append(existing)
                dup_count += 1
                continue

            page_nums = (
                [int(item.printed_page_label)]
                if item.printed_page_label and item.printed_page_label.isdigit()
                else None
            )
            record = IngestionStagingRecord(
                provider="shamela_mcp",
                source_type=SourceType.CLASSICAL_BOOK.value,
                staging_status=StagingStatus.PENDING.value,
                license_status=LicenseStatus.PENDING.value,
                metadata_only=False,
                original_arabic_text=item.original_arabic_text,
                normalized_search_text=item.normalized_search_text,
                footnotes_text=item.footnotes_text,
                indonesian_translation=item.indonesian_translation,
                book_title_arabic=item.book_title_arabic,
                author_name=item.author_name,
                edition_identifier=item.edition_identifier,
                publisher=item.publisher,
                volume_number=item.volume_number,
                printed_page_label=item.printed_page_label,
                page_numbers_json=page_nums,
                external_source_url=item.source_url,
                external_reference_id=(
                    f"{item.external_book_id}:{item.external_page_id}"
                    if item.external_book_id is not None
                    else None
                ),
                mcp_tool_name=item.mcp_tool_name,
                retrieved_at=item.retrieved_at,
                content_hash=item.content_hash,
                dedup_key=item.dedup_key,
                raw_payload_json=item.raw_payload if store_raw_payload else None,
            )
            record.validation_errors_json = validate_staging_record(record)
            self._repo.add(record)
            staged.append(record)
            new_count += 1

        self._db.add(
            AuditEvent(
                event_type="ingestion.shamela_staged",
                actor_type=actor.actor_type,
                actor_id=actor.actor_id,
                resource_type="ingestion_staging_record",
                request_id=request_id_ctx.get(),
                payload={"new_count": new_count, "duplicate_count": dup_count},
            )
        )
        self._db.commit()
        for rec in staged:
            self._db.refresh(rec)
        return staged, new_count, dup_count

    def create_staging_record(
        self,
        payload: StagingRecordCreate,
        actor: ActorContext,
    ) -> tuple[IngestionStagingRecord, bool]:
        """Create a staging record (idempotent retry on duplicate dedup_key)."""
        content_hash = compute_content_hash(payload.original_arabic_text)
        dedup_key = compute_dedup_key(
            provider=payload.provider,
            content_hash=content_hash,
            locator_value=payload.locator_value or payload.printed_page_label,
        )

        existing = self._repo.get_by_dedup_key(dedup_key)
        if existing is not None:
            existing.retry_count += 1
            self._db.commit()
            self._db.refresh(existing)
            return existing, True

        record = IngestionStagingRecord(
            provider=payload.provider,
            source_type=payload.source_type.value,
            staging_status=StagingStatus.PENDING.value,
            license_status=payload.license_status.value,
            license_evidence=payload.license_evidence,
            metadata_only=payload.metadata_only,
            original_arabic_text=payload.original_arabic_text,
            normalized_search_text=normalize_arabic_search_text(payload.original_arabic_text),
            footnotes_text=payload.footnotes_text,
            indonesian_translation=payload.indonesian_translation,
            book_title_arabic=payload.book_title_arabic,
            book_title_latin=payload.book_title_latin,
            author_name=payload.author_name,
            edition_identifier=payload.edition_identifier,
            publisher=payload.publisher,
            publication_year=payload.publication_year,
            volume_number=payload.volume_number,
            printed_page_label=payload.printed_page_label,
            page_numbers_json=payload.page_numbers,
            document_storage_uri=payload.document_storage_uri,
            document_mime_type=payload.document_mime_type,
            document_checksum_sha256=payload.document_checksum_sha256,
            locator_type=payload.locator_type.value if payload.locator_type else None,
            locator_value=payload.locator_value,
            madhhab=payload.madhhab.value if payload.madhhab else None,
            external_source_url=payload.external_source_url,
            external_reference_id=payload.external_reference_id,
            retrieved_at=datetime.now(UTC),
            content_hash=content_hash,
            dedup_key=dedup_key,
        )
        record.validation_errors_json = validate_staging_record(record)
        self._repo.add(record)
        self._db.add(
            AuditEvent(
                event_type="ingestion.staging_created",
                actor_type=actor.actor_type,
                actor_id=actor.actor_id,
                resource_type="ingestion_staging_record",
                resource_id=str(record.id),
                request_id=request_id_ctx.get(),
                payload={"provider": record.provider, "source_type": record.source_type},
            )
        )
        self._db.commit()
        self._db.refresh(record)
        return record, False

    def update_validation(
        self,
        record_id: uuid.UUID,
        payload: StagingValidationUpdate,
        actor: ActorContext,
    ) -> IngestionStagingRecord:
        record = self.get_record(record_id)
        if record.imported_passage_id is not None:
            raise ConflictError("Cannot modify validation flags after record has been imported.")

        changes = payload.model_dump(exclude_unset=True)
        if "original_arabic_text" in changes or "content_hash" in changes:
            raise ConflictError("original_arabic_text and content_hash are strictly immutable.")

        gate_changes = {k: changes.pop(k) for k in _GATE_FIELDS if k in changes}

        # 1. Apply content edits; any real change resets the gates that vouched for old content.
        invalidated: set[str] = set()
        for field_name, value in changes.items():
            raw = value.value if hasattr(value, "value") else value
            attr = "page_numbers_json" if field_name == "page_numbers" else field_name
            if getattr(record, attr) == raw:
                continue
            setattr(record, attr, raw)
            invalidated.update(_INVALIDATED_GATES_BY_FIELD.get(field_name, ()))
        for gate in invalidated:
            if getattr(record, gate):
                setattr(record, gate, False)
                setattr(record, f"{gate}_by", None)

        # 2. Apply gate changes, recording who set each gate on a False -> True transition.
        for gate, value in gate_changes.items():
            if value is None:
                continue
            if value:
                if gate == "scholarly_attribution_verified" and (
                    UserRole.SCHOLAR_REVIEWER not in actor.roles
                ):
                    raise ConflictError(
                        "Hanya reviewer ilmiah (kyai/ustadz terdaftar) yang boleh menyatakan "
                        "isi hukum dan penisbatan sudah benar."
                    )
                if not getattr(record, gate):
                    setattr(record, gate, True)
                    setattr(record, f"{gate}_by", actor.actor_id)
            else:
                setattr(record, gate, False)
                setattr(record, f"{gate}_by", None)

        violations = four_eyes_violations(record)
        if violations:
            raise ConflictError(" ".join(violations))

        record.validation_errors_json = validate_staging_record(record)
        self._db.add(
            AuditEvent(
                event_type="ingestion.validation_updated",
                actor_type=actor.actor_type,
                actor_id=actor.actor_id,
                resource_type="ingestion_staging_record",
                resource_id=str(record.id),
                request_id=request_id_ctx.get(),
                payload={
                    "updated_fields": list(changes.keys()) + list(gate_changes.keys()),
                    "gates": {
                        gate: {
                            "verified": getattr(record, gate),
                            "by": getattr(record, f"{gate}_by"),
                        }
                        for gate in _GATE_FIELDS
                    },
                    "invalidated_gates": sorted(invalidated),
                },
            )
        )
        self._db.commit()
        self._db.refresh(record)
        return record

    def apply_decision(
        self,
        record_id: uuid.UUID,
        payload: StagingDecisionRequest,
        actor: ActorContext,
    ) -> IngestionStagingRecord:
        record = self.get_record(record_id)
        if record.imported_passage_id is not None:
            raise ConflictError("Cannot change staging decision after record has been imported.")

        validation_errors = validate_staging_record(record)
        record.validation_errors_json = validation_errors

        if payload.decision == StagingStatus.APPROVED:
            if not record.source_metadata_verified or not record.text_transcription_verified:
                raise ConflictError(
                    "Approval requires both source_metadata_verified and text_transcription_verified."
                )
            if record.license_status != LicenseStatus.APPROVED.value:
                raise ConflictError(
                    f"Cannot approve staging record while license_status is '{record.license_status}'."
                )
            if validation_errors:
                raise ConflictError(
                    f"Cannot approve staging record with validation errors: {validation_errors}"
                )
            if record.text_transcription_verified_by == actor.actor_id:
                raise ConflictError(
                    "Aturan dua orang: Anda sudah memeriksa teks Arab item ini, jadi "
                    "persetujuan penerbitan harus dilakukan reviewer lain."
                )
            violations = four_eyes_violations(record)
            if violations:
                raise ConflictError(" ".join(violations))

        record.staging_status = payload.decision.value
        cleaned_notes = payload.notes.strip() if payload.notes and payload.notes.strip() else None
        if payload.decision == StagingStatus.CORRECTION_REQUESTED:
            record.correction_notes = cleaned_notes
        elif payload.decision == StagingStatus.REJECTED:
            if cleaned_notes:
                record.last_error = cleaned_notes
        elif payload.decision == StagingStatus.APPROVED:
            record.last_error = None
        record.approved_by = (
            actor.actor_id if payload.decision == StagingStatus.APPROVED else None
        )

        self._db.add(
            AuditEvent(
                event_type=f"ingestion.staging_{payload.decision.value}",
                actor_type=actor.actor_type,
                actor_id=actor.actor_id,
                resource_type="ingestion_staging_record",
                resource_id=str(record.id),
                request_id=request_id_ctx.get(),
                payload={
                    "decision": payload.decision.value,
                    "approved_by": record.approved_by,
                    "notes": cleaned_notes,
                    "correction_notes": record.correction_notes,
                },
            )
        )
        self._db.commit()
        self._db.refresh(record)

        # Optional, non-authoritative operational notification (never blocks review state)
        self._notifier.notify_staging_decision(
            record_id=record.id,
            decision=payload.decision.value,
            actor_id=actor.actor_id,
            notes=cleaned_notes,
            source_type=record.source_type,
        )
        return record

    def get_audit_history(
        self,
        record_id: uuid.UUID,
    ) -> tuple[IngestionStagingRecord, list[AuditEvent]]:
        """Return chronological audit trail for a staging record and its imported passage."""
        record = self.get_record(record_id)
        conditions = [
            and_(
                AuditEvent.resource_type == "ingestion_staging_record",
                AuditEvent.resource_id == str(record.id),
            )
        ]
        if record.imported_passage_id is not None:
            conditions.append(
                and_(
                    AuditEvent.resource_type == "passage",
                    AuditEvent.resource_id == str(record.imported_passage_id),
                )
            )
        stmt = (
            select(AuditEvent)
            .where(or_(*conditions))
            .order_by(AuditEvent.created_at.asc(), AuditEvent.id.asc())
        )
        events = list(self._db.scalars(stmt).all())
        return record, events
