"""Tests for Public Beta Gap Closure endpoints and Render Blueprint.

All fixtures below use clearly labeled SYNTHETIC test data (never real kitab citations).
"""

import hashlib
from datetime import UTC, datetime, timedelta
from pathlib import Path

import jwt
import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr
from sqlalchemy import Engine

from app.api.v1.ingestion import get_embedding_provider, get_shamela_client
from app.core.config import Settings, get_settings
from app.db.session import create_session_factory, dispose_engine
from app.integrations.shamela.schemas import DiscoveredToolInfo
from app.main import create_app
from app.models.enums import LicenseStatus, Madhhab, SourceType, VerificationStatus
from app.models.knowledge import Passage
from app.models.source import Source
from app.retrieval.embeddings import EmbeddingError, EmbeddingSpec
from app.retrieval.normalization import normalize_arabic_search_text
from app.scripts.seed_synthetic_demo import seed_synthetic_demo

_JWT_SECRET = "synthetic-public-beta-jwt-secret-key-32bytes!"


def _make_jwt(role: str, sub: str = "beta-tester") -> str:
    now = datetime.now(UTC)
    return jwt.encode(
        {
            "sub": sub,
            "role": role,
            "iat": int(now.timestamp()),
            "exp": int((now + timedelta(minutes=10)).timestamp()),
        },
        _JWT_SECRET,
        algorithm="HS256",
    )


class _FakeShamelaOpenClient:
    async def list_tools(self) -> list[DiscoveredToolInfo]:
        return [
            DiscoveredToolInfo(
                name="open_page",
                description="Open a book page by book_id and page_id",
                input_schema={
                    "type": "object",
                    "required": ["book_id", "page_id"],
                    "properties": {
                        "book_id": {"type": "integer"},
                        "page_id": {"type": "integer"},
                        "field": {"type": "string"},
                    },
                },
            )
        ]

    async def call_tool(self, name: str, arguments: dict[str, object]) -> dict[str, object]:
        assert name == "open_page"
        return {
            "sources": [
                {
                    "book_id": arguments["book_id"],
                    "page_id": arguments["page_id"],
                    "book_title": "كتاب تجريبي اصطناعي من الشاملة",
                    "author": "مؤلف اصطناعي",
                    "page": "19",
                    "text": "SYNTHETIC-SHAMELA-OPEN: شُرُوطُ الصَّلَاةِ الطَّهَارَةُ",
                }
            ]
        }


class _FakeBetaEmbeddingProvider:
    def __init__(self, *, fail_on_substring: str | None = None) -> None:
        self._spec = EmbeddingSpec(
            model_name="fake-beta-embed",
            model_version="v1",
            dimensions=4,
        )
        self._fail_on = fail_on_substring
        self.calls = 0

    @property
    def spec(self) -> EmbeddingSpec:
        return self._spec

    def embed_text(self, text: str, *, task_type: str) -> list[float]:
        _ = task_type
        self.calls += 1
        if self._fail_on and self._fail_on in text:
            raise EmbeddingError("Simulated single-passage embedding failure.")
        return [0.5, 0.5, 0.5, 0.5]


def test_shamela_open_page_and_stage_endpoint(
    client: TestClient,
    admin_headers: dict[str, str],
) -> None:
    client.app.dependency_overrides[get_shamela_client] = lambda: _FakeShamelaOpenClient()
    try:
        # 1. Read-only open without staging
        resp = client.post(
            "/api/v1/admin/ingestion/shamela/open",
            json={"book_id": 123, "page_id": 19, "field": "body", "stage_results": False},
            headers=admin_headers,
        )
        assert resp.status_code == 200
        body = resp.json()
        assert body["discovered_tool"] == "open_page"
        assert body["results_count"] == 1
        assert body["staged_new_count"] == 0
        assert body["staged_record_ids"] == []
        assert "شُرُوطُ الصَّلَاةِ" in body["records"][0]["original_arabic_text"]

        # 2. Open + stage into ingestion_staging_records (must stay pending & invisible publicly)
        staged_resp = client.post(
            "/api/v1/admin/ingestion/shamela/open",
            json={"book_id": 123, "page_id": 19, "field": "body", "stage_results": True},
            headers=admin_headers,
        )
        assert staged_resp.status_code == 200
        staged_body = staged_resp.json()
        assert staged_body["staged_new_count"] == 1
        assert len(staged_body["staged_record_ids"]) == 1

        # Public retrieval must NOT see staged Shamela page
        pub_search = client.post(
            "/api/v1/retrieval/search",
            json={"query": "شروط الصلاة الطهارة", "use_semantic": False},
        )
        assert pub_search.status_code == 200
        assert pub_search.json()["total_returned"] == 0
    finally:
        client.app.dependency_overrides.clear()


def test_embeddings_sync_and_admin_stats_with_rbac(
    test_engine: Engine,
    test_settings: Settings,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    sf = create_session_factory(test_engine)
    with sf() as session:
        summary = seed_synthetic_demo(session)
        # Also add one unverified passage that must NOT be counted as public_eligible or embedded
        pending_src = Source(
            name="SYNTHETIC-PENDING-SRC",
            source_type=SourceType.INSTITUTIONAL_FATWA.value,
            license_status=LicenseStatus.PENDING.value,
            verification_status=VerificationStatus.PENDING.value,
        )
        session.add(pending_src)
        session.flush()
        session.add(
            Passage(
                source_id=pending_src.id,
                locator_type="fatwa_number",
                locator_value="SYN-PEND-1",
                original_arabic_text="SYNTHETIC: نص غير موثق",
                normalized_search_text=normalize_arabic_search_text("SYNTHETIC: نص غير موثق"),
                verification_status=VerificationStatus.PENDING.value,
                text_transcription_verified=False,
                scholarly_attribution_verified=False,
                madhhab=Madhhab.SHAFII.value,
                content_hash=hashlib.sha256(b"syn-pending-beta").hexdigest(),
            )
        )
        session.commit()

    jwt_settings = test_settings.model_copy(
        update={
            "ALLOW_STATIC_ADMIN_KEY": False,
            "JWT_SECRET_KEY": SecretStr(_JWT_SECRET),
        }
    )
    get_settings.cache_clear()
    dispose_engine()
    monkeypatch.setenv("DATABASE_URL", test_settings.DATABASE_URL)
    app = create_app(settings_override=jwt_settings)
    fake_provider = _FakeBetaEmbeddingProvider()
    app.dependency_overrides[get_embedding_provider] = lambda: fake_provider

    try:
        with TestClient(app) as client:
            # 1. RBAC checks for /admin/stats and /embeddings/sync
            assert client.get("/api/v1/admin/stats").status_code == 401
            assert (
                client.get(
                    "/api/v1/admin/stats",
                    headers={"Authorization": f"Bearer {_make_jwt('public_user')}"},
                ).status_code
                == 403
            )
            # scholar_reviewer can read /admin/stats, but CANNOT run /embeddings/sync
            reviewer_headers = {"Authorization": f"Bearer {_make_jwt('scholar_reviewer')}"}
            stats_rev = client.get("/api/v1/admin/stats", headers=reviewer_headers)
            assert stats_rev.status_code == 200
            assert (
                client.post(
                    "/api/v1/admin/ingestion/embeddings/sync",
                    json={},
                    headers=reviewer_headers,
                ).status_code
                == 403
            )

            # 2. curator can sync embeddings for the 2 eligible public passages (unverified skipped)
            curator_headers = {"Authorization": f"Bearer {_make_jwt('curator')}"}
            sync1 = client.post(
                "/api/v1/admin/ingestion/embeddings/sync",
                json={"limit": 50},
                headers=curator_headers,
            )
            assert sync1.status_code == 200
            sync1_body = sync1.json()
            assert sync1_body == {
                "model_name": "fake-beta-embed",
                "model_version": "v1",
                "dimensions": 4,
                "updated_count": 2,
                "skipped_count": 0,
                "failed_count": 0,
            }

            # 3. Second sync without force is idempotent (0 updated, 2 skipped)
            sync2 = client.post(
                "/api/v1/admin/ingestion/embeddings/sync",
                json={"passage_ids": [str(pid) for pid in summary.public_passage_ids]},
                headers=curator_headers,
            )
            assert sync2.status_code == 200
            assert sync2.json()["updated_count"] == 0
            assert sync2.json()["skipped_count"] == 2
            assert sync2.json()["failed_count"] == 0

            # 4. Verify /admin/stats reflects real DB counts accurately
            admin_headers = {"Authorization": f"Bearer {_make_jwt('admin')}"}
            stats = client.get("/api/v1/admin/stats", headers=admin_headers)
            assert stats.status_code == 200
            s_body = stats.json()
            assert s_body["sources_total"] == 2
            assert s_body["sources_public_eligible"] == 1
            assert s_body["books_total"] == 2
            assert s_body["passages_total"] == 3
            assert s_body["passages_public_eligible"] == 2
            assert s_body["embeddings_total"] == 2
            assert s_body["staging_by_status"] == {
                "pending": 1,
                "processing": 0,
                "correction_requested": 1,
                "approved": 1,
                "rejected": 0,
            }
            assert s_body["audit_events_total"] >= 4
    finally:
        dispose_engine()
        get_settings.cache_clear()


def test_render_yaml_blueprint_is_valid_and_secret_free() -> None:
    repo_root = Path(__file__).resolve().parents[2]
    render_file = repo_root / "render.yaml"
    assert render_file.is_file()
    content = render_file.read_text(encoding="utf-8")

    # Verify essential production directives
    assert "type: web" in content
    assert "runtime: python" in content
    assert "rootDir: backend" in content
    assert "buildCommand: pip install ." in content
    assert "alembic upgrade head && uvicorn app.main:app" in content
    assert "healthCheckPath: /health" in content
    assert "APP_ENV" in content and "value: production" in content
    assert "ALLOW_STATIC_ADMIN_KEY" in content and 'value: "false"' in content
    assert "DB_SSL_MODE" in content and "value: require" in content

    # Verify secrets use sync: false and zero hardcoded keys
    for secret_key in ("DATABASE_URL", "JWT_SECRET_KEY", "GEMINI_API_KEY", "R2_SECRET_ACCESS_KEY"):
        assert f"key: {secret_key}" in content
    assert "AIza" not in content
    assert "postgres://" not in content
    assert "postgresql://" not in content
