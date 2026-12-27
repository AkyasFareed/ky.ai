"""Durable job queue and daily budget ledger (PostgreSQL SKIP LOCKED; SQLite fallback)."""

import hashlib
from datetime import UTC, date, datetime, timedelta
from typing import Any

from sqlalchemy import and_, func, or_, select, update
from sqlalchemy.orm import Session

from app.acquisition.config import AcquisitionSettings
from app.models.acquisition import AcquisitionBudget, AcquisitionJob


class QuotaExceeded(Exception):
    """Raised when a connector's daily budget is exhausted."""

    def __init__(self, connector: str, kind: str) -> None:
        super().__init__(f"Kuota harian {kind} untuk konektor '{connector}' sudah habis.")
        self.connector = connector
        self.kind = kind


def utcnow() -> datetime:
    return datetime.now(UTC)


def as_aware(value: datetime | None) -> datetime | None:
    if value is None:
        return None
    return value.replace(tzinfo=UTC) if value.tzinfo is None else value


def short_hash(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()[:20]


def enqueue_job(
    db: Session,
    *,
    job_type: str,
    connector: str,
    idempotency_key: str,
    settings: AcquisitionSettings,
    subject_key: str | None = None,
    external_id: str | None = None,
    payload: dict[str, Any] | None = None,
    priority: int = 100,
) -> tuple[AcquisitionJob, bool]:
    """Insert a job unless one with the same idempotency key exists. Returns (job, created)."""
    key = idempotency_key[:255]
    existing = db.scalar(select(AcquisitionJob).where(AcquisitionJob.idempotency_key == key))
    if existing is not None:
        return existing, False
    for pending in db.new:  # same-transaction duplicates not yet flushed
        if isinstance(pending, AcquisitionJob) and pending.idempotency_key == key:
            return pending, False
    job = AcquisitionJob(
        job_type=job_type,
        connector=connector,
        subject_key=subject_key,
        external_id=external_id,
        payload=payload or {},
        status="queued",
        priority=priority,
        attempts=0,
        max_attempts=settings.ACQUISITION_MAX_ATTEMPTS,
        idempotency_key=key,
    )
    db.add(job)
    db.flush()
    return job, True


def _claimable(now: datetime) -> Any:
    return or_(
        and_(
            AcquisitionJob.status == "queued",
            or_(AcquisitionJob.next_attempt_at.is_(None), AcquisitionJob.next_attempt_at <= now),
        ),
        # Lease expired: the run that held it crashed or timed out -> recover.
        and_(AcquisitionJob.status == "running", AcquisitionJob.locked_until < now),
    )


def claim_jobs(
    db: Session,
    *,
    connectors: list[str],
    worker_id: str,
    settings: AcquisitionSettings,
    limit: int = 1,
    job_type: str | None = None,
    now: datetime | None = None,
) -> tuple[list[AcquisitionJob], list[AcquisitionJob]]:
    """Lease up to ``limit`` due jobs. Returns (claimed, exhausted_recovered_jobs)."""
    if not connectors or limit <= 0:
        return [], []
    now = now or utcnow()
    stmt = (
        select(AcquisitionJob)
        .where(_claimable(now), AcquisitionJob.connector.in_(connectors))
        .order_by(AcquisitionJob.priority.asc(), AcquisitionJob.created_at.asc())
        .limit(limit)
    )
    if job_type:
        stmt = stmt.where(AcquisitionJob.job_type == job_type)
    if db.get_bind().dialect.name == "postgresql":
        stmt = stmt.with_for_update(skip_locked=True)
    claimed: list[AcquisitionJob] = []
    exhausted: list[AcquisitionJob] = []
    for job in db.scalars(stmt).all():
        recovered = job.status == "running"
        if recovered and job.attempts >= job.max_attempts:
            job.status = "failed"
            job.locked_until = None
            job.finished_at = now
            job.last_error = (job.last_error or "") + " | Proses terhenti di tengah jalan berulang kali."
            exhausted.append(job)
            continue
        job.status = "running"
        job.attempts += 1
        job.locked_until = now + timedelta(seconds=settings.ACQUISITION_LEASE_SEC)
        job.locked_by = worker_id
        if recovered:
            job.result = {**(job.result or {}), "lease_recovered": True}
        claimed.append(job)
    db.commit()
    return claimed, exhausted


def complete_job(job: AcquisitionJob, *, status: str = "succeeded", result: dict[str, Any] | None = None) -> None:
    job.status = status
    job.result = {**(job.result or {}), **(result or {})}
    job.locked_until = None
    job.locked_by = None
    job.finished_at = utcnow()
    job.last_error = None if status == "succeeded" else job.last_error


def fail_job(job: AcquisitionJob, error: str, settings: AcquisitionSettings, *, now: datetime | None = None) -> None:
    """Record a failure; requeue with exponential backoff until max_attempts."""
    now = now or utcnow()
    job.last_error = error[:2000]
    job.locked_until = None
    job.locked_by = None
    if job.attempts >= job.max_attempts:
        job.status = "failed"
        job.finished_at = now
        return
    delay = min(
        settings.ACQUISITION_BACKOFF_BASE_SEC * (2 ** max(job.attempts - 1, 0)),
        settings.ACQUISITION_BACKOFF_MAX_SEC,
    )
    job.status = "queued"
    job.next_attempt_at = now + timedelta(seconds=delay)


def release_job(job: AcquisitionJob) -> None:
    """Return a claimed job to the queue without counting an attempt (e.g. quota hit)."""
    job.status = "queued"
    job.attempts = max(job.attempts - 1, 0)
    job.locked_until = None
    job.locked_by = None


class BudgetLedger:
    """Per-connector daily counters. Consumption is an atomic conditional UPDATE."""

    def __init__(self, db: Session, settings: AcquisitionSettings) -> None:
        self._db = db
        self._settings = settings

    @staticmethod
    def today() -> date:
        return utcnow().date()

    def _row(self, connector: str, kind: str) -> AcquisitionBudget:
        day = self.today()
        row = self._db.scalar(
            select(AcquisitionBudget).where(
                AcquisitionBudget.connector == connector,
                AcquisitionBudget.kind == kind,
                AcquisitionBudget.day == day,
            )
        )
        limit = self._settings.budget_limit(connector, kind)
        if row is None:
            row = AcquisitionBudget(connector=connector, kind=kind, day=day, daily_limit=limit, used=0)
            self._db.add(row)
            self._db.flush()
        elif row.daily_limit != limit:
            row.daily_limit = limit
        return row

    def remaining(self, connector: str, kind: str) -> int:
        row = self._row(connector, kind)
        return max(row.daily_limit - row.used, 0)

    def consume(self, connector: str, kind: str, amount: int = 1) -> None:
        row = self._row(connector, kind)
        result = self._db.execute(
            update(AcquisitionBudget)
            .where(
                AcquisitionBudget.id == row.id,
                AcquisitionBudget.used + amount <= AcquisitionBudget.daily_limit,
            )
            .values(used=AcquisitionBudget.used + amount)
            .execution_options(synchronize_session=False)
        )
        if result.rowcount != 1:
            raise QuotaExceeded(connector, kind)
        self._db.commit()
        self._db.expire(row)

    def snapshot(self, connectors: list[str]) -> list[dict[str, Any]]:
        out: list[dict[str, Any]] = []
        for connector in connectors:
            for kind in ("mcp_calls", "embeddings"):
                row = self._db.scalar(
                    select(AcquisitionBudget).where(
                        AcquisitionBudget.connector == connector,
                        AcquisitionBudget.kind == kind,
                        AcquisitionBudget.day == self.today(),
                    )
                )
                out.append(
                    {
                        "connector": connector,
                        "kind": kind,
                        "daily_limit": self._settings.budget_limit(connector, kind),
                        "used_today": int(row.used) if row else 0,
                    }
                )
        return out


def count_by_status(db: Session) -> dict[str, int]:
    counts = {s: 0 for s in ("queued", "running", "succeeded", "failed", "skipped")}
    for status, n in db.execute(select(AcquisitionJob.status, func.count()).group_by(AcquisitionJob.status)):
        counts[str(status)] = int(n)
    return counts
