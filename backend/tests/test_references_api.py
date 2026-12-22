"""Tests for Living References read-only API, storage signed URLs, and licensing gates.

All fixtures below use clearly labeled synthetic test data.
"""

import hashlib

from fastapi.testclient import TestClient
from sqlalchemy import Engine

from app.core.config import Settings
from app.db.session import create_session_factory
from app.models.book import Book, Edition, Volume
from app.models.enums import (
    CoordinateSystem,
    LicenseStatus,
    Madhhab,
    SourceType,
    VerificationStatus,
)
from app.models.knowledge import Page, PageAnchor, Passage, PassagePage
from app.models.source import Source
from app.storage.providers import SignedUrlStorageProvider, resolve_public_page_asset


def _seed_synthetic_reference(engine: Engine) -> dict[str, str]:
    sf = create_session_factory(engine)
    with sf() as session:
        approved_src = Source(
            name="SYNTHETIC-TEST-SOURCE-APPROVED",
            source_type=SourceType.CLASSICAL_BOOK.value,
            institution_or_publisher="Synthetic Press",
            author_or_organization="Synthetic Author",
            madhhab=Madhhab.SHAFII.value,
            license_status=LicenseStatus.APPROVED.value,
            verification_status=VerificationStatus.VERIFIED.value,
        )
        restricted_src = Source(
            name="SYNTHETIC-TEST-SOURCE-RESTRICTED",
            source_type=SourceType.CLASSICAL_BOOK.value,
            license_status=LicenseStatus.RESTRICTED.value,
            verification_status=VerificationStatus.VERIFIED.value,
        )
        session.add_all([approved_src, restricted_src])
        session.flush()

        book = Book(
            source_id=approved_src.id,
            title_arabic="نص اختباري للكتاب",
            title_latin="Synthetic Test Book",
            author_latin="Synthetic Author",
            madhhab=Madhhab.SHAFII.value,
            verification_status=VerificationStatus.VERIFIED.value,
        )
        restricted_book = Book(
            source_id=restricted_src.id,
            title_arabic="كتاب مقيد اختباري",
            title_latin="Synthetic Restricted Book",
            author_latin="Synthetic Author",
            verification_status=VerificationStatus.VERIFIED.value,
        )
        session.add_all([book, restricted_book])
        session.flush()

        edition = Edition(
            book_id=book.id,
            edition_identifier="synthetic-ed-1",
            edition_fingerprint=hashlib.sha256(b"syn-ed-1").hexdigest(),
            publisher="Synthetic Press",
            publication_year=2025,
            license_status=LicenseStatus.APPROVED.value,
            verification_status=VerificationStatus.VERIFIED.value,
        )
        restricted_ed = Edition(
            book_id=restricted_book.id,
            edition_identifier="synthetic-ed-restricted",
            edition_fingerprint=hashlib.sha256(b"syn-ed-r").hexdigest(),
            publisher="Restricted Press",
            license_status=LicenseStatus.RESTRICTED.value,
            verification_status=VerificationStatus.VERIFIED.value,
        )
        session.add_all([edition, restricted_ed])
        session.flush()

        vol = Volume(edition_id=edition.id, volume_number=1, page_count=100)
        r_vol = Volume(edition_id=restricted_ed.id, volume_number=1, page_count=50)
        session.add_all([vol, r_vol])
        session.flush()

        # Page 10 with HTTPS scan asset; Page 11 without scan asset (tests missing asset behavior)
        page_10 = Page(
            edition_id=edition.id,
            volume_id=vol.id,
            page_number=10,
            printed_page_label="10",
            image_uri="https://cdn.example.org/synthetic/p10.webp",
            image_width=1200,
            image_height=1800,
            image_mime_type="image/webp",
        )
        page_11 = Page(
            edition_id=edition.id,
            volume_id=vol.id,
            page_number=11,
            printed_page_label="11",
            image_uri=None,
        )
        r_page = Page(
            edition_id=restricted_ed.id,
            volume_id=r_vol.id,
            page_number=1,
            image_uri="https://cdn.example.org/restricted/p1.webp",
        )
        session.add_all([page_10, page_11, r_page])
        session.flush()

        prev_p = Passage(
            source_id=approved_src.id,
            edition_id=edition.id,
            volume_id=vol.id,
            page_id=page_10.id,
            original_arabic_text="فقرة سابقة اختبارية",
            normalized_search_text="فقرة سابقة اختبارية",
            text_transcription_verified=True,
            scholarly_attribution_verified=True,
            verification_status=VerificationStatus.VERIFIED.value,
            content_hash=hashlib.sha256(b"syn-prev").hexdigest(),
        )
        main_p = Passage(
            source_id=approved_src.id,
            edition_id=edition.id,
            volume_id=vol.id,
            page_id=page_10.id,
            original_arabic_text="فقرة رئيسية اختبارية تمتد لصفحتين",
            normalized_search_text="فقرة رئيسية اختبارية تمتد لصفحتين",
            indonesian_translation="Terjemahan sintetis terverifikasi.",
            translation_verification_status=VerificationStatus.VERIFIED.value,
            text_transcription_verified=True,
            scholarly_attribution_verified=True,
            verification_status=VerificationStatus.VERIFIED.value,
            madhhab=Madhhab.SHAFII.value,
            content_hash=hashlib.sha256(b"syn-main").hexdigest(),
        )
        next_p = Passage(
            source_id=approved_src.id,
            edition_id=edition.id,
            volume_id=vol.id,
            page_id=page_11.id,
            original_arabic_text="فقرة لاحقة اختبارية",
            normalized_search_text="فقرة لاحقة اختبارية",
            indonesian_translation="Terjemahan belum diverifikasi.",
            translation_verification_status=VerificationStatus.PENDING.value,
            text_transcription_verified=True,
            scholarly_attribution_verified=True,
            verification_status=VerificationStatus.VERIFIED.value,
            content_hash=hashlib.sha256(b"syn-next").hexdigest(),
        )
        pending_p = Passage(
            source_id=approved_src.id,
            edition_id=edition.id,
            volume_id=vol.id,
            page_id=page_10.id,
            original_arabic_text="فقرة غير مراجعة",
            normalized_search_text="فقرة غير مراجعة",
            text_transcription_verified=True,
            scholarly_attribution_verified=False,
            verification_status=VerificationStatus.PENDING.value,
            content_hash=hashlib.sha256(b"syn-pending").hexdigest(),
        )
        r_p = Passage(
            source_id=restricted_src.id,
            edition_id=restricted_ed.id,
            volume_id=r_vol.id,
            page_id=r_page.id,
            original_arabic_text="فقرة مقيدة اختبارية",
            normalized_search_text="فقرة مقيدة اختبارية",
            text_transcription_verified=True,
            scholarly_attribution_verified=True,
            verification_status=VerificationStatus.VERIFIED.value,
            content_hash=hashlib.sha256(b"syn-restricted").hexdigest(),
        )
        session.add_all([prev_p, main_p, next_p, pending_p, r_p])
        session.flush()

        main_p.previous_passage_id = prev_p.id
        main_p.next_passage_id = next_p.id

        pp_10 = PassagePage(
            passage_id=main_p.id,
            page_id=page_10.id,
            edition_id=edition.id,
            volume_id=vol.id,
            page_order=1,
            sequence_on_page=2,
        )
        pp_11 = PassagePage(
            passage_id=main_p.id,
            page_id=page_11.id,
            edition_id=edition.id,
            volume_id=vol.id,
            page_order=2,
            sequence_on_page=1,
        )
        session.add_all([pp_10, pp_11])
        session.flush()

        # One verified anchor + one pending anchor (pending must NOT be exposed publicly)
        verified_anchor = PageAnchor(
            passage_page_id=pp_10.id,
            page_id=page_10.id,
            passage_id=main_p.id,
            coordinate_system=CoordinateSystem.NORMALIZED_0_1.value,
            x=0.1,
            y=0.2,
            width=0.75,
            height=0.15,
            verification_status=VerificationStatus.VERIFIED.value,
        )
        pending_anchor = PageAnchor(
            passage_page_id=pp_10.id,
            page_id=page_10.id,
            passage_id=main_p.id,
            coordinate_system=CoordinateSystem.NORMALIZED_0_1.value,
            x=0.1,
            y=0.4,
            width=0.5,
            height=0.1,
            verification_status=VerificationStatus.PENDING.value,
        )
        session.add_all([verified_anchor, pending_anchor])
        session.commit()

        return {
            "main_id": str(main_p.id),
            "pending_id": str(pending_p.id),
            "restricted_id": str(r_p.id),
            "page_10_id": str(page_10.id),
            "restricted_page_id": str(r_page.id),
        }


def test_living_references_endpoints_multipage_context_and_filtering(
    client: TestClient,
    test_engine: Engine,
) -> None:
    ids = _seed_synthetic_reference(test_engine)

    # 1. Verified & approved passage returns full Living Reference payload
    resp = client.get(f"/api/v1/references/{ids['main_id']}")
    assert resp.status_code == 200
    body = resp.json()
    assert body["indonesian_translation"] == "Terjemahan sintetis terverifikasi."
    assert body["verification"]["license_approved"] is True
    assert body["verification"]["translation_verified"] is True
    assert len(body["pages"]) == 2
    assert [p["page_order"] for p in body["pages"]] == [1, 2]
    # Page 10 has licensed asset + ONLY the 1 verified anchor (pending anchor excluded)
    assert body["pages"][0]["asset"]["available"] is True
    assert len(body["pages"][0]["anchors"]) == 1
    # Page 11 has missing scan asset and 0 anchors (no fabrication)
    assert body["pages"][1]["asset"] is None
    assert body["pages"][1]["anchors"] == []

    # 2. /pages endpoint
    pages_resp = client.get(f"/api/v1/references/{ids['main_id']}/pages")
    assert pages_resp.status_code == 200
    assert pages_resp.json()["total_pages"] == 2

    # 3. /context endpoint returns prev/current/next and strips unverified translation on next_p
    ctx_resp = client.get(f"/api/v1/references/{ids['main_id']}/context")
    assert ctx_resp.status_code == 200
    ctx = ctx_resp.json()
    assert len(ctx["previous_passages"]) == 1
    assert len(ctx["next_passages"]) == 1
    assert ctx["next_passages"][0]["indonesian_translation"] is None
    assert ctx["next_passages"][0]["translation_verified"] is False

    # 4. /pages/{page_id} endpoint
    pg_resp = client.get(f"/api/v1/references/pages/{ids['page_10_id']}")
    assert pg_resp.status_code == 200
    assert len(pg_resp.json()["passages"]) == 1

    # 5. Pending and restricted passages/pages MUST return 404 publicly
    assert client.get(f"/api/v1/references/{ids['pending_id']}").status_code == 404
    assert client.get(f"/api/v1/references/{ids['restricted_id']}").status_code == 404
    assert client.get(f"/api/v1/references/pages/{ids['restricted_page_id']}").status_code == 404


def test_storage_signed_urls_and_restricted_asset_protection() -> None:
    settings = Settings(
        _env_file=None,
        DATABASE_URL="sqlite+pysqlite:///:memory:",
        ASSET_CDN_BASE_URL="https://assets.ky.ai",
        ASSET_SIGNING_SECRET="test-signing-secret-value",
        ASSET_URL_TTL_SECONDS=120,
    )
    provider = SignedUrlStorageProvider(settings=settings)

    # S3 object URI converts to time-limited signed HTTPS URL without exposing bucket or secret
    signed_url, expires_at = provider.resolve_access_url("s3://private-bucket/scans/v1/p10.webp")
    assert signed_url is not None
    assert signed_url.startswith("https://assets.ky.ai/scans/v1/p10.webp?")
    assert "sig=" in signed_url and "exp=" in signed_url
    assert "test-signing-secret-value" not in signed_url
    assert "private-bucket" not in signed_url
    assert expires_at is not None

    # Local filesystem paths are never exposed
    assert provider.resolve_access_url("file:///etc/passwd") == (None, None)
    assert provider.resolve_access_url("/var/data/scan.png") == (None, None)

    # Restricted source asset is blocked even with a valid URL
    blocked = resolve_public_page_asset(
        image_uri="s3://private-bucket/scans/v1/p10.webp",
        mime_type="image/webp",
        width=1200,
        height=1800,
        checksum_sha256=None,
        source_license_status=LicenseStatus.RESTRICTED.value,
        source_verification_status=VerificationStatus.VERIFIED.value,
        provider=provider,
    )
    assert blocked is None
