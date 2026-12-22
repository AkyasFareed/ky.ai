"""Tests for Book Metadata REST API and source licensing guards."""

import uuid

from fastapi.testclient import TestClient


def test_create_get_and_list_books(
    client: TestClient,
    admin_headers: dict[str, str],
) -> None:
    source_resp = client.post(
        "/api/v1/sources",
        json={
            "name": "Shafi'i Classical Corpus",
            "source_type": "classical_book",
            "madhhab": "shafii",
            "license_status": "approved",
            "verification_status": "verified",
        },
        headers=admin_headers,
    )
    assert source_resp.status_code == 201
    source_id = source_resp.json()["id"]

    book_payload = {
        "source_id": source_id,
        "title_arabic": "منهاج الطالبين وعمدة المفتين",
        "title_latin": "Minhaj al-Talibin wa Umdat al-Muftin",
        "author_arabic": "يحيى بن شرف النووي",
        "author_latin": "Imam al-Nawawi",
        "madhhab": "shafii",
        "original_language": "ar",
        "verification_status": "verified",
    }

    create_resp = client.post("/api/v1/books", json=book_payload, headers=admin_headers)
    assert create_resp.status_code == 201
    book = create_resp.json()
    assert book["title_arabic"] == book_payload["title_arabic"]
    assert book["madhhab"] == "shafii"
    assert book["source_id"] == source_id

    get_resp = client.get(f"/api/v1/books/{book['id']}")
    assert get_resp.status_code == 200
    assert get_resp.json()["title_latin"] == book_payload["title_latin"]
    assert "verification_status" not in get_resp.json()

    list_resp = client.get("/api/v1/books", params={"madhhab": "shafii"})
    assert list_resp.status_code == 200
    assert list_resp.json()["total"] == 1

    # Pending book must be hidden from public endpoints but visible on admin endpoints
    pending_resp = client.post(
        "/api/v1/books",
        json={
            "source_id": source_id,
            "title_arabic": "كتاب قيد المراجعة",
            "title_latin": "Pending Review Book",
            "author_latin": "Author",
            "verification_status": "pending",
        },
        headers=admin_headers,
    )
    assert pending_resp.status_code == 201
    pending_id = pending_resp.json()["id"]
    assert client.get(f"/api/v1/books/{pending_id}").status_code == 404
    assert client.get("/api/v1/books").json()["total"] == 1
    assert (
        client.get(f"/api/v1/admin/books/{pending_id}", headers=admin_headers).status_code == 200
    )


def test_create_book_rejects_unknown_source_id(
    client: TestClient,
    admin_headers: dict[str, str],
) -> None:
    resp = client.post(
        "/api/v1/books",
        json={
            "source_id": str(uuid.uuid4()),
            "title_arabic": "كتاب اختباري",
            "title_latin": "Test Book",
            "author_latin": "Test Author",
        },
        headers=admin_headers,
    )
    assert resp.status_code == 404
    assert resp.json()["error"]["code"] == "not_found"


def test_create_book_rejects_license_rejected_source(
    client: TestClient,
    admin_headers: dict[str, str],
) -> None:
    source_resp = client.post(
        "/api/v1/sources",
        json={
            "name": "Unlicensed Publisher Scan",
            "source_type": "classical_book",
            "license_status": "rejected",
        },
        headers=admin_headers,
    )
    assert source_resp.status_code == 201
    source_id = source_resp.json()["id"]

    resp = client.post(
        "/api/v1/books",
        json={
            "source_id": source_id,
            "title_arabic": "كتاب غير مرخص",
            "title_latin": "Unlicensed Book",
            "author_latin": "Author",
        },
        headers=admin_headers,
    )
    assert resp.status_code == 409
    assert resp.json()["error"]["code"] == "conflict"
