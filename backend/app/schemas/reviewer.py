"""Schemas for reviewer accounts and email+password login."""

import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.core.passwords import MIN_PASSWORD_LENGTH

ReviewerRoleLiteral = Literal["admin", "curator", "scholar_reviewer"]


def _normalize_email(value: str) -> str:
    cleaned = value.strip().lower()
    if "@" not in cleaned or cleaned.startswith("@") or cleaned.endswith("@"):
        raise ValueError("Alamat email tidak valid.")
    return cleaned


class LoginRequest(BaseModel):
    email: str = Field(..., min_length=3, max_length=255)
    password: str = Field(..., min_length=1, max_length=256)

    @field_validator("email")
    @classmethod
    def normalize_email(cls, value: str) -> str:
        return _normalize_email(value)


class ReviewerPublicProfile(BaseModel):
    """Reviewer identity safe to show to the reviewer themself and to other reviewers."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    email: str
    display_name: str
    honorific: str | None = None
    institution: str | None = None
    expertise: str | None = None
    role: ReviewerRoleLiteral
    is_active: bool
    last_login_at: datetime | None = None
    conflict_of_interest_statement: str | None = None


class LoginResponse(BaseModel):
    access_token: str
    token_type: Literal["bearer"] = "bearer"
    expires_in: int
    reviewer: ReviewerPublicProfile


class CurrentActorResponse(BaseModel):
    """Who is signed in, so the UI can greet the reviewer and show what they may do."""

    actor_id: str
    actor_type: str
    display_name: str | None = None
    roles: list[str]
    can_verify_scholarly_attribution: bool
    reviewer: ReviewerPublicProfile | None = None


class ReviewerCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    email: str = Field(..., min_length=3, max_length=255)
    display_name: str = Field(..., min_length=1, max_length=255)
    honorific: str | None = Field(default=None, max_length=64)
    institution: str | None = Field(default=None, max_length=255)
    expertise: str | None = Field(default=None, max_length=255)
    role: ReviewerRoleLiteral
    password: str = Field(..., min_length=MIN_PASSWORD_LENGTH, max_length=256)
    conflict_of_interest_statement: str | None = None

    @field_validator("email")
    @classmethod
    def normalize_email(cls, value: str) -> str:
        return _normalize_email(value)

    @field_validator("display_name")
    @classmethod
    def strip_name(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("Nama tidak boleh kosong.")
        return value.strip()


class ReviewerUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    display_name: str | None = Field(default=None, min_length=1, max_length=255)
    honorific: str | None = Field(default=None, max_length=64)
    institution: str | None = Field(default=None, max_length=255)
    expertise: str | None = Field(default=None, max_length=255)
    role: ReviewerRoleLiteral | None = None
    is_active: bool | None = None
    password: str | None = Field(default=None, min_length=MIN_PASSWORD_LENGTH, max_length=256)
    conflict_of_interest_statement: str | None = None


class ReviewerListResponse(BaseModel):
    items: list[ReviewerPublicProfile]
    total: int


class ReviewerDirectoryEntry(BaseModel):
    """Minimal identity (no email) so reviewers can see who verified what."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    actor_id: str
    display_name: str
    honorific: str | None = None
    institution: str | None = None
    role: ReviewerRoleLiteral
    is_active: bool


class ReviewerDirectoryResponse(BaseModel):
    items: list[ReviewerDirectoryEntry]
