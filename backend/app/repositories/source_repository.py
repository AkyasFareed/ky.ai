"""Repository operations for the sources table."""

import uuid

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.enums import LicenseStatus, Madhhab, SourceType, VerificationStatus
from app.models.source import Source


class SourceRepository:
    """Encapsulates SQLAlchemy persistence for Source records."""

    def __init__(self, db: Session) -> None:
        self._db = db

    def get_by_id(self, source_id: uuid.UUID) -> Source | None:
        return self._db.get(Source, source_id)

    def get_public_by_id(self, source_id: uuid.UUID) -> Source | None:
        stmt = select(Source).where(
            Source.id == source_id,
            Source.license_status == LicenseStatus.APPROVED.value,
            Source.verification_status == VerificationStatus.VERIFIED.value,
        )
        return self._db.scalar(stmt)

    def list_public_sources(
        self,
        *,
        source_type: SourceType | None = None,
        madhhab: Madhhab | None = None,
        limit: int = 50,
        offset: int = 0,
    ) -> tuple[list[Source], int]:
        return self.list_sources(
            source_type=source_type,
            license_status=LicenseStatus.APPROVED,
            verification_status=VerificationStatus.VERIFIED,
            madhhab=madhhab,
            limit=limit,
            offset=offset,
        )

    def list_sources(
        self,
        *,
        source_type: SourceType | None = None,
        license_status: LicenseStatus | None = None,
        verification_status: VerificationStatus | None = None,
        madhhab: Madhhab | None = None,
        limit: int = 50,
        offset: int = 0,
    ) -> tuple[list[Source], int]:
        filters = []
        if source_type is not None:
            filters.append(Source.source_type == source_type.value)
        if license_status is not None:
            filters.append(Source.license_status == license_status.value)
        if verification_status is not None:
            filters.append(Source.verification_status == verification_status.value)
        if madhhab is not None:
            filters.append(Source.madhhab == madhhab.value)

        total_stmt = select(func.count()).select_from(Source).where(*filters)
        total = int(self._db.scalar(total_stmt) or 0)

        items_stmt = (
            select(Source)
            .where(*filters)
            .order_by(Source.created_at.desc(), Source.name.asc())
            .limit(limit)
            .offset(offset)
        )
        items = list(self._db.scalars(items_stmt).all())
        return items, total

    def add(self, source: Source) -> Source:
        self._db.add(source)
        self._db.flush()
        return source
