"""Tests for Alembic migration upgrade and downgrade on a clean database."""

from pathlib import Path

from alembic.config import Config
from sqlalchemy import create_engine, inspect

from alembic import command
from app.core.config import get_settings

EXPECTED_TABLES = {
    "system_metadata",
    "audit_events",
    "sources",
    "documents",
    "books",
    "editions",
    "volumes",
    "chapters",
    "pages",
    "passages",
    "passage_pages",
    "page_anchors",
    "passage_relations",
    "ingestion_staging_records",
    "passage_embeddings",
}


def test_alembic_upgrade_and_downgrade_clean_database(tmp_path, monkeypatch) -> None:
    db_path = tmp_path / "alembic_clean.db"
    db_url = f"sqlite+pysqlite:///{db_path}"

    monkeypatch.setenv("DATABASE_URL", db_url)
    get_settings.cache_clear()

    backend_dir = Path(__file__).resolve().parents[1]
    alembic_cfg = Config(str(backend_dir / "alembic.ini"))
    alembic_cfg.set_main_option("script_location", str(backend_dir / "alembic"))

    try:
        # 1. Upgrade from clean database to head (20261220_0001 -> 20261222_0009)
        command.upgrade(alembic_cfg, "head")
        engine = create_engine(db_url)
        try:
            insp = inspect(engine)
            tables = set(insp.get_table_names())
            assert EXPECTED_TABLES.issubset(tables)
            staging_cols = {c["name"] for c in insp.get_columns("ingestion_staging_records")}
            assert "correction_notes" in staging_cols
        finally:
            engine.dispose()

        # 1b. Verify targeted downgrade 0009 -> 0008 and re-upgrade 0008 -> 0009
        command.downgrade(alembic_cfg, "20261222_0008")
        engine = create_engine(db_url)
        try:
            staging_cols = {
                c["name"] for c in inspect(engine).get_columns("ingestion_staging_records")
            }
            assert "correction_notes" not in staging_cols
        finally:
            engine.dispose()

        command.upgrade(alembic_cfg, "20261222_0009")
        engine = create_engine(db_url)
        try:
            staging_cols = {
                c["name"] for c in inspect(engine).get_columns("ingestion_staging_records")
            }
            assert "correction_notes" in staging_cols
        finally:
            engine.dispose()

        # 2. Downgrade cleanly back to base
        command.downgrade(alembic_cfg, "base")
        engine = create_engine(db_url)
        try:
            remaining = set(inspect(engine).get_table_names()) - {"alembic_version"}
            assert remaining == set()
        finally:
            engine.dispose()

        # 3. Re-upgrade to head to confirm repeatability
        command.upgrade(alembic_cfg, "head")
        engine = create_engine(db_url)
        try:
            tables = set(inspect(engine).get_table_names())
            assert EXPECTED_TABLES.issubset(tables)
        finally:
            engine.dispose()
    finally:
        get_settings.cache_clear()
