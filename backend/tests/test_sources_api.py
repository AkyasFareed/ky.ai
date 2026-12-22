"""Tests for Source Registry REST API, write protection, and status validation."""

import uuid

from fastapi.testclient import TestClient

from app.core.config import Settings
from app.main import create_app


def test_create_get_list_and_patch_source(
    client: TestClient,
    admin_headers: dict[str, str],
) -> None:
    payload = {
        "name": "Al-Majmu' Sharh al-Muhadhdhab Registry",
        "source_type": "classical_book",
        "institution_or_publisher": "Dar al-Fikr",
        "author_or_organization": "Imam al-Nawawi",
        "madhhab": "shafii",
        "url_or_storage_ref": "s3://internal-private-bucket/majmu.pdf",
        "license_status": "pending",
        "license_notes": "Internal legal review pending.",
        "verification_status": "pending",
        "verification_notes": "Awaiting scholar check.",
        "metadata_json": {"internal_batch": "batch-01"},
    }

    create_resp = client.post("/api/v1/sources", json=payload, headers=admin_headers)
    assert create_resp.status_code == 201
    created = create_resp.json()
    source_id = created["id"]
    assert created["name"] == payload["name"]
    assert created["source_type"] == "classical_book"
    assert created["madhhab"] == "shafii"
    assert created["license_status"] == "pending"
    assert created["verification_status"] == "pending"

    # Pending source MUST NOT be exposed on public endpoints
    assert client.get(f"/api/v1/sources/{source_id}").status_code == 404
    assert client.get("/api/v1/sources").json()["total"] == 0

    # Admin endpoint can inspect pending source and internal metadata
    admin_get = client.get(f"/api/v1/admin/sources/{source_id}", headers=admin_headers)
    assert admin_get.status_code == 200
    assert admin_get.json()["url_or_storage_ref"] == payload["url_or_storage_ref"]
    assert admin_get.json()["license_notes"] == payload["license_notes"]
    assert client.get("/api/v1/admin/sources").status_code == 401

    patch_resp = client.patch(
        f"/api/v1/sources/{source_id}",
        json={
            "license_status": "approved",
            "verification_status": "verified",
            "license_notes": "Public domain classical text; edition clearance verified.",
        },
        headers=admin_headers,
    )
    assert patch_resp.status_code == 200
    updated = patch_resp.json()
    assert updated["license_status"] == "approved"
    assert updated["verification_status"] == "verified"

    # Once approved + verified, source is visible on public endpoints WITHOUT internal fields
    pub_get = client.get(f"/api/v1/sources/{source_id}")
    assert pub_get.status_code == 200
    pub_body = pub_get.json()
    assert pub_body["id"] == source_id
    for forbidden_field in (
        "url_or_storage_ref",
        "license_status",
        "license_notes",
        "verification_status",
        "verification_notes",
        "metadata_json",
    ):
        assert forbidden_field not in pub_body

    list_resp = client.get("/api/v1/sources", params={"source_type": "classical_book"})
    assert list_resp.status_code == 200
    assert list_resp.json()["total"] == 1
    assert list_resp.json()["items"][0]["id"] == source_id


def test_source_write_requires_valid_admin_key(client: TestClient) -> None:
    payload = {"name": "Bahtsul Masail PBNU", "source_type": "bahtsul_masail"}

    no_key = client.post("/api/v1/sources", json=payload)
    assert no_key.status_code == 401
    assert no_key.json()["error"]["code"] == "unauthorized"

    wrong_key = client.post(
        "/api/v1/sources",
        json=payload,
        headers={"X-Admin-API-Key": "wrong-secret"},
    )
    assert wrong_key.status_code == 401


def test_source_write_disabled_when_admin_key_unconfigured(tmp_path) -> None:
    settings = Settings(
        _env_file=None,
        APP_ENV="test",
        DATABASE_URL=f"sqlite+pysqlite:///{tmp_path / 'disabled.db'}",
        ADMIN_API_KEY=None,
    )
    app = create_app(settings_override=settings)
    with TestClient(app) as local_client:
        resp = local_client.post(
            "/api/v1/sources",
            json={"name": "Fatwa MUI", "source_type": "institutional_fatwa"},
            headers={"X-Admin-API-Key": "anything"},
        )
        assert resp.status_code == 403
        assert resp.json()["error"]["code"] == "forbidden"


def test_source_rejects_invalid_license_and_verification_statuses(
    client: TestClient,
    admin_headers: dict[str, str],
) -> None:
    resp = client.post(
        "/api/v1/sources",
        json={
            "name": "Invalid Status Source",
            "source_type": "classical_book",
            "license_status": "auto_public",
            "verification_status": "assumed_true",
        },
        headers=admin_headers,
    )
    assert resp.status_code == 422
    assert resp.json()["error"]["code"] == "validation_error"


def test_get_nonexistent_source_returns_404(client: TestClient) -> None:
    resp = client.get(f"/api/v1/sources/{uuid.uuid4()}")
    assert resp.status_code == 404
    assert resp.json()["error"]["code"] == "not_found"
