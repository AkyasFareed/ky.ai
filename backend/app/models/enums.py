"""Explicit domain enumerations for the Ky.ai knowledge base."""

from enum import StrEnum


class SourceType(StrEnum):
    """Approved categories of Islamic knowledge sources."""

    CLASSICAL_BOOK = "classical_book"
    INSTITUTIONAL_FATWA = "institutional_fatwa"
    BAHTSUL_MASAIL = "bahtsul_masail"
    SCHOLARLY_ARTICLE = "scholarly_article"
    RESEARCH_PUBLICATION = "research_publication"
    # Community scholarly Q&A forums (e.g. PISS-KTB): answers by asatidz citing kitab.
    # Never treated as an institutional fatwa or as a madhhab's relied-upon position.
    COMMUNITY_QA = "community_qa"
    OTHER_APPROVED = "other_approved"


class LicenseStatus(StrEnum):
    """Licensing and redistribution clearance status."""

    PENDING = "pending"
    APPROVED = "approved"
    RESTRICTED = "restricted"
    REJECTED = "rejected"


class VerificationStatus(StrEnum):
    """Scholarly and editorial verification status."""

    PENDING = "pending"
    VERIFIED = "verified"
    REJECTED = "rejected"


class Madhhab(StrEnum):
    """Four Sunni legal schools plus general/comparative classification."""

    HANAFI = "hanafi"
    MALIKI = "maliki"
    SHAFII = "shafii"
    HANBALI = "hanbali"
    COMPARATIVE = "comparative"
    GENERAL = "general"


class CoordinateSystem(StrEnum):
    """Coordinate system for visual page anchors (Living References)."""

    NORMALIZED_0_1 = "normalized_0_1"
    PIXEL = "pixel"


class PassageRelationType(StrEnum):
    """Semantic or structural relationship between two passages."""

    PREVIOUS = "previous"
    NEXT = "next"
    COMMENTARY_ON = "commentary_on"
    ABRIDGMENT_OF = "abridgment_of"
    CROSS_REFERENCE = "cross_reference"
    TRANSLATION_OF = "translation_of"


class LocatorType(StrEnum):
    """Locator granularity for book and non-book sources."""

    PRINTED_PAGE = "printed_page"
    PDF_PAGE = "pdf_page"
    SECTION = "section"
    PARAGRAPH = "paragraph"
    FATWA_NUMBER = "fatwa_number"
    DECISION_NUMBER = "decision_number"
    ARTICLE_SECTION = "article_section"


class UserRole(StrEnum):
    """Target RBAC roles for future OIDC/JWT authentication mapping."""

    ADMIN = "admin"
    CURATOR = "curator"
    SCHOLAR_REVIEWER = "scholar_reviewer"
    PUBLIC_USER = "public_user"


class StagingStatus(StrEnum):
    """Lifecycle status of an ingestion staging record (separate from public KB)."""

    PENDING = "pending"
    PROCESSING = "processing"
    CORRECTION_REQUESTED = "correction_requested"
    APPROVED = "approved"
    REJECTED = "rejected"


def sql_enum_values(enum_cls: type[StrEnum]) -> str:
    """Format StrEnum values for SQL CHECK (...) IN clauses."""
    return ", ".join(f"'{member.value}'" for member in enum_cls)
