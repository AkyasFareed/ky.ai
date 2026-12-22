"""Source registry ORM models: sources and documents."""

import uuid

from sqlalchemy import (
    JSON,
    BigInteger,
    CheckConstraint,
    ForeignKey,
    Index,
    String,
    Text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy.types import Uuid

from app.db.base import Base, TimestampMixin, UUIDPrimaryKeyMixin
from app.models.enums import (
    LicenseStatus,
    Madhhab,
    SourceType,
    VerificationStatus,
    sql_enum_values,
)


class Source(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Authoritative registry entry for an Islamic knowledge source."""

    __tablename__ = "sources"
    __table_args__ = (
        CheckConstraint(
            f"source_type IN ({sql_enum_values(SourceType)})",
            name="source_type_valid",
        ),
        CheckConstraint(
            f"license_status IN ({sql_enum_values(LicenseStatus)})",
            name="license_status_valid",
        ),
        CheckConstraint(
            f"verification_status IN ({sql_enum_values(VerificationStatus)})",
            name="verification_status_valid",
        ),
        CheckConstraint(
            f"madhhab IS NULL OR madhhab IN ({sql_enum_values(Madhhab)})",
            name="madhhab_valid",
        ),
        Index("ix_sources_type_license_verif", "source_type", "license_status", "verification_status"),
    )

    name: Mapped[str] = mapped_column(String(255), nullable=False, index=True)
    source_type: Mapped[str] = mapped_column(String(50), nullable=False, index=True)
    institution_or_publisher: Mapped[str | None] = mapped_column(String(255), nullable=True)
    author_or_organization: Mapped[str | None] = mapped_column(String(255), nullable=True)
    madhhab: Mapped[str | None] = mapped_column(String(32), nullable=True, index=True)
    url_or_storage_ref: Mapped[str | None] = mapped_column(Text, nullable=True)
    license_status: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        default=LicenseStatus.PENDING.value,
        index=True,
    )
    license_notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    verification_status: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        default=VerificationStatus.PENDING.value,
        index=True,
    )
    verification_notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    metadata_json: Mapped[dict[str, object] | None] = mapped_column(JSON, nullable=True)

    documents: Mapped[list["Document"]] = relationship(
        back_populates="source",
        passive_deletes=True,
    )


class Document(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Tracked file or digital artifact linked to a registered source.

    A publicly accessible PDF is never assumed licensed; license_status defaults
    to 'pending' and must be explicitly reviewed before publication.
    """

    __tablename__ = "documents"
    __table_args__ = (
        CheckConstraint(
            f"license_status IN ({sql_enum_values(LicenseStatus)})",
            name="license_status_valid",
        ),
        CheckConstraint(
            f"verification_status IN ({sql_enum_values(VerificationStatus)})",
            name="verification_status_valid",
        ),
        CheckConstraint(
            "file_size_bytes IS NULL OR file_size_bytes > 0",
            name="file_size_positive",
        ),
    )

    source_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("sources.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    storage_uri: Mapped[str] = mapped_column(Text, nullable=False)
    mime_type: Mapped[str] = mapped_column(String(100), nullable=False)
    file_size_bytes: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    checksum_sha256: Mapped[str] = mapped_column(String(64), nullable=False, unique=True, index=True)
    original_filename: Mapped[str | None] = mapped_column(String(255), nullable=True)
    license_status: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        default=LicenseStatus.PENDING.value,
        index=True,
    )
    verification_status: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        default=VerificationStatus.PENDING.value,
        index=True,
    )
    metadata_json: Mapped[dict[str, object] | None] = mapped_column(JSON, nullable=True)

    source: Mapped["Source"] = relationship(back_populates="documents")
