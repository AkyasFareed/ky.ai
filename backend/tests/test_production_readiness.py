"""Comprehensive Sprint 8 production readiness & security hardening tests."""

from datetime import UTC, datetime, timedelta

import jwt
import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr, ValidationError

from app.core.config import Settings
from app.core.metrics import metrics_registry
from app.main import create_app
from app.models.enums import LicenseStatus, VerificationStatus
from app.storage.providers import resolve_public_page_asset
from app.storage.r2_provider import R2PresignedStorageProvider

_TEST_JWT_SECRET = "synthetic-test-jwt-secret-key-32bytes-minimum!"


def _make_jwt(
    *,
    sub: str = "reviewer-42",
    role: str = "admin",
    exp_delta_sec: int = 300,
    secret: str = _TEST_JWT_SECRET,
) -> str:
    now = datetime.now(UTC)
    payload = {
        "sub": sub,
        "role": role,
        "iat": int(now.timestamp()),
        "exp": int((now + timedelta(seconds=exp_delta_sec)).timestamp()),
    }
    return jwt.encode(payload, secret, algorithm="HS256")


def test_production_rejects_static_admin_api_key(tmp_path) -> None:
    with pytest.raises(ValidationError, match="ALLOW_STATIC_ADMIN_KEY"):
        Settings(
            APP_ENV="production",
            DEBUG=False,
            ALLOW_STATIC_ADMIN_KEY=True,
            DATABASE_URL=f"sqlite+pysqlite:///{tmp_path / 'prod.db'}",
            CORS_ORIGINS=["https://ky.ai"],
        )


def test_jwt_hs256_auth_rbac_and_admin_metrics(tmp_path) -> None:
    metrics_registry.reset()
    settings = Settings(
        APP_ENV="test",
        DATABASE_URL=f"sqlite+pysqlite:///{tmp_path / 'jwt_test.db'}",
        CORS_ORIGINS=["http://localhost:3000"],
        ALLOW_STATIC_ADMIN_KEY=False,
        JWT_SECRET_KEY=SecretStr(_TEST_JWT_SECRET),
    )
    app = create_app(settings_override=settings)

    with TestClient(app) as client:
        # 1. Static admin key rejected when ALLOW_STATIC_ADMIN_KEY=False
        static_resp = client.get(
            "/api/v1/admin/metrics",
            headers={"X-Admin-API-Key": "anything"},
        )
        assert static_resp.status_code == 401

        # 2. Invalid signature -> 401
        bad_token = _make_jwt(secret="wrong-secret-key-at-least-32-bytes-long!")
        bad_resp = client.get(
            "/api/v1/admin/metrics",
            headers={"Authorization": f"Bearer {bad_token}"},
        )
        assert bad_resp.status_code == 401

        # 3. Expired token -> 401
        expired_token = _make_jwt(exp_delta_sec=-60)
        exp_resp = client.get(
            "/api/v1/admin/metrics",
            headers={"Authorization": f"Bearer {expired_token}"},
        )
        assert exp_resp.status_code == 401

        # 4. public_user role -> 403 Forbidden
        public_token = _make_jwt(sub="user-1", role="public_user")
        pub_resp = client.get(
            "/api/v1/admin/metrics",
            headers={"Authorization": f"Bearer {public_token}"},
        )
        assert pub_resp.status_code == 403

        # 5. scholar_reviewer role -> 403 on admin-only /metrics, but allowed on admin review routes
        reviewer_token = _make_jwt(sub="ustadz-1", role="scholar_reviewer")
        rev_metrics = client.get(
            "/api/v1/admin/metrics",
            headers={"Authorization": f"Bearer {reviewer_token}"},
        )
        assert rev_metrics.status_code == 403

        # 6. admin role -> 200 on /api/v1/admin/metrics with tracked auth_failures & request counts
        admin_token = _make_jwt(sub="admin-1", role="admin")
        ok_resp = client.get(
            "/api/v1/admin/metrics",
            headers={"Authorization": f"Bearer {admin_token}"},
        )
        assert ok_resp.status_code == 200
        snap = ok_resp.json()
        assert snap["requests_total"] >= 5
        assert snap["auth_failures"] >= 5
        assert "domains" in snap
        assert "retrieval" in snap["domains"]


def test_r2_sigv4_presigned_url_and_license_gate(tmp_path) -> None:
    secret_value = "r2-super-secret-access-key-do-not-leak"
    settings = Settings(
        APP_ENV="test",
        DATABASE_URL=f"sqlite+pysqlite:///{tmp_path / 'r2_test.db'}",
        STORAGE_PROVIDER="r2",
        R2_ACCOUNT_ID="acct123456",
        R2_BUCKET_NAME="ky-ai-scans",
        R2_ACCESS_KEY_ID="AKIA_TEST_R2_KEY",
        R2_SECRET_ACCESS_KEY=SecretStr(secret_value),
        ASSET_URL_TTL_SECONDS=300,
    )
    provider = R2PresignedStorageProvider(settings)
    fixed_now = datetime(2026, 12, 22, 12, 0, 0, tzinfo=UTC)

    url, expires_at = provider.resolve_access_url(
        "r2://ky-ai-scans/editions/shafii/page-001.png",
        now=fixed_now,
    )
    assert url is not None
    assert expires_at == fixed_now + timedelta(seconds=300)
    assert url.startswith("https://acct123456.r2.cloudflarestorage.com/ky-ai-scans/editions/shafii/page-001.png?")
    assert "X-Amz-Algorithm=AWS4-HMAC-SHA256" in url
    assert "X-Amz-Credential=AKIA_TEST_R2_KEY%2F20261222%2Fauto%2Fs3%2Faws4_request" in url
    assert "X-Amz-Date=20261222T120000Z" in url
    assert "X-Amz-Expires=300" in url
    assert "X-Amz-SignedHeaders=host" in url
    assert "X-Amz-Signature=" in url
    # Secret key must NEVER appear in the generated URL
    assert secret_value not in url

    # Wiring through resolve_public_page_asset respects licensing gates
    approved_asset = resolve_public_page_asset(
        image_uri="r2://ky-ai-scans/editions/shafii/page-001.png",
        mime_type="image/png",
        width=1200,
        height=1800,
        checksum_sha256="a" * 64,
        source_license_status=LicenseStatus.APPROVED.value,
        source_verification_status=VerificationStatus.VERIFIED.value,
        settings=settings,
    )
    assert approved_asset is not None
    assert approved_asset.available is True
    assert approved_asset.url is not None
    assert "X-Amz-Signature=" in approved_asset.url

    restricted_asset = resolve_public_page_asset(
        image_uri="r2://ky-ai-scans/editions/shafii/page-001.png",
        mime_type="image/png",
        width=1200,
        height=1800,
        checksum_sha256="a" * 64,
        source_license_status=LicenseStatus.RESTRICTED.value,
        source_verification_status=VerificationStatus.VERIFIED.value,
        settings=settings,
    )
    assert restricted_asset is None


def test_rate_limiter_returns_429_with_retry_after_and_security_headers(tmp_path) -> None:
    settings = Settings(
        APP_ENV="test",
        DATABASE_URL=f"sqlite+pysqlite:///{tmp_path / 'rl_test.db'}",
        RATE_LIMIT_ENABLED=True,
        RATE_LIMIT_REQUESTS_PER_MINUTE=2,
        RATE_LIMIT_WRITE_PER_MINUTE=2,
    )
    app = create_app(settings_override=settings)

    with TestClient(app) as client:
        # Health endpoint is exempt from rate limiting and carries security headers
        for _ in range(3):
            h = client.get("/health")
            assert h.status_code == 200
            assert h.headers["X-Content-Type-Options"] == "nosniff"
            assert h.headers["X-Frame-Options"] == "DENY"
            assert "Referrer-Policy" in h.headers
            assert "Permissions-Policy" in h.headers

        # Non-exempt read endpoint hits 429 on 3rd request within window
        r1 = client.get("/api/v1/nonexistent-rate-limit-probe")
        r2 = client.get("/api/v1/nonexistent-rate-limit-probe")
        r3 = client.get("/api/v1/nonexistent-rate-limit-probe")
        assert r1.status_code == 404
        assert r2.status_code == 404
        assert r3.status_code == 429
        assert int(r3.headers["Retry-After"]) >= 1
        assert r3.json()["error"]["code"] == "rate_limit_exceeded"
        assert r3.headers["X-Content-Type-Options"] == "nosniff"
