"""Repository operations for ingestion_staging_records."""

import uuid

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.enums import LicenseStatus, SourceType, StagingStatus
from app.models.ingestion import IngestionStagingRecord


class IngestionRepository:
    """Encapsulates SQLAlchemy persistence for IngestionStagingRecord."""

    def __init__(self, db: Session) -> None:
        self._db = db

    def get_by_id(self, record_id: uuid.UUID) -> IngestionStagingRecord | None:
        return self._db.get(IngestionStagingRecord, record_id)

    def get_by_dedup_key(self, dedup_key: str) -> IngestionStagingRecord | None:
        stmt = select(IngestionStagingRecord).where(
            IngestionStagingRecord.dedup_key == dedup_key
        )
        return self._db.scalar(stmt)

    def list_records(
        self,
        *,
        provider: str | None = None,
        source_type: SourceType | None = None,
        staging_status: StagingStatus | None = None,
        license_status: LicenseStatus | None = None,
        limit: int = 50,
        offset: int = 0,
    ) -> tuple[list[IngestionStagingRecord], int]:
        filters = []
        if provider is not None:
            filters.append(IngestionStagingRecord.provider == provider)
        if source_type is not None:
            filters.append(IngestionStagingRecord.source_type == source_type.value)
        if staging_status is not None:
            filters.append(IngestionStagingRecord.staging_status == staging_status.value)
        if license_status is not None:
            filters.append(IngestionStagingRecord.license_status == license_status.value)

        total_stmt = select(func.count()).select_from(IngestionStagingRecord).where(*filters)
        total = int(self._db.scalar(total_stmt) or 0)

        items_stmt = (
            select(IngestionStagingRecord)
            .where(*filters)
            .order_by(IngestionStagingRecord.created_at.desc())
            .limit(limit)
            .offset(offset)
        )
        items = list(self._db.scalars(items_stmt).all())
        return items, total

    def add(self, record: IngestionStagingRecord) -> IngestionStagingRecord:
        self._db.add(record)
        self._db.flush()
        return record
