"""Pure-Python Cloudflare R2 S3-compatible AWS SigV4 presigned GET URL generator.

Zero external SDK (`boto3`) dependency. Never exposes `R2_SECRET_ACCESS_KEY`.
"""

import hashlib
import hmac
from datetime import UTC, datetime, timedelta
from urllib.parse import quote, urlencode, urlparse

from app.core.config import Settings, get_settings


def _sign(key: bytes, msg: str) -> bytes:
    return hmac.new(key, msg.encode("utf-8"), hashlib.sha256).digest()


def _get_signature_key(secret_key: str, date_stamp: str, region: str, service: str) -> bytes:
    k_date = _sign(f"AWS4{secret_key}".encode(), date_stamp)
    k_region = _sign(k_date, region)
    k_service = _sign(k_region, service)
    return _sign(k_service, "aws4_request")


class R2PresignedStorageProvider:
    """Generates time-limited AWS SigV4 presigned GET URLs for Cloudflare R2."""

    REGION = "auto"
    SERVICE = "s3"

    def __init__(self, settings: Settings | None = None) -> None:
        self._settings = settings or get_settings()

    @staticmethod
    def _extract_object_key(storage_uri: str) -> str | None:
        cleaned = storage_uri.strip()
        if not cleaned or cleaned.startswith(("file://", "/")):
            return None
        for scheme in ("r2://", "s3://", "gs://"):
            if cleaned.startswith(scheme):
                rest = cleaned[len(scheme) :]
                if "/" in rest:
                    return rest.split("/", 1)[1].lstrip("/")
                return None
        if cleaned.startswith(("http://", "https://")):
            return None
        return cleaned.lstrip("/")

    def _resolve_endpoint(self) -> str | None:
        if self._settings.R2_ENDPOINT_URL and self._settings.R2_ENDPOINT_URL.strip():
            return self._settings.R2_ENDPOINT_URL.strip().rstrip("/")
        if self._settings.R2_ACCOUNT_ID and self._settings.R2_ACCOUNT_ID.strip():
            return f"https://{self._settings.R2_ACCOUNT_ID.strip()}.r2.cloudflarestorage.com"
        return None

    def resolve_access_url(
        self,
        storage_uri: str,
        *,
        expires_in_sec: int | None = None,
        now: datetime | None = None,
    ) -> tuple[str | None, datetime | None]:
        cleaned = storage_uri.strip()
        if not cleaned or cleaned.startswith(("file://", "/")):
            return None, None
        if cleaned.startswith("https://"):
            return cleaned, None

        object_key = self._extract_object_key(cleaned)
        endpoint = self._resolve_endpoint()
        bucket = (self._settings.R2_BUCKET_NAME or "").strip()
        access_key = (self._settings.R2_ACCESS_KEY_ID or "").strip()
        secret_obj = self._settings.R2_SECRET_ACCESS_KEY
        secret_key = secret_obj.get_secret_value().strip() if secret_obj is not None else ""

        if not (object_key and endpoint and bucket and access_key and secret_key):
            return None, None

        ttl = max(1, min(604800, expires_in_sec or self._settings.ASSET_URL_TTL_SECONDS))
        ts = now or datetime.now(UTC)
        expires_at = ts + timedelta(seconds=ttl)

        amz_date = ts.strftime("%Y%m%dT%H%M%SZ")
        date_stamp = ts.strftime("%Y%m%d")

        parsed = urlparse(endpoint)
        host = parsed.netloc
        encoded_bucket = quote(bucket, safe="")
        encoded_key = quote(object_key, safe="/~-._")
        canonical_uri = f"/{encoded_bucket}/{encoded_key}"

        credential_scope = f"{date_stamp}/{self.REGION}/{self.SERVICE}/aws4_request"
        query_params = [
            ("X-Amz-Algorithm", "AWS4-HMAC-SHA256"),
            ("X-Amz-Credential", f"{access_key}/{credential_scope}"),
            ("X-Amz-Date", amz_date),
            ("X-Amz-Expires", str(ttl)),
            ("X-Amz-SignedHeaders", "host"),
        ]
        canonical_querystring = urlencode(query_params, quote_via=quote)
        canonical_headers = f"host:{host}\n"
        signed_headers = "host"
        payload_hash = "UNSIGNED-PAYLOAD"

        canonical_request = (
            f"GET\n{canonical_uri}\n{canonical_querystring}\n"
            f"{canonical_headers}\n{signed_headers}\n{payload_hash}"
        )
        canonical_hash = hashlib.sha256(canonical_request.encode("utf-8")).hexdigest()
        string_to_sign = f"AWS4-HMAC-SHA256\n{amz_date}\n{credential_scope}\n{canonical_hash}"
        signing_key = _get_signature_key(secret_key, date_stamp, self.REGION, self.SERVICE)
        signature = hmac.new(
            signing_key,
            string_to_sign.encode("utf-8"),
            hashlib.sha256,
        ).hexdigest()

        final_url = f"{endpoint}{canonical_uri}?{canonical_querystring}&X-Amz-Signature={signature}"
        return final_url, expires_at
