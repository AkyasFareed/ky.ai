"""Business logic for source registry management with audit trails."""

import uuid

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.exceptions import ConflictError, NotFoundError
from app.core.logging import request_id_ctx
from app.core.security import ActorContext
from app.models.enums import LicenseStatus, Madhhab, SourceType, VerificationStatus
from app.models.source import Source
from app.models.system import AuditEvent
from app.repositories.source_repository import SourceRepository
from app.schemas.source import SourceCreate, SourceUpdate


class SourceService:
    """Coordinates transactional source registry operations and audit logging."""

    def __init__(self, db: Session) -> None:
        self._db = db
        self._repo = SourceRepository(db)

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
        return self._repo.list_sources(
            source_type=source_type,
            license_status=license_status,
            verification_status=verification_status,
            madhhab=madhhab,
            limit=limit,
            offset=offset,
        )

    def list_public_sources(
        self,
        *,
        source_type: SourceType | None = None,
        madhhab: Madhhab | None = None,
        limit: int = 50,
        offset: int = 0,
    ) -> tuple[list[Source], int]:
        return self._repo.list_public_sources(
            source_type=source_type,
            madhhab=madhhab,
            limit=limit,
            offset=offset,
        )

    def get_public_source(self, source_id: uuid.UUID) -> Source:
        source = self._repo.get_public_by_id(source_id)
        if source is None:
            raise NotFoundError(f"Source '{source_id}' was not found.")
        return source

    def get_source(self, source_id: uuid.UUID) -> Source:
        source = self._repo.get_by_id(source_id)
        if source is None:
            raise NotFoundError(f"Source '{source_id}' was not found.")
        return source

    def create_source(self, payload: SourceCreate, actor: ActorContext) -> Source:
        source = Source(
            name=payload.name,
            source_type=payload.source_type.value,
            institution_or_publisher=payload.institution_or_publisher,
            author_or_organization=payload.author_or_organization,
            madhhab=payload.madhhab.value if payload.madhhab else None,
            url_or_storage_ref=payload.url_or_storage_ref,
            license_status=payload.license_status.value,
            license_notes=payload.license_notes,
            verification_status=payload.verification_status.value,
            verification_notes=payload.verification_notes,
            metadata_json=payload.metadata_json,
        )
        try:
            self._repo.add(source)
            self._db.add(
                AuditEvent(
                    event_type="source.created",
                    actor_type=actor.actor_type,
                    actor_id=actor.actor_id,
                    resource_type="source",
                    resource_id=str(source.id),
                    request_id=request_id_ctx.get(),
                    payload={
                        "source_type": source.source_type,
                        "license_status": source.license_status,
                        "verification_status": source.verification_status,
                    },
                )
            )
            self._db.commit()
            self._db.refresh(source)
            return source
        except IntegrityError as exc:
            self._db.rollback()
            raise ConflictError("Source could not be created due to a constraint conflict.") from exc

    def update_source(
        self,
        source_id: uuid.UUID,
        payload: SourceUpdate,
        actor: ActorContext,
    ) -> Source:
        source = self.get_source(source_id)
        changes = payload.model_dump(exclude_unset=True)
        if not changes:
            return source

        updated_fields: list[str] = []
        for field_name, value in changes.items():
            serialized_value = value.value if hasattr(value, "value") else value
            setattr(source, field_name, serialized_value)
            updated_fields.append(field_name)

        try:
            self._db.flush()
            self._db.add(
                AuditEvent(
                    event_type="source.updated",
                    actor_type=actor.actor_type,
                    actor_id=actor.actor_id,
                    resource_type="source",
                    resource_id=str(source.id),
                    request_id=request_id_ctx.get(),
                    payload={"updated_fields": updated_fields},
                )
            )
            self._db.commit()
            self._db.refresh(source)
            return source
        except IntegrityError as exc:
            self._db.rollback()
            raise ConflictError("Source update violated a database constraint.") from exc
