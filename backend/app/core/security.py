"""OIDC/JWT Bearer authentication, RBAC guards, and dev-only static key fallback.

Production authentication uses `Authorization: Bearer <jwt>` verified via PyJWT
(HS256 with `JWT_SECRET_KEY`, or RS256 via `JWT_JWKS_URL`) mapped to internal
`UserRole` values (`admin`, `curator`, `scholar_reviewer`, `public_user`).

`X-Admin-API-Key` is permitted strictly as a local/development fallback when
`ALLOW_STATIC_ADMIN_KEY=True` (rejected at startup in `APP_ENV=production`).
"""

import hmac
import uuid
from collections.abc import Callable
from dataclasses import dataclass
from typing import Annotated, Any

import jwt
from fastapi import Depends, Header
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.exceptions import ForbiddenError, UnauthorizedError
from app.core.metrics import metrics_registry
from app.db.session import get_db
from app.models.enums import UserRole
from app.models.reviewer import Reviewer

REVIEWER_SUBJECT_PREFIX = "reviewer:"

_VALID_ROLES = {role.value: role for role in UserRole}
_PRIVILEGED_ROLES: tuple[UserRole, ...] = (
    UserRole.ADMIN,
    UserRole.CURATOR,
    UserRole.SCHOLAR_REVIEWER,
)


@dataclass(frozen=True)
class ActorContext:
    """Represents the authenticated actor performing a privileged action."""

    actor_type: str
    actor_id: str
    roles: tuple[UserRole, ...]
    display_name: str | None = None


def _extract_roles_from_claims(claims: dict[str, Any]) -> tuple[UserRole, ...]:
    raw_roles: list[str] = []
    if isinstance(claims.get("roles"), list):
        raw_roles.extend(str(r).strip().lower() for r in claims["roles"])
    elif isinstance(claims.get("roles"), str):
        raw_roles.extend(r.strip().lower() for r in claims["roles"].split(",") if r.strip())

    if isinstance(claims.get("role"), str) and claims["role"].strip():
        raw_roles.append(claims["role"].strip().lower())

    mapped: list[UserRole] = []
    for r in raw_roles:
        if r in _VALID_ROLES and _VALID_ROLES[r] not in mapped:
            mapped.append(_VALID_ROLES[r])

    return tuple(mapped) if mapped else (UserRole.PUBLIC_USER,)


def _verify_bearer_jwt(token: str, settings: Settings) -> ActorContext:
    algorithms = settings.jwt_algorithms_list
    decode_options: dict[str, Any] = {"verify_aud": bool(settings.JWT_AUDIENCE)}
    decode_kwargs: dict[str, Any] = {
        "algorithms": algorithms,
        "options": decode_options,
    }
    if settings.JWT_ISSUER:
        decode_kwargs["issuer"] = settings.JWT_ISSUER
    if settings.JWT_AUDIENCE:
        decode_kwargs["audience"] = settings.JWT_AUDIENCE

    try:
        header = jwt.get_unverified_header(token)
        alg = str(header.get("alg") or "").upper()
        if alg not in [a.upper() for a in algorithms]:
            raise UnauthorizedError("JWT algorithm is not permitted.")

        if alg.startswith("HS"):
            secret = settings.JWT_SECRET_KEY
            if secret is None or not secret.get_secret_value().strip():
                raise UnauthorizedError("JWT HS256 verification is not configured.")
            key: Any = secret.get_secret_value().strip()
        elif alg.startswith(("RS", "ES", "PS")):
            if not settings.JWT_JWKS_URL:
                raise UnauthorizedError("JWT JWKS verification URL is not configured.")
            jwks_client = jwt.PyJWKClient(settings.JWT_JWKS_URL)
            key = jwks_client.get_signing_key_from_jwt(token).key
        else:
            raise UnauthorizedError("Unsupported JWT signing algorithm.")

        payload = jwt.decode(token, key, **decode_kwargs)
    except UnauthorizedError:
        metrics_registry.record_auth_failure()
        raise
    except jwt.ExpiredSignatureError as exc:
        metrics_registry.record_auth_failure()
        raise UnauthorizedError("Bearer JWT token has expired.") from exc
    except jwt.PyJWTError as exc:
        metrics_registry.record_auth_failure()
        raise UnauthorizedError("Invalid Bearer JWT token.") from exc

    sub = str(payload.get("sub") or "").strip()
    if not sub:
        metrics_registry.record_auth_failure()
        raise UnauthorizedError("Bearer JWT token is missing required 'sub' claim.")

    roles = _extract_roles_from_claims(payload)
    return ActorContext(actor_type="jwt_bearer", actor_id=sub, roles=roles)


def _authenticate_actor(
    settings: Settings,
    authorization: str | None,
    x_admin_api_key: str | None,
) -> ActorContext:
    # 1. Preferred: OIDC / JWT Bearer token
    if authorization and authorization.strip():
        parts = authorization.strip().split(None, 1)
        if len(parts) != 2 or parts[0].lower() != "bearer" or not parts[1].strip():
            metrics_registry.record_auth_failure()
            raise UnauthorizedError("Authorization header must use 'Bearer <token>' format.")
        return _verify_bearer_jwt(parts[1].strip(), settings)

    # 2. Dev-only fallback: static X-Admin-API-Key
    if not settings.ALLOW_STATIC_ADMIN_KEY:
        metrics_registry.record_auth_failure()
        raise UnauthorizedError(
            "Bearer JWT authentication is required; static admin API keys are disabled."
        )

    configured_key = settings.ADMIN_API_KEY
    if configured_key is None or not configured_key.get_secret_value().strip():
        metrics_registry.record_auth_failure()
        raise ForbiddenError(
            "Privileged operations are disabled because neither JWT nor ADMIN_API_KEY is configured."
        )

    if not x_admin_api_key or not hmac.compare_digest(
        x_admin_api_key.strip(),
        configured_key.get_secret_value().strip(),
    ):
        metrics_registry.record_auth_failure()
        raise UnauthorizedError("Invalid or missing X-Admin-API-Key header.")

    return ActorContext(
        actor_type="admin_api_key",
        actor_id="configured_admin",
        roles=(UserRole.ADMIN,),
    )


def _resolve_reviewer_account(actor: ActorContext, db: Session) -> ActorContext:
    """For tokens issued by Ky.ai reviewer login, re-check the account on every request.

    The database (not the token) is the source of truth for whether a reviewer is
    still active and which role they hold, so deactivation or demotion takes effect
    immediately instead of when the token expires.
    """
    if not actor.actor_id.startswith(REVIEWER_SUBJECT_PREFIX):
        return actor
    try:
        reviewer_id = uuid.UUID(actor.actor_id.removeprefix(REVIEWER_SUBJECT_PREFIX))
    except ValueError as exc:
        metrics_registry.record_auth_failure()
        raise UnauthorizedError("Sesi tidak valid. Silakan masuk kembali.") from exc
    reviewer = db.get(Reviewer, reviewer_id)
    if reviewer is None or not reviewer.is_active:
        metrics_registry.record_auth_failure()
        raise UnauthorizedError("Akun reviewer tidak aktif. Hubungi admin Ky.ai.")
    return ActorContext(
        actor_type="reviewer_session",
        actor_id=actor.actor_id,
        roles=(UserRole(reviewer.role),),
        display_name=reviewer.display_name,
    )


def require_roles(*allowed_roles: UserRole) -> Callable[..., ActorContext]:
    """FastAPI dependency factory enforcing JWT/dev authentication and RBAC roles."""
    allowed_set = set(allowed_roles)

    def _dependency(
        settings: Annotated[Settings, Depends(get_settings)],
        db: Annotated[Session, Depends(get_db)],
        authorization: Annotated[str | None, Header(alias="Authorization")] = None,
        x_admin_api_key: Annotated[str | None, Header(alias="X-Admin-API-Key")] = None,
    ) -> ActorContext:
        actor = _resolve_reviewer_account(
            _authenticate_actor(settings, authorization, x_admin_api_key), db
        )
        if allowed_set and not any(role in allowed_set for role in actor.roles):
            metrics_registry.record_auth_failure()
            raise ForbiddenError("Authenticated actor lacks required role for this operation.")
        return actor

    return _dependency


def require_admin_write_access(
    settings: Annotated[Settings, Depends(get_settings)],
    db: Annotated[Session, Depends(get_db)],
    authorization: Annotated[str | None, Header(alias="Authorization")] = None,
    x_admin_api_key: Annotated[str | None, Header(alias="X-Admin-API-Key")] = None,
) -> ActorContext:
    """Require authenticated privileged role (admin/curator/scholar_reviewer) or dev key."""
    actor = _resolve_reviewer_account(
        _authenticate_actor(settings, authorization, x_admin_api_key), db
    )
    if not any(role in _PRIVILEGED_ROLES for role in actor.roles):
        metrics_registry.record_auth_failure()
        raise ForbiddenError("Privileged role (admin, curator, or scholar_reviewer) is required.")
    return actor
