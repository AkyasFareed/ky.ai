"""Reviewer account management and email+password login."""

import uuid
from datetime import UTC, datetime, timedelta

import jwt
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.exceptions import AppError, ConflictError, NotFoundError, UnauthorizedError
from app.core.logging import request_id_ctx
from app.core.metrics import metrics_registry
from app.core.passwords import DUMMY_PASSWORD_HASH, hash_password, verify_password
from app.core.security import REVIEWER_SUBJECT_PREFIX, ActorContext
from app.models.reviewer import Reviewer
from app.models.system import AuditEvent
from app.schemas.reviewer import ReviewerCreate, ReviewerUpdate

_LOGIN_FAILED_MESSAGE = "Email atau kata sandi salah."


class LoginNotConfiguredError(AppError):
    def __init__(self) -> None:
        super().__init__(
            message=(
                "Login reviewer belum diaktifkan di server (JWT_SECRET_KEY dan HS256 "
                "belum dikonfigurasi). Hubungi admin teknis."
            ),
            code="login_not_configured",
            status_code=503,
        )


class ReviewerService:
    def __init__(self, db: Session) -> None:
        self._db = db

    # ----- Queries -----
    def get(self, reviewer_id: uuid.UUID) -> Reviewer:
        reviewer = self._db.get(Reviewer, reviewer_id)
        if reviewer is None:
            raise NotFoundError("Reviewer tidak ditemukan.")
        return reviewer

    def get_by_actor_id(self, actor_id: str) -> Reviewer | None:
        if not actor_id.startswith(REVIEWER_SUBJECT_PREFIX):
            return None
        try:
            return self._db.get(Reviewer, uuid.UUID(actor_id.removeprefix(REVIEWER_SUBJECT_PREFIX)))
        except ValueError:
            return None

    def list_all(self) -> tuple[list[Reviewer], int]:
        items = list(self._db.scalars(select(Reviewer).order_by(Reviewer.display_name)).all())
        total = self._db.scalar(select(func.count()).select_from(Reviewer)) or 0
        return items, int(total)

    # ----- Mutations -----
    def create(self, payload: ReviewerCreate, actor: ActorContext | None) -> Reviewer:
        existing = self._db.scalar(select(Reviewer).where(Reviewer.email == payload.email))
        if existing is not None:
            raise ConflictError("Email ini sudah terdaftar sebagai reviewer.")
        reviewer = Reviewer(
            email=payload.email,
            display_name=payload.display_name,
            honorific=payload.honorific,
            institution=payload.institution,
            expertise=payload.expertise,
            role=payload.role,
            password_hash=hash_password(payload.password),
            is_active=True,
            conflict_of_interest_statement=payload.conflict_of_interest_statement,
        )
        self._db.add(reviewer)
        self._db.flush()
        self._audit("reviewer.created", reviewer, actor, {"role": reviewer.role})
        self._db.commit()
        self._db.refresh(reviewer)
        return reviewer

    def update(
        self, reviewer_id: uuid.UUID, payload: ReviewerUpdate, actor: ActorContext
    ) -> Reviewer:
        reviewer = self.get(reviewer_id)
        changes = payload.model_dump(exclude_unset=True)
        if f"{REVIEWER_SUBJECT_PREFIX}{reviewer.id}" == actor.actor_id and (
            changes.get("is_active") is False or ("role" in changes and changes["role"] != "admin")
        ):
            raise ConflictError("Admin tidak dapat menonaktifkan atau menurunkan peran akunnya sendiri.")
        password = changes.pop("password", None)
        for field_name, value in changes.items():
            setattr(reviewer, field_name, value)
        if password:
            reviewer.password_hash = hash_password(password)
        # Never log the password itself; only that it changed.
        logged = sorted(changes.keys()) + (["password"] if password else [])
        self._audit("reviewer.updated", reviewer, actor, {"updated_fields": logged})
        self._db.commit()
        self._db.refresh(reviewer)
        return reviewer

    # ----- Login -----
    def login(self, email: str, password: str, settings: Settings) -> tuple[str, int, Reviewer]:
        secret = settings.JWT_SECRET_KEY
        if (
            secret is None
            or not secret.get_secret_value().strip()
            or "HS256" not in [a.upper() for a in settings.jwt_algorithms_list]
        ):
            raise LoginNotConfiguredError()

        reviewer = self._db.scalar(select(Reviewer).where(Reviewer.email == email))
        # Always run one hash verification so response time does not reveal registered emails.
        password_ok = verify_password(
            password, reviewer.password_hash if reviewer else DUMMY_PASSWORD_HASH
        )
        if reviewer is None or not password_ok or not reviewer.is_active:
            metrics_registry.record_auth_failure()
            self._db.add(
                AuditEvent(
                    event_type="reviewer.login_failed",
                    actor_type="anonymous",
                    actor_id=None,
                    resource_type="reviewer",
                    resource_id=str(reviewer.id) if reviewer else None,
                    request_id=request_id_ctx.get(),
                    payload={"reason": "inactive" if reviewer and password_ok else "bad_credentials"},
                )
            )
            self._db.commit()
            raise UnauthorizedError(_LOGIN_FAILED_MESSAGE)

        now = datetime.now(UTC)
        expires_in = settings.REVIEWER_SESSION_HOURS * 3600
        claims: dict[str, object] = {
            "sub": f"{REVIEWER_SUBJECT_PREFIX}{reviewer.id}",
            "role": reviewer.role,
            "name": reviewer.display_name,
            "iat": int(now.timestamp()),
            "exp": int((now + timedelta(seconds=expires_in)).timestamp()),
        }
        if settings.JWT_ISSUER:
            claims["iss"] = settings.JWT_ISSUER
        if settings.JWT_AUDIENCE:
            claims["aud"] = settings.JWT_AUDIENCE
        token = jwt.encode(claims, secret.get_secret_value().strip(), algorithm="HS256")

        reviewer.last_login_at = now
        self._audit(
            "reviewer.login",
            reviewer,
            ActorContext(
                actor_type="reviewer_session",
                actor_id=f"{REVIEWER_SUBJECT_PREFIX}{reviewer.id}",
                roles=(),
            ),
            {},
        )
        self._db.commit()
        self._db.refresh(reviewer)
        return token, expires_in, reviewer

    def _audit(
        self,
        event_type: str,
        reviewer: Reviewer,
        actor: ActorContext | None,
        payload: dict[str, object],
    ) -> None:
        self._db.add(
            AuditEvent(
                event_type=event_type,
                actor_type=actor.actor_type if actor else "system_cli",
                actor_id=actor.actor_id if actor else None,
                resource_type="reviewer",
                resource_id=str(reviewer.id),
                request_id=request_id_ctx.get(),
                payload=payload,
            )
        )
