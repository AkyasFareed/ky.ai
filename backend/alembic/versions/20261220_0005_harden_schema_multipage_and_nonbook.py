"""Harden schema: chapters composite FK, multi-page passage_pages, non-book locators.

Revision ID: 20261220_0005
Revises: 20261220_0004
Create Date: 2026-12-20 11:00:00+00:00
"""

import uuid
from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "20261220_0005"
down_revision: str | None = "20261220_0004"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

LOCATOR_TYPES = (
    "'printed_page', 'pdf_page', 'section', 'paragraph', "
    "'fatwa_number', 'decision_number', 'article_section'"
)


def upgrade() -> None:
    # 1. Enforce chapters(volume_id, edition_id) -> volumes(id, edition_id)
    with op.batch_alter_table("chapters") as batch_op:
        batch_op.create_foreign_key(
            "fk_chapters_volume_matches_edition",
            "volumes",
            ["volume_id", "edition_id"],
            ["id", "edition_id"],
            ondelete="RESTRICT",
        )

    # 2. Create passage_pages join table for ordered multi-page passages
    op.create_table(
        "passage_pages",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("passage_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("page_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("edition_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("volume_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("page_order", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("sequence_on_page", sa.Integer(), nullable=False, server_default="1"),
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
        sa.PrimaryKeyConstraint("id", name="pk_passage_pages"),
        sa.ForeignKeyConstraint(
            ["passage_id"],
            ["passages.id"],
            name="fk_passage_pages_passage_id_passages",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["page_id"],
            ["pages.id"],
            name="fk_passage_pages_page_id_pages",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["edition_id"],
            ["editions.id"],
            name="fk_passage_pages_edition_id_editions",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["volume_id"],
            ["volumes.id"],
            name="fk_passage_pages_volume_id_volumes",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["page_id", "edition_id", "volume_id"],
            ["pages.id", "pages.edition_id", "pages.volume_id"],
            name="fk_passage_pages_page_edition_volume",
            ondelete="RESTRICT",
        ),
        sa.UniqueConstraint("passage_id", "page_id", name="uq_passage_pages_passage_page"),
        sa.UniqueConstraint("passage_id", "page_order", name="uq_passage_pages_passage_order"),
        sa.UniqueConstraint("page_id", "sequence_on_page", name="uq_passage_pages_page_sequence"),
        sa.UniqueConstraint(
            "id",
            "page_id",
            "passage_id",
            name="uq_passage_pages_id_page_passage",
        ),
        sa.CheckConstraint("page_order >= 1", name="ck_passage_pages_page_order_positive"),
        sa.CheckConstraint(
            "sequence_on_page >= 1",
            name="ck_passage_pages_sequence_on_page_positive",
        ),
    )
    op.create_index("ix_passage_pages_passage_id", "passage_pages", ["passage_id"], unique=False)
    op.create_index("ix_passage_pages_page_id", "passage_pages", ["page_id"], unique=False)
    op.create_index("ix_passage_pages_edition_id", "passage_pages", ["edition_id"], unique=False)
    op.create_index("ix_passage_pages_volume_id", "passage_pages", ["volume_id"], unique=False)

    # 3. Safely migrate existing single-page passages into passage_pages
    bind = op.get_bind()
    existing_passages = bind.execute(
        sa.text(
            "SELECT id, page_id, edition_id, volume_id, sequence_on_page "
            "FROM passages WHERE page_id IS NOT NULL"
        )
    ).fetchall()

    passage_page_lookup: dict[tuple[str, str], uuid.UUID] = {}
    passage_pages_table = sa.table(
        "passage_pages",
        sa.column("id", sa.Uuid(as_uuid=True)),
        sa.column("passage_id", sa.Uuid(as_uuid=True)),
        sa.column("page_id", sa.Uuid(as_uuid=True)),
        sa.column("edition_id", sa.Uuid(as_uuid=True)),
        sa.column("volume_id", sa.Uuid(as_uuid=True)),
        sa.column("page_order", sa.Integer()),
        sa.column("sequence_on_page", sa.Integer()),
    )

    for row in existing_passages:
        pp_id = uuid.uuid4()
        passage_uuid = row[0] if isinstance(row[0], uuid.UUID) else uuid.UUID(str(row[0]))
        page_uuid = row[1] if isinstance(row[1], uuid.UUID) else uuid.UUID(str(row[1]))
        edition_uuid = row[2] if isinstance(row[2], uuid.UUID) else uuid.UUID(str(row[2]))
        volume_uuid = row[3] if isinstance(row[3], uuid.UUID) else uuid.UUID(str(row[3]))
        seq = int(row[4]) if row[4] is not None else 1

        bind.execute(
            passage_pages_table.insert().values(
                id=pp_id,
                passage_id=passage_uuid,
                page_id=page_uuid,
                edition_id=edition_uuid,
                volume_id=volume_uuid,
                page_order=1,
                sequence_on_page=seq,
            )
        )
        passage_page_lookup[(str(passage_uuid), str(page_uuid))] = pp_id

    # 4. Alter passages to support non-book sources and document-based locators
    with op.batch_alter_table("passages") as batch_op:
        batch_op.add_column(sa.Column("document_id", sa.Uuid(as_uuid=True), nullable=True))
        batch_op.add_column(sa.Column("locator_type", sa.String(length=32), nullable=True))
        batch_op.add_column(sa.Column("locator_value", sa.String(length=255), nullable=True))

        batch_op.alter_column("edition_id", existing_type=sa.Uuid(as_uuid=True), nullable=True)
        batch_op.alter_column("volume_id", existing_type=sa.Uuid(as_uuid=True), nullable=True)
        batch_op.alter_column("page_id", existing_type=sa.Uuid(as_uuid=True), nullable=True)
        batch_op.alter_column(
            "sequence_on_page",
            existing_type=sa.Integer(),
            nullable=True,
            server_default=None,
        )

        batch_op.drop_constraint("uq_passages_page_sequence", type_="unique")
        batch_op.drop_constraint("ck_passages_sequence_positive", type_="check")

        batch_op.create_foreign_key(
            "fk_passages_document_id_documents",
            "documents",
            ["document_id"],
            ["id"],
            ondelete="RESTRICT",
        )
        batch_op.create_foreign_key(
            "fk_passages_volume_matches_edition",
            "volumes",
            ["volume_id", "edition_id"],
            ["id", "edition_id"],
            ondelete="RESTRICT",
        )
        batch_op.create_check_constraint(
            "ck_passages_has_book_or_document_locator",
            "edition_id IS NOT NULL OR document_id IS NOT NULL OR locator_value IS NOT NULL",
        )
        batch_op.create_check_constraint(
            "ck_passages_volume_requires_edition",
            "volume_id IS NULL OR edition_id IS NOT NULL",
        )
        batch_op.create_check_constraint(
            "ck_passages_page_requires_edition_and_volume",
            "page_id IS NULL OR (edition_id IS NOT NULL AND volume_id IS NOT NULL)",
        )
        batch_op.create_check_constraint(
            "ck_passages_sequence_positive",
            "sequence_on_page IS NULL OR sequence_on_page >= 1",
        )
        batch_op.create_check_constraint(
            "ck_passages_locator_type_valid",
            f"locator_type IS NULL OR locator_type IN ({LOCATOR_TYPES})",
        )

    op.create_index("ix_passages_document_id", "passages", ["document_id"], unique=False)
    op.create_index("ix_passages_locator_type", "passages", ["locator_type"], unique=False)

    # 5. Bind page_anchors strictly to passage_pages via composite FK
    with op.batch_alter_table("page_anchors") as batch_op:
        batch_op.add_column(sa.Column("passage_page_id", sa.Uuid(as_uuid=True), nullable=True))

    existing_anchors = bind.execute(
        sa.text("SELECT id, passage_id, page_id FROM page_anchors")
    ).fetchall()
    page_anchors_table = sa.table(
        "page_anchors",
        sa.column("id", sa.Uuid(as_uuid=True)),
        sa.column("passage_page_id", sa.Uuid(as_uuid=True)),
    )
    for anchor_row in existing_anchors:
        anchor_uuid = (
            anchor_row[0] if isinstance(anchor_row[0], uuid.UUID) else uuid.UUID(str(anchor_row[0]))
        )
        p_uuid = (
            anchor_row[1] if isinstance(anchor_row[1], uuid.UUID) else uuid.UUID(str(anchor_row[1]))
        )
        pg_uuid = (
            anchor_row[2] if isinstance(anchor_row[2], uuid.UUID) else uuid.UUID(str(anchor_row[2]))
        )
        pp_id = passage_page_lookup.get((str(p_uuid), str(pg_uuid)))
        if pp_id is not None:
            bind.execute(
                page_anchors_table.update()
                .where(page_anchors_table.c.id == anchor_uuid)
                .values(passage_page_id=pp_id)
            )

    with op.batch_alter_table("page_anchors") as batch_op:
        batch_op.alter_column(
            "passage_page_id",
            existing_type=sa.Uuid(as_uuid=True),
            nullable=False,
        )
        batch_op.create_foreign_key(
            "fk_page_anchors_passage_page_id_passage_pages",
            "passage_pages",
            ["passage_page_id"],
            ["id"],
            ondelete="CASCADE",
        )
        batch_op.create_foreign_key(
            "fk_page_anchors_matches_passage_page",
            "passage_pages",
            ["passage_page_id", "page_id", "passage_id"],
            ["id", "page_id", "passage_id"],
            ondelete="CASCADE",
        )

    op.create_index(
        "ix_page_anchors_passage_page_id",
        "page_anchors",
        ["passage_page_id"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index("ix_page_anchors_passage_page_id", table_name="page_anchors")
    with op.batch_alter_table("page_anchors") as batch_op:
        batch_op.drop_constraint("fk_page_anchors_matches_passage_page", type_="foreignkey")
        batch_op.drop_constraint(
            "fk_page_anchors_passage_page_id_passage_pages",
            type_="foreignkey",
        )
        batch_op.drop_column("passage_page_id")

    op.drop_index("ix_passages_locator_type", table_name="passages")
    op.drop_index("ix_passages_document_id", table_name="passages")
    with op.batch_alter_table("passages") as batch_op:
        batch_op.drop_constraint("ck_passages_locator_type_valid", type_="check")
        batch_op.drop_constraint("ck_passages_sequence_positive", type_="check")
        batch_op.drop_constraint("ck_passages_page_requires_edition_and_volume", type_="check")
        batch_op.drop_constraint("ck_passages_volume_requires_edition", type_="check")
        batch_op.drop_constraint("ck_passages_has_book_or_document_locator", type_="check")
        batch_op.drop_constraint("fk_passages_volume_matches_edition", type_="foreignkey")
        batch_op.drop_constraint("fk_passages_document_id_documents", type_="foreignkey")

        batch_op.alter_column(
            "sequence_on_page",
            existing_type=sa.Integer(),
            nullable=False,
            server_default="1",
        )
        batch_op.alter_column("page_id", existing_type=sa.Uuid(as_uuid=True), nullable=False)
        batch_op.alter_column("volume_id", existing_type=sa.Uuid(as_uuid=True), nullable=False)
        batch_op.alter_column("edition_id", existing_type=sa.Uuid(as_uuid=True), nullable=False)

        batch_op.create_unique_constraint(
            "uq_passages_page_sequence",
            ["page_id", "sequence_on_page"],
        )
        batch_op.create_check_constraint("ck_passages_sequence_positive", "sequence_on_page >= 1")

        batch_op.drop_column("locator_value")
        batch_op.drop_column("locator_type")
        batch_op.drop_column("document_id")

    op.drop_index("ix_passage_pages_volume_id", table_name="passage_pages")
    op.drop_index("ix_passage_pages_edition_id", table_name="passage_pages")
    op.drop_index("ix_passage_pages_page_id", table_name="passage_pages")
    op.drop_index("ix_passage_pages_passage_id", table_name="passage_pages")
    op.drop_table("passage_pages")

    with op.batch_alter_table("chapters") as batch_op:
        batch_op.drop_constraint("fk_chapters_volume_matches_edition", type_="foreignkey")
