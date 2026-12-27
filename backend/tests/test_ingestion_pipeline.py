"""Tests for ingestion staging, licensing, curation validation, importer, and audit events."""

import hashlib

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine, func, select

from app.core.security import ActorContext
from app.db.session import create_session_factory
from app.models.enums import (
    LicenseStatus,
    LocatorType,
    Madhhab,
    SourceType,
    StagingStatus,
    UserRole,
)
from app.models.ingestion import IngestionStagingRecord
from app.models.knowledge import Passage, PassagePage
from app.models.source import Source
from app.models.system import AuditEvent
from app.services.importer_service import KnowledgeImporterService


def test_ingestion_endpoints_require_admin_auth(client: TestClient) -> None:
    assert client.get("/api/v1/admin/ingestion/staging").status_code == 401
    assert client.get("/api/v1/admin/ingestion/shamela/status").status_code == 401
    assert (
        client.post(
            "/api/v1/admin/ingestion/staging",
            json={"source_type": "classical_book", "original_arabic_text": "نص"},
        ).status_code
        == 401
    )


def test_staging_dedup_licensing_curation_and_multipage_import(
    client: TestClient,
    admin_headers: dict[str, str],
    scholar_headers: dict[str, str],
    test_engine: Engine,
) -> None:
    # 1. Stage a multi-page classical book candidate
    payload = {
        "provider": "shamela_mcp",
        "source_type": "classical_book",
        "original_arabic_text": "شُرُوطُ الصَّلَاةِ خَمْسَةٌ",
        "indonesian_translation": "Syarat-syarat shalat ada lima.",
        "book_title_arabic": "منهاج الطالبين",
        "book_title_latin": "Minhaj al-Talibin",
        "author_name": "Imam al-Nawawi",
        "edition_identifier": "dar-minhaj-2005",
        "publisher": "Dar al-Minhaj",
        "publication_year": 2005,
        "volume_number": 1,
        "printed_page_label": "12-13",
        "page_numbers": [12, 13],
        "madhhab": "shafii",
        "external_source_url": "https://shamela.ws/book/9973/12",
    }
    resp1 = client.post("/api/v1/admin/ingestion/staging", json=payload, headers=admin_headers)
    assert resp1.status_code == 201
    record_id = resp1.json()["id"]
    assert resp1.json()["staging_status"] == "pending"
    assert resp1.json()["license_status"] == "pending"

    # 2. Retry same record -> deduplicated (retry_count increments, no duplicate created)
    resp_dup = client.post("/api/v1/admin/ingestion/staging", json=payload, headers=admin_headers)
    assert resp_dup.status_code == 201
    assert resp_dup.json()["id"] == record_id
    assert resp_dup.json()["retry_count"] == 1

    # 3. Staged record MUST NOT appear on public APIs
    assert client.get("/api/v1/sources").json()["total"] == 0
    assert client.get("/api/v1/books").json()["total"] == 0

    # 4. Approval blocked while unverified & unlicensed
    bad_approve = client.post(
        f"/api/v1/admin/ingestion/staging/{record_id}/decision",
        json={"decision": "approved"},
        headers=admin_headers,
    )
    assert bad_approve.status_code == 409

    # 5. Update distinct curation flags + license_status=approved
    val_resp = client.patch(
        f"/api/v1/admin/ingestion/staging/{record_id}/validation",
        json={
            "source_metadata_verified": True,
            "text_transcription_verified": True,
            "translation_verified": True,
            "scholarly_attribution_verified": False,
            "license_status": "approved",
            "license_evidence": "Public domain classical text; edition verified.",
        },
        headers=admin_headers,
    )
    assert val_resp.status_code == 200
    assert val_resp.json()["validation_errors_json"] == []

    # 6. Four-eyes: the actor who verified the Arabic text cannot also approve publication
    self_approve = client.post(
        f"/api/v1/admin/ingestion/staging/{record_id}/decision",
        json={"decision": "approved"},
        headers=admin_headers,
    )
    assert self_approve.status_code == 409
    assert "dua orang" in self_approve.json()["error"]["message"].lower()

    # 7. A second, different reviewer approves; then controlled multi-page import
    app_resp = client.post(
        f"/api/v1/admin/ingestion/staging/{record_id}/decision",
        json={"decision": "approved"},
        headers=scholar_headers,
    )
    assert app_resp.status_code == 200
    assert app_resp.json()["staging_status"] == "approved"

    imp_resp = client.post(
        f"/api/v1/admin/ingestion/staging/{record_id}/import",
        headers=admin_headers,
    )
    assert imp_resp.status_code == 200
    imp = imp_resp.json()
    assert len(imp["page_ids"]) == 2
    # Transcription verified != scholarly attribution verified
    assert imp["details"]["passage_verification_status"] == "pending"
    assert imp["details"]["translation_verification_status"] == "verified"

    # 7. Duplicate import is blocked
    dup_imp = client.post(
        f"/api/v1/admin/ingestion/staging/{record_id}/import",
        headers=admin_headers,
    )
    assert dup_imp.status_code == 409

    # 8. Verify multi-page passage_pages and audit events in DB
    sf = create_session_factory(test_engine)
    with sf() as session:
        links = list(session.scalars(select(PassagePage).order_by(PassagePage.page_order)).all())
        assert [link.page_order for link in links] == [1, 2]

        event_types = set(session.scalars(select(AuditEvent.event_type)).all())
        assert "ingestion.staging_created" in event_types
        assert "ingestion.validation_updated" in event_types
        assert "ingestion.staging_approved" in event_types
        assert "ingestion.imported" in event_types


def test_nonbook_document_import_and_restricted_metadata_only_guard(
    client: TestClient,
    admin_headers: dict[str, str],
    curator_headers: dict[str, str],
    scholar_headers: dict[str, str],
) -> None:
    # 1. Restricted metadata_only record cannot be approved/imported for full passage text
    restricted = client.post(
        "/api/v1/admin/ingestion/staging",
        json={
            "provider": "manual_curation",
            "source_type": "scholarly_article",
            "original_arabic_text": "مقالة محمية بحقوق النشر",
            "locator_type": "article_section",
            "locator_value": "Sec. 3",
            "license_status": "restricted",
            "metadata_only": True,
        },
        headers=admin_headers,
    )
    assert restricted.status_code == 201
    rid = restricted.json()["id"]
    assert (
        client.post(
            f"/api/v1/admin/ingestion/staging/{rid}/import",
            headers=admin_headers,
        ).status_code
        == 409
    )

    # 2. Approved non-book Bahtsul Masail document imports cleanly without fake edition/volume/page
    bm = client.post(
        "/api/v1/admin/ingestion/staging",
        json={
            "provider": "manual_curation",
            "source_type": "bahtsul_masail",
            "original_arabic_text": "قرار لجنة بحث المسائل",
            "indonesian_translation": "Keputusan Lajnah Bahtsul Masail.",
            "publisher": "LBM PBNU",
            "document_storage_uri": "s3://ky-ai-curated/bm-muktamar-34.pdf",
            "document_mime_type": "application/pdf",
            "document_checksum_sha256": hashlib.sha256(b"bm-doc").hexdigest(),
            "locator_type": "decision_number",
            "locator_value": "Muktamar XXXIV No. 05",
            "madhhab": "shafii",
        },
        headers=admin_headers,
    )
    assert bm.status_code == 201
    bm_id = bm.json()["id"]

    # Curator verifies text & metadata; only a registered scholar may verify attribution.
    curator_patch = client.patch(
        f"/api/v1/admin/ingestion/staging/{bm_id}/validation",
        json={
            "source_metadata_verified": True,
            "text_transcription_verified": True,
            "license_status": "approved",
            "license_evidence": "Published open institutional decision.",
        },
        headers=curator_headers,
    )
    assert curator_patch.status_code == 200
    assert curator_patch.json()["text_transcription_verified_by"].startswith("reviewer:")

    curator_scholarly = client.patch(
        f"/api/v1/admin/ingestion/staging/{bm_id}/validation",
        json={"scholarly_attribution_verified": True},
        headers=curator_headers,
    )
    assert curator_scholarly.status_code == 409

    scholar_patch = client.patch(
        f"/api/v1/admin/ingestion/staging/{bm_id}/validation",
        json={"scholarly_attribution_verified": True},
        headers=scholar_headers,
    )
    assert scholar_patch.status_code == 200
    assert (
        scholar_patch.json()["scholarly_attribution_verified_by"]
        != scholar_patch.json()["text_transcription_verified_by"]
    )

    approve = client.post(
        f"/api/v1/admin/ingestion/staging/{bm_id}/decision",
        json={"decision": "approved"},
        headers=scholar_headers,
    )
    assert approve.status_code == 200
    assert approve.json()["approved_by"] == scholar_patch.json()["scholarly_attribution_verified_by"]
    imp = client.post(
        f"/api/v1/admin/ingestion/staging/{bm_id}/import",
        headers=admin_headers,
    )
    assert imp.status_code == 200
    body = imp.json()
    assert body["book_id"] is None
    assert body["edition_id"] is None
    assert body["page_ids"] == []
    assert body["document_id"] is not None
    assert body["details"]["passage_verification_status"] == "verified"


def test_import_transaction_rollback_leaves_no_partial_rows(
    test_engine: Engine,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    sf = create_session_factory(test_engine)
    with sf() as session:
        rec = IngestionStagingRecord(
            provider="manual_curation",
            source_type=SourceType.INSTITUTIONAL_FATWA.value,
            staging_status=StagingStatus.APPROVED.value,
            source_metadata_verified=True,
            text_transcription_verified=True,
            license_status=LicenseStatus.APPROVED.value,
            original_arabic_text="نص فتوى للاختبار",
            normalized_search_text="نص فتوي للاختبار",
            locator_type=LocatorType.FATWA_NUMBER.value,
            locator_value="Fatwa 99/2026",
            madhhab=Madhhab.SHAFII.value,
            content_hash=hashlib.sha256("نص فتوى للاختبار".encode()).hexdigest(),
            dedup_key=hashlib.sha256(b"rollback-test-key").hexdigest(),
        )
        session.add(rec)
        session.commit()
        rec_id = rec.id

        importer = KnowledgeImporterService(session)
        actor = ActorContext(actor_type="admin_api_key", actor_id="test", roles=(UserRole.ADMIN,))

        # Simulate unexpected failure on commit after creating Source + Passage
        def _boom():
            raise RuntimeError("Simulated mid-import database failure")

        monkeypatch.setattr(session, "commit", _boom)
        with pytest.raises(RuntimeError, match="Simulated mid-import"):
            importer.import_staging_record(rec_id, actor)

    with sf() as verify_session:
        assert verify_session.scalar(select(func.count()).select_from(Source)) == 0
        assert verify_session.scalar(select(func.count()).select_from(Passage)) == 0
