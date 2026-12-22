"""Create book metadata tables (books, editions, volumes, chapters).

Revision ID: 20261220_0003
Revises: 20261220_0002
Create Date: 2026-12-20 10:31:00+00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "20261220_0003"
down_revision: str | None = "20261220_0002"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

LICENSE_STATUSES = "'pending', 'approved', 'restricted', 'rejected'"
VERIFICATION_STATUSES = "'pending', 'verified', 'rejected'"
MADHHABS = "'hanafi', 'maliki', 'shafii', 'hanbali', 'comparative', 'general'"


def upgrade() -> None:
    op.create_table(
        "books",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("source_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("title_arabic", sa.String(length=500), nullable=False),
        sa.Column("title_latin", sa.String(length=500), nullable=False),
        sa.Column("author_arabic", sa.String(length=255), nullable=True),
        sa.Column("author_latin", sa.String(length=255), nullable=False),
        sa.Column("madhhab", sa.String(length=32), nullable=True),
        sa.Column("original_language", sa.String(length=16), nullable=False, server_default="ar"),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column(
            "verification_status",
            sa.String(length=32),
            nullable=False,
            server_default="pending",
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id", name="pk_books"),
        sa.ForeignKeyConstraint(
            ["source_id"],
            ["sources.id"],
            name="fk_books_source_id_sources",
            ondelete="RESTRICT",
        ),
        sa.CheckConstraint(
            f"madhhab IS NULL OR madhhab IN ({MADHHABS})",
            name="ck_books_madhhab_valid",
        ),
        sa.CheckConstraint(
            f"verification_status IN ({VERIFICATION_STATUSES})",
            name="ck_books_verification_status_valid",
        ),
    )
    op.create_index("ix_books_source_id", "books", ["source_id"], unique=False)
    op.create_index("ix_books_title_arabic", "books", ["title_arabic"], unique=False)
    op.create_index("ix_books_title_latin", "books", ["title_latin"], unique=False)
    op.create_index("ix_books_author_latin", "books", ["author_latin"], unique=False)
    op.create_index("ix_books_madhhab", "books", ["madhhab"], unique=False)
    op.create_index("ix_books_verification_status", "books", ["verification_status"], unique=False)

    op.create_table(
        "editions",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("book_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("document_id", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column("edition_identifier", sa.String(length=128), nullable=False),
        sa.Column("edition_fingerprint", sa.String(length=128), nullable=False),
        sa.Column("publisher", sa.String(length=255), nullable=False),
        sa.Column("publication_year", sa.Integer(), nullable=True),
        sa.Column("publication_place", sa.String(length=255), nullable=True),
        sa.Column("editor_or_muhaqqiq", sa.String(length=255), nullable=True),
        sa.Column("isbn", sa.String(length=32), nullable=True),
        sa.Column("total_volumes", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("license_status", sa.String(length=32), nullable=False, server_default="pending"),
        sa.Column(
            "verification_status",
            sa.String(length=32),
            nullable=False,
            server_default="pending",
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id", name="pk_editions"),
        sa.ForeignKeyConstraint(
            ["book_id"],
            ["books.id"],
            name="fk_editions_book_id_books",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["document_id"],
            ["documents.id"],
            name="fk_editions_document_id_documents",
            ondelete="SET NULL",
        ),
        sa.UniqueConstraint("book_id", "edition_identifier", name="uq_editions_book_identifier"),
        sa.UniqueConstraint("edition_fingerprint", name="uq_editions_edition_fingerprint"),
        sa.CheckConstraint(
            "publication_year IS NULL OR (publication_year >= 1 AND publication_year <= 3000)",
            name="ck_editions_publication_year_range",
        ),
        sa.CheckConstraint("total_volumes >= 1", name="ck_editions_total_volumes_positive"),
        sa.CheckConstraint(
            f"license_status IN ({LICENSE_STATUSES})",
            name="ck_editions_license_status_valid",
        ),
        sa.CheckConstraint(
            f"verification_status IN ({VERIFICATION_STATUSES})",
            name="ck_editions_verification_status_valid",
        ),
    )
    op.create_index("ix_editions_book_id", "editions", ["book_id"], unique=False)
    op.create_index("ix_editions_document_id", "editions", ["document_id"], unique=False)
    op.create_index(
        "ix_editions_edition_fingerprint",
        "editions",
        ["edition_fingerprint"],
        unique=True,
    )
    op.create_index("ix_editions_license_status", "editions", ["license_status"], unique=False)
    op.create_index(
        "ix_editions_verification_status",
        "editions",
        ["verification_status"],
        unique=False,
    )

    op.create_table(
        "volumes",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("edition_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("volume_number", sa.Integer(), nullable=False),
        sa.Column("title_arabic", sa.String(length=500), nullable=True),
        sa.Column("title_latin", sa.String(length=500), nullable=True),
        sa.Column("page_count", sa.Integer(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id", name="pk_volumes"),
        sa.ForeignKeyConstraint(
            ["edition_id"],
            ["editions.id"],
            name="fk_volumes_edition_id_editions",
            ondelete="RESTRICT",
        ),
        sa.UniqueConstraint("edition_id", "volume_number", name="uq_volumes_edition_number"),
        sa.UniqueConstraint("id", "edition_id", name="uq_volumes_id_edition"),
        sa.CheckConstraint("volume_number >= 1", name="ck_volumes_volume_number_positive"),
        sa.CheckConstraint(
            "page_count IS NULL OR page_count >= 1",
            name="ck_volumes_page_count_positive",
        ),
    )
    op.create_index("ix_volumes_edition_id", "volumes", ["edition_id"], unique=False)

    op.create_table(
        "chapters",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("edition_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("volume_id", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column("parent_chapter_id", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column("chapter_order", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("depth", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("title_arabic", sa.String(length=500), nullable=False),
        sa.Column("title_latin", sa.String(length=500), nullable=True),
        sa.Column("start_page_number", sa.Integer(), nullable=True),
        sa.Column("end_page_number", sa.Integer(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id", name="pk_chapters"),
        sa.ForeignKeyConstraint(
            ["edition_id"],
            ["editions.id"],
            name="fk_chapters_edition_id_editions",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["volume_id"],
            ["volumes.id"],
            name="fk_chapters_volume_id_volumes",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["parent_chapter_id"],
            ["chapters.id"],
            name="fk_chapters_parent_chapter_id_chapters",
            ondelete="RESTRICT",
        ),
        sa.CheckConstraint("chapter_order >= 1", name="ck_chapters_chapter_order_positive"),
        sa.CheckConstraint("depth >= 0", name="ck_chapters_depth_non_negative"),
        sa.CheckConstraint(
            "start_page_number IS NULL OR start_page_number >= 1",
            name="ck_chapters_start_page_positive",
        ),
        sa.CheckConstraint(
            "end_page_number IS NULL OR end_page_number >= 1",
            name="ck_chapters_end_page_positive",
        ),
        sa.CheckConstraint(
            "start_page_number IS NULL OR end_page_number IS NULL OR end_page_number >= start_page_number",
            name="ck_chapters_page_range_valid",
        ),
        sa.CheckConstraint(
            "parent_chapter_id IS NULL OR parent_chapter_id != id",
            name="ck_chapters_no_self_parent",
        ),
    )
    op.create_index("ix_chapters_edition_id", "chapters", ["edition_id"], unique=False)
    op.create_index("ix_chapters_volume_id", "chapters", ["volume_id"], unique=False)
    op.create_index(
        "ix_chapters_parent_chapter_id",
        "chapters",
        ["parent_chapter_id"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index("ix_chapters_parent_chapter_id", table_name="chapters")
    op.drop_index("ix_chapters_volume_id", table_name="chapters")
    op.drop_index("ix_chapters_edition_id", table_name="chapters")
    op.drop_table("chapters")

    op.drop_index("ix_volumes_edition_id", table_name="volumes")
    op.drop_table("volumes")

    op.drop_index("ix_editions_verification_status", table_name="editions")
    op.drop_index("ix_editions_license_status", table_name="editions")
    op.drop_index("ix_editions_edition_fingerprint", table_name="editions")
    op.drop_index("ix_editions_document_id", table_name="editions")
    op.drop_index("ix_editions_book_id", table_name="editions")
    op.drop_table("editions")

    op.drop_index("ix_books_verification_status", table_name="books")
    op.drop_index("ix_books_madhhab", table_name="books")
    op.drop_index("ix_books_author_latin", table_name="books")
    op.drop_index("ix_books_title_latin", table_name="books")
    op.drop_index("ix_books_title_arabic", table_name="books")
    op.drop_index("ix_books_source_id", table_name="books")
    op.drop_table("books")
