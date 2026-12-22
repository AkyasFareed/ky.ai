"""Pydantic schemas for source registry and document metadata validation."""

import uuid
from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.models.enums import LicenseStatus, Madhhab, SourceType, VerificationStatus


class SourceCreate(BaseModel):
    """Payload to register a new Islamic knowledge source."""

    name: str = Field(..., min_length=2, max_length=255)
    source_type: SourceType
    institution_or_publisher: str | None = Field(default=None, max_length=255)
    author_or_organization: str | None = Field(default=None, max_length=255)
    madhhab: Madhhab | None = None
    url_or_storage_ref: str | None = Field(default=None, max_length=2000)
    license_status: LicenseStatus = LicenseStatus.PENDING
    license_notes: str | None = Field(default=None, max_length=2000)
    verification_status: VerificationStatus = VerificationStatus.PENDING
    verification_notes: str | None = Field(default=None, max_length=2000)
    metadata_json: dict[str, Any] | None = None

    @field_validator("name")
    @classmethod
    def validate_name(cls, value: str) -> str:
        cleaned = value.strip()
        if len(cleaned) < 2:
            raise ValueError("Source name must contain at least 2 non-whitespace characters.")
        return cleaned


class SourceUpdate(BaseModel):
    """Partial update payload for a registered source."""

    name: str | None = Field(default=None, min_length=2, max_length=255)
    source_type: SourceType | None = None
    institution_or_publisher: str | None = Field(default=None, max_length=255)
    author_or_organization: str | None = Field(default=None, max_length=255)
    madhhab: Madhhab | None = None
    url_or_storage_ref: str | None = Field(default=None, max_length=2000)
    license_status: LicenseStatus | None = None
    license_notes: str | None = Field(default=None, max_length=2000)
    verification_status: VerificationStatus | None = None
    verification_notes: str | None = Field(default=None, max_length=2000)
    metadata_json: dict[str, Any] | None = None

    @field_validator("name")
    @classmethod
    def validate_name(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        if len(cleaned) < 2:
            raise ValueError("Source name must contain at least 2 non-whitespace characters.")
        return cleaned


class SourcePublicRead(BaseModel):
    """Public-safe representation of an approved, verified source.

    Excludes internal storage references, licensing notes, verification notes,
    and internal metadata.
    """

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str
    source_type: SourceType
    institution_or_publisher: str | None
    author_or_organization: str | None
    madhhab: Madhhab | None
    created_at: datetime
    updated_at: datetime


class SourcePublicListResponse(BaseModel):
    """Paginated list of public-safe sources."""

    items: list[SourcePublicRead]
    total: int
    limit: int
    offset: int


class SourceRead(BaseModel):
    """Full administrative representation of a registered source."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str
    source_type: SourceType
    institution_or_publisher: str | None
    author_or_organization: str | None
    madhhab: Madhhab | None
    url_or_storage_ref: str | None
    license_status: LicenseStatus
    license_notes: str | None
    verification_status: VerificationStatus
    verification_notes: str | None
    metadata_json: dict[str, Any] | None
    created_at: datetime
    updated_at: datetime


class SourceListResponse(BaseModel):
    """Paginated list of sources."""

    items: list[SourceRead]
    total: int
    limit: int
    offset: int


class DocumentMetadataCreate(BaseModel):
    """Validated metadata schema for future document registration."""

    source_id: uuid.UUID
    title: str = Field(..., min_length=2, max_length=255)
    storage_uri: str = Field(..., min_length=3, max_length=2000)
    mime_type: str = Field(..., min_length=3, max_length=100)
    file_size_bytes: int | None = Field(default=None, gt=0)
    checksum_sha256: str = Field(..., pattern=r"^[a-fA-F0-9]{64}$")
    original_filename: str | None = Field(default=None, max_length=255)
    license_status: LicenseStatus = LicenseStatus.PENDING
    verification_status: VerificationStatus = VerificationStatus.PENDING
