"""SQLAlchemy 2 engine, session factory, and database health utilities."""

import logging
import time
from collections.abc import Generator
from dataclasses import dataclass

from sqlalchemy import Engine, create_engine, event, text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import Settings, get_settings

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class DatabaseHealthStatus:
    """Structured result from a database connectivity check."""

    connected: bool
    dialect: str
    pgvector_enabled: bool | None
    latency_ms: float


def build_engine(settings: Settings) -> Engine:
    """Create a SQLAlchemy engine configured for the target dialect."""
    engine_kwargs: dict[str, object] = {
        "pool_pre_ping": True,
        "future": True,
    }
    if settings.DATABASE_URL.startswith("sqlite"):
        engine_kwargs["connect_args"] = {"check_same_thread": False}
    else:
        engine_kwargs["pool_size"] = settings.DB_POOL_SIZE
        engine_kwargs["max_overflow"] = settings.DB_MAX_OVERFLOW
        engine_kwargs["pool_timeout"] = settings.DB_POOL_TIMEOUT
        engine_kwargs["pool_recycle"] = settings.DB_POOL_RECYCLE
        if settings.DB_SSL_MODE and settings.DB_SSL_MODE.strip():
            engine_kwargs["connect_args"] = {"sslmode": settings.DB_SSL_MODE.strip()}

    engine = create_engine(settings.DATABASE_URL, **engine_kwargs)

    if settings.DATABASE_URL.startswith("sqlite"):
        @event.listens_for(engine, "connect")
        def _set_sqlite_pragma(dbapi_connection, _connection_record) -> None:
            cursor = dbapi_connection.cursor()
            cursor.execute("PRAGMA foreign_keys=ON")
            cursor.close()

    return engine


def create_session_factory(engine: Engine) -> sessionmaker[Session]:
    """Create a configured SQLAlchemy session factory."""
    return sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)


_engine: Engine | None = None
_session_factory: sessionmaker[Session] | None = None


def get_engine() -> Engine:
    """Return the lazily initialized global SQLAlchemy engine."""
    global _engine
    if _engine is None:
        _engine = build_engine(get_settings())
    return _engine


def get_session_factory() -> sessionmaker[Session]:
    """Return the lazily initialized global session factory."""
    global _session_factory
    if _session_factory is None:
        _session_factory = create_session_factory(get_engine())
    return _session_factory


def dispose_engine() -> None:
    """Dispose the active SQLAlchemy engine on application shutdown."""
    global _engine, _session_factory
    if _engine is not None:
        _engine.dispose()
        _engine = None
        _session_factory = None


def get_db() -> Generator[Session, None, None]:
    """FastAPI dependency yielding a scoped database session."""
    session = get_session_factory()()
    try:
        yield session
    finally:
        session.close()


def check_database_health(engine: Engine | None = None) -> DatabaseHealthStatus:
    """Verify database reachability and pgvector availability without exposing credentials."""
    target_engine = engine or get_engine()
    dialect = target_engine.dialect.name
    start = time.perf_counter()

    try:
        with target_engine.connect() as connection:
            connection.execute(text("SELECT 1"))
            pgvector_enabled: bool | None = None
            if dialect == "postgresql":
                result = connection.execute(
                    text("SELECT EXISTS(SELECT 1 FROM pg_extension WHERE extname = 'vector')")
                )
                pgvector_enabled = bool(result.scalar())

        latency_ms = round((time.perf_counter() - start) * 1000, 2)
        return DatabaseHealthStatus(
            connected=True,
            dialect=dialect,
            pgvector_enabled=pgvector_enabled,
            latency_ms=latency_ms,
        )
    except SQLAlchemyError as exc:
        logger.error("Database health check failed: %s", type(exc).__name__)
        latency_ms = round((time.perf_counter() - start) * 1000, 2)
        return DatabaseHealthStatus(
            connected=False,
            dialect=dialect,
            pgvector_enabled=None,
            latency_ms=latency_ms,
        )
