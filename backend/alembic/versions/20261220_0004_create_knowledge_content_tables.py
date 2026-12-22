"""Create knowledge content and visual reference tables.

Creates pages, passages, page_anchors, and passage_relations with composite
foreign keys preventing cross-edition/cross-volume passage corruption.

Revision ID: 20261220_0004
Revises: 20261220_0003
Create Date: 2026-12-20 10:32:00+00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "20261220_0004"
down_revision: str | None = "20261220_0003"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

VERIFICATION_STATUSES = "'pending', 'verified', 'rejected'"
MADHHABS = "'hanafi', 'maliki', 'shafii', 'hanbali', 'comparative', 'general'"
COORDINATE_SYSTEMS = "'normalized_0_1', 'pixel'"
RELATION_TYPES = (
    "'previous', 'next', 'commentary_on', 'abridgment_of', 'cross_reference', 'translation_of'"
)


def upgrade() -> None:
    op.create_table(
        "pages",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("edition_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("volume_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("page_number", sa.Integer(), nullable=False),
        sa.Column("printed_page_label", sa.String(length=32), nullable=True),
        sa.Column("image_uri", sa.Text(), nullable=True),
        sa.Column("image_width", sa.Integer(), nullable=True),
        sa.Column("image_height", sa.Integer(), nullable=True),
        sa.Column("image_mime_type", sa.String(length=64), nullable=True),
        sa.Column("image_checksum_sha256", sa.String(length=64), nullable=True),
        sa.Column("image_metadata", sa.JSON(), nullable=True),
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
        sa.PrimaryKeyConstraint("id", name="pk_pages"),
        sa.ForeignKeyConstraint(
            ["edition_id"],
            ["editions.id"],
            name="fk_pages_edition_id_editions",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["volume_id"],
            ["volumes.id"],
            name="fk_pages_volume_id_volumes",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["volume_id", "edition_id"],
            ["volumes.id", "volumes.edition_id"],
            name="fk_pages_volume_matches_edition",
            ondelete="RESTRICT",
        ),
        sa.UniqueConstraint("volume_id", "page_number", name="uq_pages_volume_page_number"),
        sa.UniqueConstraint("id", "edition_id", "volume_id", name="uq_pages_id_edition_volume"),
        sa.CheckConstraint("page_number >= 1", name="ck_pages_page_number_positive"),
        sa.CheckConstraint(
            "image_width IS NULL OR image_width > 0",
            name="ck_pages_image_width_positive",
        ),
        sa.CheckConstraint(
            "image_height IS NULL OR image_height > 0",
            name="ck_pages_image_height_positive",
        ),
    )
    op.create_index("ix_pages_edition_id", "pages", ["edition_id"], unique=False)
    op.create_index("ix_pages_volume_id", "pages", ["volume_id"], unique=False)

    op.create_table(
        "passages",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("source_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("edition_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("volume_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("page_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("chapter_id", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column("sequence_on_page", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("original_arabic_text", sa.Text(), nullable=False),
        sa.Column("normalized_search_text", sa.Text(), nullable=False),
        sa.Column("indonesian_translation", sa.Text(), nullable=True),
        sa.Column(
            "translation_verification_status",
            sa.String(length=32),
            nullable=False,
            server_default="pending",
        ),
        sa.Column("language", sa.String(length=16), nullable=False, server_default="ar"),
        sa.Column("madhhab", sa.String(length=32), nullable=True),
        sa.Column(
            "verification_status",
            sa.String(length=32),
            nullable=False,
            server_default="pending",
        ),
        sa.Column("content_hash", sa.String(length=64), nullable=False),
        sa.Column("previous_passage_id", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column("next_passage_id", sa.Uuid(as_uuid=True), nullable=True),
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
        sa.PrimaryKeyConstraint("id", name="pk_passages"),
        sa.ForeignKeyConstraint(
            ["source_id"],
            ["sources.id"],
            name="fk_passages_source_id_sources",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["edition_id"],
            ["editions.id"],
            name="fk_passages_edition_id_editions",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["volume_id"],
            ["volumes.id"],
            name="fk_passages_volume_id_volumes",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["page_id"],
            ["pages.id"],
            name="fk_passages_page_id_pages",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["page_id", "edition_id", "volume_id"],
            ["pages.id", "pages.edition_id", "pages.volume_id"],
            name="fk_passages_page_edition_volume",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["chapter_id"],
            ["chapters.id"],
            name="fk_passages_chapter_id_chapters",
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["previous_passage_id"],
            ["passages.id"],
            name="fk_passages_previous_passage_id_passages",
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["next_passage_id"],
            ["passages.id"],
            name="fk_passages_next_passage_id_passages",
            ondelete="SET NULL",
        ),
        sa.UniqueConstraint("page_id", "sequence_on_page", name="uq_passages_page_sequence"),
        sa.CheckConstraint("sequence_on_page >= 1", name="ck_passages_sequence_positive"),
        sa.CheckConstraint(
            "length(trim(original_arabic_text)) > 0",
            name="ck_passages_arabic_text_non_empty",
        ),
        sa.CheckConstraint(
            f"verification_status IN ({VERIFICATION_STATUSES})",
            name="ck_passages_verification_status_valid",
        ),
        sa.CheckConstraint(
            f"translation_verification_status IN ({VERIFICATION_STATUSES})",
            name="ck_passages_translation_verification_status_valid",
        ),
        sa.CheckConstraint(
            f"madhhab IS NULL OR madhhab IN ({MADHHABS})",
            name="ck_passages_madhhab_valid",
        ),
        sa.CheckConstraint(
            "previous_passage_id IS NULL OR previous_passage_id != id",
            name="ck_passages_no_self_previous",
        ),
        sa.CheckConstraint(
            "next_passage_id IS NULL OR next_passage_id != id",
            name="ck_passages_no_self_next",
        ),
    )
    op.create_index("ix_passages_source_id", "passages", ["source_id"], unique=False)
    op.create_index("ix_passages_edition_id", "passages", ["edition_id"], unique=False)
    op.create_index("ix_passages_volume_id", "passages", ["volume_id"], unique=False)
    op.create_index("ix_passages_page_id", "passages", ["page_id"], unique=False)
    op.create_index("ix_passages_chapter_id", "passages", ["chapter_id"], unique=False)
    op.create_index("ix_passages_madhhab", "passages", ["madhhab"], unique=False)
    op.create_index(
        "ix_passages_verification_status",
        "passages",
        ["verification_status"],
        unique=False,
    )
    op.create_index("ix_passages_content_hash", "passages", ["content_hash"], unique=False)
    op.create_index(
        "ix_passages_previous_passage_id",
        "passages",
        ["previous_passage_id"],
        unique=False,
    )
    op.create_index("ix_passages_next_passage_id", "passages", ["next_passage_id"], unique=False)

    op.create_table(
        "page_anchors",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("page_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("passage_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column(
            "coordinate_system",
            sa.String(length=32),
            nullable=False,
            server_default="normalized_0_1",
        ),
        sa.Column("x", sa.Float(), nullable=False),
        sa.Column("y", sa.Float(), nullable=False),
        sa.Column("width", sa.Float(), nullable=False),
        sa.Column("height", sa.Float(), nullable=False),
        sa.Column("polygon_coordinates", sa.JSON(), nullable=True),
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
        sa.PrimaryKeyConstraint("id", name="pk_page_anchors"),
        sa.ForeignKeyConstraint(
            ["page_id"],
            ["pages.id"],
            name="fk_page_anchors_page_id_pages",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["passage_id"],
            ["passages.id"],
            name="fk_page_anchors_passage_id_passages",
            ondelete="CASCADE",
        ),
        sa.CheckConstraint(
            f"coordinate_system IN ({COORDINATE_SYSTEMS})",
            name="ck_page_anchors_coordinate_system_valid",
        ),
        sa.CheckConstraint(
            f"verification_status IN ({VERIFICATION_STATUSES})",
            name="ck_page_anchors_verification_status_valid",
        ),
        sa.CheckConstraint(
            "x >= 0 AND y >= 0 AND width > 0 AND height > 0",
            name="ck_page_anchors_box_positive",
        ),
        sa.CheckConstraint(
            "coordinate_system != 'normalized_0_1' OR "
            "(x <= 1.0 AND y <= 1.0 AND width <= 1.0 AND height <= 1.0 "
            "AND (x + width) <= 1.0 AND (y + height) <= 1.0)",
            name="ck_page_anchors_normalized_bounds_valid",
        ),
    )
    op.create_index("ix_page_anchors_page_id", "page_anchors", ["page_id"], unique=False)
    op.create_index("ix_page_anchors_passage_id", "page_anchors", ["passage_id"], unique=False)
    op.create_index(
        "ix_page_anchors_verification_status",
        "page_anchors",
        ["verification_status"],
        unique=False,
    )

    op.create_table(
        "passage_relations",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("from_passage_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("to_passage_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("relation_type", sa.String(length=32), nullable=False),
        sa.Column("notes", sa.Text(), nullable=True),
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
        sa.PrimaryKeyConstraint("id", name="pk_passage_relations"),
        sa.ForeignKeyConstraint(
            ["from_passage_id"],
            ["passages.id"],
            name="fk_passage_relations_from_passage_id_passages",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["to_passage_id"],
            ["passages.id"],
            name="fk_passage_relations_to_passage_id_passages",
            ondelete="CASCADE",
        ),
        sa.UniqueConstraint(
            "from_passage_id",
            "to_passage_id",
            "relation_type",
            name="uq_passage_relations_pair_type",
        ),
        sa.CheckConstraint(
            f"relation_type IN ({RELATION_TYPES})",
            name="ck_passage_relations_relation_type_valid",
        ),
        sa.CheckConstraint(
            "from_passage_id != to_passage_id",
            name="ck_passage_relations_no_self_relation",
        ),
    )
    op.create_index(
        "ix_passage_relations_from_passage_id",
        "passage_relations",
        ["from_passage_id"],
        unique=False,
    )
    op.create_index(
        "ix_passage_relations_to_passage_id",
        "passage_relations",
        ["to_passage_id"],
        unique=False,
    )
    op.create_index(
        "ix_passage_relations_relation_type",
        "passage_relations",
        ["relation_type"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index("ix_passage_relations_relation_type", table_name="passage_relations")
    op.drop_index("ix_passage_relations_to_passage_id", table_name="passage_relations")
    op.drop_index("ix_passage_relations_from_passage_id", table_name="passage_relations")
    op.drop_table("passage_relations")

    op.drop_index("ix_page_anchors_verification_status", table_name="page_anchors")
    op.drop_index("ix_page_anchors_passage_id", table_name="page_anchors")
    op.drop_index("ix_page_anchors_page_id", table_name="page_anchors")
    op.drop_table("page_anchors")

    op.drop_index("ix_passages_next_passage_id", table_name="passages")
    op.drop_index("ix_passages_previous_passage_id", table_name="passages")
    op.drop_index("ix_passages_content_hash", table_name="passages")
    op.drop_index("ix_passages_verification_status", table_name="passages")
    op.drop_index("ix_passages_madhhab", table_name="passages")
    op.drop_index("ix_passages_chapter_id", table_name="passages")
    op.drop_index("ix_passages_page_id", table_name="passages")
    op.drop_index("ix_passages_volume_id", table_name="passages")
    op.drop_index("ix_passages_edition_id", table_name="passages")
    op.drop_index("ix_passages_source_id", table_name="passages")
    op.drop_table("passages")

    op.drop_index("ix_pages_volume_id", table_name="pages")
    op.drop_index("ix_pages_edition_id", table_name="pages")
    op.drop_table("pages")
