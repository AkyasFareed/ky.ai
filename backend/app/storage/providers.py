"""Managed object storage signed-URL provider and licensing access gate."""

import hashlib
import hmac
from datetime import UTC, datetime, timedelta
from urllib.parse import quote, urlencode

from app.core.config import Settings, get_settings
from app.models.enums import LicenseStatus, VerificationStatus
from app.storage.base import AssetType, ResolvedPageAsset, StorageProvider
from app.storage.r2_provider import R2PresignedStorageProvider


class SignedUrlStorageProvider:
    """Generates HMAC-signed time-limited URLs without exposing bucket credentials.

    Private schemes (`s3://`, `gs://`, `r2://`, `file://`, relative keys) are
    never returned raw to clients. If `ASSET_CDN_BASE_URL` and
    `ASSET_SIGNING_SECRET` are configured, object keys are signed into
    time-limited HTTPS URLs.
    """

    def __init__(self, settings: Settings | None = None) -> None:
        self._settings = settings or get_settings()

    @staticmethod
    def _extract_object_key(storage_uri: str) -> str | None:
        cleaned = storage_uri.strip()
        if not cleaned or cleaned.startswith("file://"):
            return None
        for scheme in ("s3://", "gs://", "r2://"):
            if cleaned.startswith(scheme):
                rest = cleaned[len(scheme) :]
                # Strip bucket name, keep object key path
                if "/" in rest:
                    return rest.split("/", 1)[1].lstrip("/")
                return None
        if cleaned.startswith(("http://", "https://")):
            return None
        return cleaned.lstrip("/")

    def resolve_access_url(
        self,
        storage_uri: str,
        *,
        expires_in_sec: int | None = None,
    ) -> tuple[str | None, datetime | None]:
        cleaned = storage_uri.strip()
        if not cleaned:
            return None, None

        # Never expose local filesystem paths to web clients
        if cleaned.startswith(("file://", "/")):
            return None, None

        # Already-public HTTPS URLs (e.g., approved open CDN) can be returned directly
        if cleaned.startswith("https://"):
            return cleaned, None

        object_key = self._extract_object_key(cleaned)
        base_url = (self._settings.ASSET_CDN_BASE_URL or "").strip().rstrip("/")
        secret = self._settings.ASSET_SIGNING_SECRET

        if not object_key or not base_url or secret is None:
            return None, None

        secret_value = secret.get_secret_value().strip()
        if not secret_value:
            return None, None

        ttl = expires_in_sec or self._settings.ASSET_URL_TTL_SECONDS
        expires_at = datetime.now(UTC) + timedelta(seconds=ttl)
        exp_ts = int(expires_at.timestamp())
        canonical = f"{object_key}:{exp_ts}".encode()
        signature = hmac.new(secret_value.encode("utf-8"), canonical, hashlib.sha256).hexdigest()

        encoded_key = quote(object_key, safe="/")
        query = urlencode({"exp": exp_ts, "sig": signature})
        return f"{base_url}/{encoded_key}?{query}", expires_at


def _detect_asset_type(mime_type: str | None, uri: str | None) -> AssetType:
    if (mime_type and "pdf" in mime_type.lower()) or (uri and uri.lower().endswith(".pdf")):
        return "pdf_page"
    return "image"


def resolve_public_page_asset(
    *,
    image_uri: str | None,
    mime_type: str | None,
    width: int | None,
    height: int | None,
    checksum_sha256: str | None,
    source_license_status: str,
    source_verification_status: str,
    edition_license_status: str | None = None,
    document_license_status: str | None = None,
    provider: StorageProvider | None = None,
    settings: Settings | None = None,
) -> ResolvedPageAsset | None:
    """Resolve a scanned page asset only when licensing and verification permit public display."""
    if not image_uri:
        return None

    # Strict licensing & verification gate — restricted/pending/rejected assets are never exposed
    if (
        source_license_status != LicenseStatus.APPROVED.value
        or source_verification_status != VerificationStatus.VERIFIED.value
    ):
        return None
    if edition_license_status is not None and edition_license_status != LicenseStatus.APPROVED.value:
        return None
    if (
        document_license_status is not None
        and document_license_status != LicenseStatus.APPROVED.value
    ):
        return None

    if provider is not None:
        storage: StorageProvider = provider
    else:
        cfg = settings or get_settings()
        storage = (
            R2PresignedStorageProvider(cfg)
            if cfg.STORAGE_PROVIDER == "r2"
            else SignedUrlStorageProvider(cfg)
        )
    signed_url, expires_at = storage.resolve_access_url(image_uri)
    asset_type = _detect_asset_type(mime_type, image_uri)

    return ResolvedPageAsset(
        asset_type=asset_type,
        url=signed_url,
        expires_at=expires_at,
        mime_type=mime_type,
        width=width,
        height=height,
        checksum_sha256=checksum_sha256,
        available=signed_url is not None,
        access_reason=None if signed_url is not None else "asset_delivery_not_configured",
    )
