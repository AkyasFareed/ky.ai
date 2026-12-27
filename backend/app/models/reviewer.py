"""Reviewer accounts: curators and scholars (kyai/ustadz) who verify knowledge records."""

from datetime import datetime

from sqlalchemy import Boolean, CheckConstraint, DateTime, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, TimestampMixin, UUIDPrimaryKeyMixin

REVIEWER_ROLES: tuple[str, ...] = ("admin", "curator", "scholar_reviewer")


class Reviewer(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """A named, accountable person allowed to curate or verify records.

    Every verification gate records which reviewer set it, so the public claim
    "checked by a scholar" always points to a real, registered person.
    """

    __tablename__ = "reviewers"
    __table_args__ = (
        UniqueConstraint("email", name="uq_reviewers_email"),
        CheckConstraint(
            "role IN (" + ", ".join(f"'{r}'" for r in REVIEWER_ROLES) + ")",
            name="role_valid",
        ),
        CheckConstraint("length(trim(display_name)) > 0", name="display_name_non_empty"),
    )

    email: Mapped[str] = mapped_column(String(255), nullable=False)
    display_name: Mapped[str] = mapped_column(String(255), nullable=False)
    # Honorific shown to the public, e.g. "KH.", "Ustadz", "Nyai".
    honorific: Mapped[str | None] = mapped_column(String(64), nullable=True)
    # Pesantren, PWNU/PCNU LBM, university, etc.
    institution: Mapped[str | None] = mapped_column(String(255), nullable=True)
    expertise: Mapped[str | None] = mapped_column(String(255), nullable=True)
    role: Mapped[str] = mapped_column(String(32), nullable=False)
    password_hash: Mapped[str] = mapped_column(Text, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    conflict_of_interest_statement: Mapped[str | None] = mapped_column(Text, nullable=True)
    last_login_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
