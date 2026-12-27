"""Reviewer login (email + password) and reviewer account administration."""

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.security import ActorContext, require_admin_write_access, require_roles
from app.db.session import get_db
from app.models.enums import UserRole
from app.schemas.reviewer import (
    CurrentActorResponse,
    LoginRequest,
    LoginResponse,
    ReviewerCreate,
    ReviewerDirectoryEntry,
    ReviewerDirectoryResponse,
    ReviewerListResponse,
    ReviewerPublicProfile,
    ReviewerUpdate,
)
from app.services.reviewer_service import ReviewerService

router = APIRouter()


@router.post(
    "/auth/login",
    response_model=LoginResponse,
    summary="Reviewer sign-in with email and password (returns a short-lived session token)",
)
def login(
    payload: LoginRequest,
    db: Annotated[Session, Depends(get_db)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> LoginResponse:
    token, expires_in, reviewer = ReviewerService(db).login(
        payload.email, payload.password, settings
    )
    return LoginResponse(
        access_token=token,
        expires_in=expires_in,
        reviewer=ReviewerPublicProfile.model_validate(reviewer),
    )


@router.get(
    "/auth/me",
    response_model=CurrentActorResponse,
    summary="Who is currently signed in and what they may verify",
)
def current_actor(
    actor: Annotated[ActorContext, Depends(require_admin_write_access)],
    db: Annotated[Session, Depends(get_db)],
) -> CurrentActorResponse:
    reviewer = ReviewerService(db).get_by_actor_id(actor.actor_id)
    return CurrentActorResponse(
        actor_id=actor.actor_id,
        actor_type=actor.actor_type,
        display_name=actor.display_name,
        roles=[role.value for role in actor.roles],
        can_verify_scholarly_attribution=UserRole.SCHOLAR_REVIEWER in actor.roles,
        reviewer=ReviewerPublicProfile.model_validate(reviewer) if reviewer else None,
    )


@router.get(
    "/admin/reviewers",
    response_model=ReviewerListResponse,
    summary="List reviewer accounts (admin only)",
)
def list_reviewers(
    _actor: Annotated[ActorContext, Depends(require_roles(UserRole.ADMIN))],
    db: Annotated[Session, Depends(get_db)],
) -> ReviewerListResponse:
    items, total = ReviewerService(db).list_all()
    return ReviewerListResponse(
        items=[ReviewerPublicProfile.model_validate(r) for r in items], total=total
    )


@router.get(
    "/admin/reviewers/directory",
    response_model=ReviewerDirectoryResponse,
    summary="Names of reviewers (no emails) so any reviewer can see who verified a record",
)
def reviewer_directory(
    _actor: Annotated[ActorContext, Depends(require_admin_write_access)],
    db: Annotated[Session, Depends(get_db)],
) -> ReviewerDirectoryResponse:
    items, _ = ReviewerService(db).list_all()
    return ReviewerDirectoryResponse(
        items=[
            ReviewerDirectoryEntry(
                id=r.id,
                actor_id=f"reviewer:{r.id}",
                display_name=r.display_name,
                honorific=r.honorific,
                institution=r.institution,
                role=r.role,
                is_active=r.is_active,
            )
            for r in items
        ]
    )


@router.post(
    "/admin/reviewers",
    response_model=ReviewerPublicProfile,
    status_code=status.HTTP_201_CREATED,
    summary="Register a curator or scholar reviewer account (admin only)",
)
def create_reviewer(
    payload: ReviewerCreate,
    actor: Annotated[ActorContext, Depends(require_roles(UserRole.ADMIN))],
    db: Annotated[Session, Depends(get_db)],
) -> ReviewerPublicProfile:
    return ReviewerPublicProfile.model_validate(ReviewerService(db).create(payload, actor))


@router.patch(
    "/admin/reviewers/{reviewer_id}",
    response_model=ReviewerPublicProfile,
    summary="Update, deactivate, or reset the password of a reviewer account (admin only)",
)
def update_reviewer(
    reviewer_id: uuid.UUID,
    payload: ReviewerUpdate,
    actor: Annotated[ActorContext, Depends(require_roles(UserRole.ADMIN))],
    db: Annotated[Session, Depends(get_db)],
) -> ReviewerPublicProfile:
    return ReviewerPublicProfile.model_validate(
        ReviewerService(db).update(reviewer_id, payload, actor)
    )
