"""Comprehensive tests for Sprint 6 Knowledge Ingestion & Reviewer Platform.

All fixtures below use clearly labeled SYNTHETIC test data (never real kitab citations).
"""

import uuid

from fastapi.testclient import TestClient
from pydantic import SecretStr
from sqlalchemy import Engine

from app.core.config import Settings
from app.core.security import ActorContext
from app.db.session import create_session_factory
from app.integrations.notifications.telegram import TelegramReviewerNotifier
from app.models.enums import LicenseStatus, SourceType, StagingStatus
from app.schemas.ingestion import StagingDecisionRequest, StagingRecordCreate
from app.scripts.seed_synthetic_demo import seed_synthetic_demo
from app.services.curation_service import CurationService


def _create_book_staging_payload(arabic: str, *, page: int = 12) -> dict[str, object]:
    return {
        "provider": "manual_curation",
        "source_type": "classical_book",
        "original_arabic_text": arabic,
        "indonesian_translation": "SYNTHETIC: Terjemahan awal menunggu verifikasi.",
        "book_title_arabic": "كتاب اصطناعي للمراجعة",
        "book_title_latin": "SYNTHETIC Review Kitab",
        "author_name": "SYNTHETIC Scholar",
        "edition_identifier": "syn-rev-ed-1",
        "publisher": "SYNTHETIC Press",
        "publication_year": 2025,
        "volume_number": 1,
        "printed_page_label": str(page),
        "page_numbers": [page],
        "madhhab": "shafii",
        "license_status": "pending",
    }


def test_reviewer_queue_correction_workflow_immutability_audit_and_import(
    client: TestClient,
    admin_headers: dict[str, str],
    curator_headers: dict[str, str],
    scholar_headers: dict[str, str],
) -> None:
    original_arabic = "SYNTHETIC: شُرُوطُ التَّيَمُّمِ الصَّعِيدُ الطَّاهِرُ"

    # 1. Create a pending staging record (must remain invisible to public retrieval)
    create_resp = client.post(
        "/api/v1/admin/ingestion/staging",
        json=_create_book_staging_payload(original_arabic, page=33),
        headers=admin_headers,
    )
    assert create_resp.status_code == 201
    record = create_resp.json()
    record_id = record["id"]
    assert record["staging_status"] == "pending"
    assert record["correction_notes"] is None
    assert record["original_arabic_text"] == original_arabic

    # Confirm public retrieval cannot see staged records
    pre_search = client.post(
        "/api/v1/retrieval/search",
        json={"query": "الصعيد الطاهر", "use_semantic": False},
    )
    assert pre_search.status_code == 200
    assert pre_search.json()["evidence_status"] == "insufficient_evidence"
    assert pre_search.json()["total_returned"] == 0

    # 2. Attempting to mutate original_arabic_text via PATCH /validation is rejected (422)
    mutate_resp = client.patch(
        f"/api/v1/admin/ingestion/staging/{record_id}/validation",
        json={"original_arabic_text": "TAMPERED TEXT"},
        headers=admin_headers,
    )
    assert mutate_resp.status_code == 422

    # 3. Request correction with explicit notes -> staging_status becomes correction_requested
    corr_resp = client.post(
        f"/api/v1/admin/ingestion/staging/{record_id}/decision",
        json={
            "decision": "correction_requested",
            "notes": "Please verify printed page number and attach license proof.",
        },
        headers=admin_headers,
    )
    assert corr_resp.status_code == 200
    corr_body = corr_resp.json()
    assert corr_body["staging_status"] == "correction_requested"
    assert (
        corr_body["correction_notes"]
        == "Please verify printed page number and attach license proof."
    )

    # Queue filter by staging_status=correction_requested returns this item
    queue_corr = client.get(
        "/api/v1/admin/ingestion/staging",
        params={"staging_status": "correction_requested"},
        headers=admin_headers,
    )
    assert queue_corr.status_code == 200
    assert queue_corr.json()["total"] == 1
    assert queue_corr.json()["items"][0]["id"] == record_id

    # 4. Five independent verification gates: cannot approve until metadata, transcription, & license pass
    premature_approve = client.post(
        f"/api/v1/admin/ingestion/staging/{record_id}/decision",
        json={"decision": "approved"},
        headers=admin_headers,
    )
    assert premature_approve.status_code == 409

    # Update all 5 independent gates + verified Indonesian translation
    val_resp = client.patch(
        f"/api/v1/admin/ingestion/staging/{record_id}/validation",
        json={
            "source_metadata_verified": True,
            "text_transcription_verified": True,
            "translation_verified": True,
            "license_status": "approved",
            "license_evidence": "SYNTHETIC-LICENSE-PROOF-2026",
            "indonesian_translation": "SYNTHETIC: Syarat tayammum adalah debu suci.",
        },
        headers=curator_headers,
    )
    assert val_resp.status_code == 200
    val_body = val_resp.json()
    assert val_body["original_arabic_text"] == original_arabic
    assert val_body["validation_errors_json"] == []

    # Scholarly attribution is verified by a different, registered scholar
    scholar_resp = client.patch(
        f"/api/v1/admin/ingestion/staging/{record_id}/validation",
        json={"scholarly_attribution_verified": True},
        headers=scholar_headers,
    )
    assert scholar_resp.status_code == 200

    # 5. Approve staging record (by someone other than the transcription verifier)
    approve_resp = client.post(
        f"/api/v1/admin/ingestion/staging/{record_id}/decision",
        json={"decision": "approved", "notes": "All 5 verification gates passed."},
        headers=scholar_headers,
    )
    assert approve_resp.status_code == 200
    assert approve_resp.json()["staging_status"] == "approved"

    # 6. Controlled transactional import into published knowledge base
    import_resp = client.post(
        f"/api/v1/admin/ingestion/staging/{record_id}/import",
        headers=admin_headers,
    )
    assert import_resp.status_code == 200
    import_body = import_resp.json()
    passage_id = import_body["passage_id"]
    assert passage_id is not None

    # 7. Public Living Reference & Retrieval now expose the verified passage
    ref_resp = client.get(f"/api/v1/references/{passage_id}")
    assert ref_resp.status_code == 200
    assert ref_resp.json()["original_arabic_text"] == original_arabic

    post_search = client.post(
        "/api/v1/retrieval/search",
        json={"query": "الصعيد الطاهر", "use_semantic": False},
    )
    assert post_search.status_code == 200
    assert post_search.json()["total_returned"] == 1
    assert post_search.json()["results"][0]["passage_id"] == passage_id

    # 8. Audit history endpoint requires admin auth & returns full chronological trail
    unauth_audit = client.get(f"/api/v1/admin/ingestion/staging/{record_id}/audit")
    assert unauth_audit.status_code in (401, 403)

    audit_resp = client.get(
        f"/api/v1/admin/ingestion/staging/{record_id}/audit",
        headers=admin_headers,
    )
    assert audit_resp.status_code == 200
    audit_body = audit_resp.json()
    assert audit_body["staging_record_id"] == record_id
    assert audit_body["imported_passage_id"] == passage_id
    event_types = [ev["event_type"] for ev in audit_body["items"]]
    assert len(event_types) == 6
    assert set(event_types) == {
        "ingestion.staging_created",
        "ingestion.staging_correction_requested",
        "ingestion.validation_updated",
        "ingestion.staging_approved",
        "ingestion.imported",
    }
    timestamps = [ev["created_at"] for ev in audit_body["items"]]
    assert timestamps == sorted(timestamps)

    # Unknown staging record audit returns 404
    missing_audit = client.get(
        f"/api/v1/admin/ingestion/staging/{uuid.uuid4()}/audit",
        headers=admin_headers,
    )
    assert missing_audit.status_code == 404


def test_reviewer_rejection_transition_records_audit_and_blocks_import(
    client: TestClient,
    admin_headers: dict[str, str],
) -> None:
    create_resp = client.post(
        "/api/v1/admin/ingestion/staging",
        json=_create_book_staging_payload("SYNTHETIC: نص مرفوض للمراجعة", page=44),
        headers=admin_headers,
    )
    assert create_resp.status_code == 201
    record_id = create_resp.json()["id"]

    reject_resp = client.post(
        f"/api/v1/admin/ingestion/staging/{record_id}/decision",
        json={"decision": "rejected", "notes": "Unverifiable edition attribution."},
        headers=admin_headers,
    )
    assert reject_resp.status_code == 200
    assert reject_resp.json()["staging_status"] == "rejected"
    assert reject_resp.json()["last_error"] == "Unverifiable edition attribution."

    # Rejected record cannot be imported
    import_resp = client.post(
        f"/api/v1/admin/ingestion/staging/{record_id}/import",
        headers=admin_headers,
    )
    assert import_resp.status_code == 409

    audit_resp = client.get(
        f"/api/v1/admin/ingestion/staging/{record_id}/audit",
        headers=admin_headers,
    )
    assert audit_resp.status_code == 200
    assert "ingestion.staging_rejected" in [ev["event_type"] for ev in audit_resp.json()["items"]]


def test_telegram_notifier_disabled_by_default_and_non_blocking_on_failure(
    test_engine: Engine,
    test_settings: Settings,
) -> None:
    calls: list[dict[str, object]] = []

    def _fake_post(url: str, **kwargs):
        calls.append({"url": url, "kwargs": kwargs})

        class _Resp:
            status_code = 200

        return _Resp()

    # 1. Disabled by default (no TELEGRAM_BOT_TOKEN / TELEGRAM_CHAT_ID)
    disabled_notifier = TelegramReviewerNotifier(settings=test_settings, http_post=_fake_post)
    assert disabled_notifier.is_enabled is False
    assert (
        disabled_notifier.notify_staging_decision(
            record_id=uuid.uuid4(),
            decision="correction_requested",
            actor_id="reviewer-1",
        )
        is False
    )
    assert calls == []

    # 2. Enabled with mocked HTTP post
    enabled_settings = test_settings.model_copy(
        update={
            "TELEGRAM_BOT_TOKEN": SecretStr("123456:SYNTHETIC-TEST-TOKEN"),
            "TELEGRAM_CHAT_ID": "-100123456789",
        }
    )
    enabled_notifier = TelegramReviewerNotifier(settings=enabled_settings, http_post=_fake_post)
    assert enabled_notifier.is_enabled is True
    assert (
        enabled_notifier.notify_staging_decision(
            record_id=uuid.uuid4(),
            decision="approved",
            actor_id="reviewer-1",
            notes="Verified",
            source_type="classical_book",
        )
        is True
    )
    assert len(calls) == 1
    assert calls[0]["kwargs"]["json"]["chat_id"] == "-100123456789"

    # 3. Unreachable Telegram NEVER blocks or rolls back staging decision
    def _failing_post(url: str, **kwargs):
        raise ConnectionError("Simulated Telegram network outage")

    failing_notifier = TelegramReviewerNotifier(settings=enabled_settings, http_post=_failing_post)
    sf = create_session_factory(test_engine)
    with sf() as session:
        curation = CurationService(session, notifier=failing_notifier)
        actor = ActorContext(actor_type="admin_api_key", actor_id="test-reviewer", roles=("admin",))
        rec, _ = curation.create_staging_record(
            StagingRecordCreate(
                source_type=SourceType.CLASSICAL_BOOK,
                original_arabic_text="SYNTHETIC: نص اختبار تيليجرام",
                book_title_latin="SYNTHETIC Book",
                author_name="SYNTHETIC Author",
                edition_identifier="syn-tg-1",
                printed_page_label="7",
                page_numbers=[7],
                license_status=LicenseStatus.PENDING,
            ),
            actor,
        )
        decided = curation.apply_decision(
            rec.id,
            StagingDecisionRequest(
                decision=StagingStatus.CORRECTION_REQUESTED,
                notes="Check footnote",
            ),
            actor,
        )
        assert decided.staging_status == StagingStatus.CORRECTION_REQUESTED.value
        assert decided.correction_notes == "Check footnote"


def test_synthetic_demo_seeder_is_idempotent_and_explicitly_labeled(
    test_engine: Engine,
) -> None:
    sf = create_session_factory(test_engine)
    with sf() as session:
        first = seed_synthetic_demo(session)
        assert first.passages_created == 2
        assert first.passages_existing == 0
        assert first.staging_created == 3
        assert first.staging_existing == 0

        # Second run creates zero duplicates
        second = seed_synthetic_demo(session)
        assert second.passages_created == 0
        assert second.passages_existing == 2
        assert second.staging_created == 0
        assert second.staging_existing == 3
        assert second.public_passage_ids == first.public_passage_ids
        assert second.staging_record_ids == first.staging_record_ids
