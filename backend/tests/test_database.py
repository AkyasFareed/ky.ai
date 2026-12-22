"""Tests for SQLAlchemy database connectivity, models, and health checks."""

from sqlalchemy import Engine, select
from sqlalchemy.orm import Session

from app.db.session import check_database_health, create_session_factory
from app.models.system import AuditEvent, SystemMetadata


def test_database_health_check_succeeds(test_engine: Engine) -> None:
    status = check_database_health(engine=test_engine)

    assert status.connected is True
    assert status.dialect == "sqlite"
    assert status.latency_ms >= 0.0


def test_system_infrastructure_models_roundtrip(test_engine: Engine) -> None:
    session_factory = create_session_factory(test_engine)
    with session_factory() as session:
        assert isinstance(session, Session)
        meta = SystemMetadata(
            key="schema_stage",
            value="sprint_1_infrastructure",
            description="Initial platform infrastructure metadata.",
        )
        event = AuditEvent(
            event_type="system.health_verified",
            actor_type="system",
            request_id="req-db-test",
            payload={"sprint": 1},
        )
        session.add_all([meta, event])
        session.commit()

    with session_factory() as verify_session:
        fetched_meta = verify_session.scalar(
            select(SystemMetadata).where(SystemMetadata.key == "schema_stage")
        )
        fetched_event = verify_session.scalar(
            select(AuditEvent).where(AuditEvent.request_id == "req-db-test")
        )

        assert fetched_meta is not None
        assert fetched_meta.value == "sprint_1_infrastructure"
        assert fetched_event is not None
        assert fetched_event.event_type == "system.health_verified"
        assert fetched_event.payload == {"sprint": 1}
