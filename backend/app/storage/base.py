"""Storage provider protocol and page asset metadata structures."""

from dataclasses import dataclass
from datetime import datetime
from typing import Literal, Protocol

AssetType = Literal["image", "pdf_page"]


@dataclass(frozen=True)
class ResolvedPageAsset:
    """Access-controlled delivery descriptor for a scanned book page asset."""

    asset_type: AssetType
    url: str | None
    expires_at: datetime | None
    mime_type: str | None
    width: int | None
    height: int | None
    checksum_sha256: str | None
    available: bool
    access_reason: str | None = None


class StorageProvider(Protocol):
    """Abstract storage provider capable of generating access-controlled URLs."""

    def resolve_access_url(
        self,
        storage_uri: str,
        *,
        expires_in_sec: int,
    ) -> tuple[str | None, datetime | None]:
        """Convert an internal storage URI into a safe, time-limited delivery URL."""
        ...
