"""Phase 1: reviewer email+password login, live account checks, and the four-eyes rule.

All data below is SYNTHETIC test data.
"""

from fastapi.testclient import TestClient


def _stage(client: TestClient, headers: dict[str, str], arabic: str) -> str:
    resp = client.post(
        "/api/v1/admin/ingestion/staging",
        json={
            "provider": "manual_curation",
            "source_type": "classical_book",
            "original_arabic_text": arabic,
            "indonesian_translation": "SYNTHETIC terjemah",
            "book_title_latin": "SYNTHETIC Kitab",
            "author_name": "SYNTHETIC Mushannif",
            "edition_identifier": "syn-ed-1",
            "printed_page_label": "7",
            "page_numbers": [7],
            "madhhab": "shafii",
        },
        headers=headers,
    )
    assert resp.status_code == 201, resp.text
    return resp.json()["id"]


def test_login_wrong_password_and_unknown_email_share_one_message(
    client: TestClient, make_reviewer
) -> None:
    make_reviewer("curator", "a@example.test")
    bad = client.post(
        "/api/v1/auth/login", json={"email": "a@example.test", "password": "wrong-password"}
    )
    unknown = client.post(
        "/api/v1/auth/login", json={"email": "nobody@example.test", "password": "whatever-123"}
    )
    assert bad.status_code == unknown.status_code == 401
    assert bad.json()["error"]["message"] == unknown.json()["error"]["message"]


def test_me_endpoint_and_deactivation_takes_effect_immediately(
    client: TestClient, make_reviewer, admin_headers: dict[str, str]
) -> None:
    headers = make_reviewer("scholar_reviewer", "kyai2@example.test", "SYNTHETIC KH. Fulan")
    me = client.get("/api/v1/auth/me", headers=headers)
    assert me.status_code == 200
    body = me.json()
    assert body["display_name"] == "SYNTHETIC KH. Fulan"
    assert body["can_verify_scholarly_attribution"] is True

    reviewer_id = body["reviewer"]["id"]
    off = client.patch(
        f"/api/v1/admin/reviewers/{reviewer_id}",
        json={"is_active": False},
        headers=admin_headers,
    )
    assert off.status_code == 200
    # The still-unexpired token is rejected because the DB is the source of truth.
    assert client.get("/api/v1/auth/me", headers=headers).status_code == 401


def test_non_admin_cannot_manage_reviewers(client: TestClient, curator_headers) -> None:
    resp = client.post(
        "/api/v1/admin/reviewers",
        json={
            "email": "x@example.test",
            "display_name": "X",
            "role": "admin",
            "password": "synthetic-password-123",
        },
        headers=curator_headers,
    )
    assert resp.status_code == 403


def test_same_person_cannot_verify_text_and_scholarly_attribution(
    client: TestClient, make_reviewer
) -> None:
    solo = make_reviewer("scholar_reviewer", "solo@example.test")
    rid = _stage(client, solo, "SYNTHETIC: نص للاختبار الأول")
    assert (
        client.patch(
            f"/api/v1/admin/ingestion/staging/{rid}/validation",
            json={"text_transcription_verified": True},
            headers=solo,
        ).status_code
        == 200
    )
    both = client.patch(
        f"/api/v1/admin/ingestion/staging/{rid}/validation",
        json={"scholarly_attribution_verified": True},
        headers=solo,
    )
    assert both.status_code == 409
    assert "dua orang berbeda" in both.json()["error"]["message"]


def test_editing_translation_resets_its_verification(
    client: TestClient, curator_headers, scholar_headers
) -> None:
    rid = _stage(client, curator_headers, "SYNTHETIC: نص للاختبار الثاني")
    client.patch(
        f"/api/v1/admin/ingestion/staging/{rid}/validation",
        json={"translation_verified": True, "text_transcription_verified": True},
        headers=curator_headers,
    )
    client.patch(
        f"/api/v1/admin/ingestion/staging/{rid}/validation",
        json={"scholarly_attribution_verified": True},
        headers=scholar_headers,
    )
    edited = client.patch(
        f"/api/v1/admin/ingestion/staging/{rid}/validation",
        json={"indonesian_translation": "SYNTHETIC terjemah yang diubah"},
        headers=curator_headers,
    )
    assert edited.status_code == 200
    body = edited.json()
    assert body["translation_verified"] is False
    assert body["translation_verified_by"] is None
    # The scholar vouched for the old translation, not the new one.
    assert body["scholarly_attribution_verified"] is False
    # Arabic transcription is untouched by a translation edit.
    assert body["text_transcription_verified"] is True

    # Re-sending an unchanged value does not reset anything.
    same = client.patch(
        f"/api/v1/admin/ingestion/staging/{rid}/validation",
        json={
            "indonesian_translation": "SYNTHETIC terjemah yang diubah",
            "translation_verified": True,
        },
        headers=curator_headers,
    )
    assert same.json()["translation_verified"] is True
