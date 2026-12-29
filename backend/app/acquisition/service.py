"""Autonomous acquisition runner, curation pipeline, licence cascade and reporting.

A run is bounded (max jobs + time budget < Vercel's 60s), checks the global
emergency stop before every job, honours per-connector daily budgets and rate
limits, and is idempotent: re-running never duplicates jobs, staging records,
books, or passages.
"""

import asyncio
import logging
import time
import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any

from sqlalchemy import distinct, func, select
from sqlalchemy.orm import Session

from app.acquisition.config import AcquisitionSettings, get_acquisition_settings
from app.acquisition.connectors.base import AcquiredItem, DiscoveredRef, KitabCitation, SubjectQuery
from app.acquisition.curation import (
    CheckOutcome,
    apply_license_policy,
    assess_risk,
    check_bibliographic,
    check_integrity,
    check_provenance,
    license_check,
)
from app.acquisition.jobs import (
    BudgetLedger,
    QuotaExceeded,
    _claimable,
    as_aware,
    claim_jobs,
    complete_job,
    count_by_status,
    enqueue_job,
    fail_job,
    release_job,
    short_hash,
    utcnow,
)
from app.acquisition.registry import get_connector
from app.acquisition.subjects import SUBJECT_SEEDS
from app.core.exceptions import ConflictError, NotFoundError
from app.core.logging import request_id_ctx
from app.core.security import ActorContext
from app.integrations.shamela.adapter import compute_content_hash, compute_dedup_key
from app.models.acquisition import (
    AcquisitionBook,
    AcquisitionControl,
    AcquisitionJob,
    AcquisitionRecordCheck,
    AcquisitionSubject,
)
from app.models.book import Edition
from app.models.enums import LicenseStatus, Madhhab, SourceType, StagingStatus, UserRole
from app.models.ingestion import IngestionStagingRecord
from app.models.knowledge import Passage
from app.models.retrieval import PassageEmbedding
from app.models.source import Source
from app.models.system import AuditEvent
from app.retrieval.eligibility import apply_public_passage_eligibility
from app.retrieval.normalization import normalize_arabic_search_text
from app.services.curation_service import validate_staging_record
from app.services.importer_service import KnowledgeImporterService

logger = logging.getLogger(__name__)

SYSTEM_ACTOR = ActorContext(actor_type="system", actor_id="system:acquisition", roles=(UserRole.ADMIN,))
_MADHHABS = {m.value for m in Madhhab}
# Seconds kept in reserve so a job started near the end still finishes before 60s.
_JOB_TIME_RESERVE_SEC = 12.0
_MAX_DISCOVERY_DEPTH = 5


@dataclass
class RunResult:
    processed: int = 0
    succeeded: int = 0
    failed: int = 0
    skipped: int = 0
    stopped_reason: str = "done"
    duration_ms: float = 0.0

    def as_dict(self) -> dict[str, Any]:
        return {
            "processed": self.processed,
            "succeeded": self.succeeded,
            "failed": self.failed,
            "skipped": self.skipped,
            "stopped_reason": self.stopped_reason,
            # True when the run stopped only because of its own time/job limit, so a
            # scheduler may immediately start another bounded run.
            "more_work": self.stopped_reason in {"time_budget", "max_jobs"},
            "duration_ms": round(self.duration_ms, 1),
        }


def _iso(value: datetime | None) -> str | None:
    value = as_aware(value)
    return value.isoformat() if value else None


class AcquisitionService:
    def __init__(
        self,
        db: Session,
        *,
        settings: AcquisitionSettings | None = None,
        connectors: dict[str, Any] | None = None,
        embedding_provider: Any | None = None,
        clock: Any = time.monotonic,
    ) -> None:
        self._db = db
        self._settings = settings or get_acquisition_settings()
        self._connector_overrides = connectors or {}
        self._connectors: dict[str, Any] = {}
        self._embedding_provider = embedding_provider
        self._ledger = BudgetLedger(db, self._settings)
        self._clock = clock
        self._last_call_at: dict[str, float] = {}
        self._worker_id = f"run-{uuid.uuid4().hex[:12]}"

    # ================================================================ audit/control
    def _audit(self, event_type: str, actor: ActorContext, *, resource_type: str | None = None,
               resource_id: str | None = None, payload: dict[str, Any] | None = None) -> None:
        self._db.add(
            AuditEvent(
                event_type=event_type,
                actor_type=actor.actor_type,
                actor_id=actor.actor_id,
                resource_type=resource_type,
                resource_id=resource_id,
                request_id=request_id_ctx.get(),
                payload=payload,
            )
        )

    def control(self) -> AcquisitionControl:
        row = self._db.get(AcquisitionControl, 1)
        if row is None:
            row = AcquisitionControl(id=1, paused=False)
            self._db.add(row)
            self._db.commit()
        return row

    def _is_paused(self) -> bool:
        self._db.expire_all()
        row = self._db.get(AcquisitionControl, 1)
        return bool(row and row.paused)

    def pause(self, reason: str, actor: ActorContext) -> dict[str, Any]:
        row = self.control()
        row.paused = True
        row.paused_reason = reason.strip() or "Dihentikan sementara oleh admin."
        row.paused_by = actor.actor_id
        row.paused_at = utcnow()
        self._audit("acquisition.paused", actor, resource_type="acquisition_control", resource_id="1",
                    payload={"reason": row.paused_reason})
        self._db.commit()
        return self.status()

    def resume(self, actor: ActorContext) -> dict[str, Any]:
        row = self.control()
        previous = row.paused_reason
        row.paused = False
        row.paused_reason = None
        row.paused_by = actor.actor_id
        row.paused_at = None
        self._audit("acquisition.resumed", actor, resource_type="acquisition_control", resource_id="1",
                    payload={"previous_reason": previous})
        self._db.commit()
        return self.status()

    # ================================================================ subjects
    def seed_subjects(self) -> int:
        created = 0
        existing = {s.key for s in self._db.scalars(select(AcquisitionSubject)).all()}
        for seed in SUBJECT_SEEDS:
            if seed.key in existing:
                continue
            self._db.add(
                AcquisitionSubject(
                    key=seed.key,
                    label_id=seed.label_id,
                    label_ar=seed.label_ar,
                    keywords_ar=list(seed.keywords_ar),
                    keywords_id=list(seed.keywords_id),
                    risk_level=seed.risk_level,
                    priority=seed.priority,
                    enabled=True,
                )
            )
            created += 1
        if created:
            self._db.commit()
        return created

    def _subject_categories(self, key: str) -> list[int]:
        for seed in SUBJECT_SEEDS:
            if seed.key == key:
                return list(seed.category_ids) if seed.category_ids is not None else list(
                    self._settings.ACQUISITION_FIQH_CATEGORY_IDS
                )
        return list(self._settings.ACQUISITION_FIQH_CATEGORY_IDS)

    def _discovery_date_to(self) -> int | None:
        s = self._settings
        if s.ACQUISITION_LICENSE_POLICY == "classical_public_domain" and s.ACQUISITION_PD_TRUST_SHAMELA_DATE_FILTER:
            return s.ACQUISITION_PD_MAX_DEATH_YEAR_HIJRI
        return None

    def enqueue_due_discoveries(self, *, subject_keys: list[str] | None = None) -> int:
        """Enqueue one discovery job per due subject (idempotent per re-discovery window)."""
        hours = self._settings.ACQUISITION_REDISCOVER_AFTER_HOURS
        window = int(utcnow().timestamp() // (hours * 3600))
        now = utcnow()
        created = 0
        stmt = select(AcquisitionSubject).where(AcquisitionSubject.enabled.is_(True)).order_by(
            AcquisitionSubject.priority.asc(), AcquisitionSubject.key.asc()
        )
        for subject in self._db.scalars(stmt).all():
            if subject_keys is not None and subject.key not in subject_keys:
                continue
            last = as_aware(subject.last_discovered_at)
            if subject_keys is None and last is not None and now - last < timedelta(hours=hours):
                continue
            cats = self._subject_categories(subject.key)
            date_to = self._discovery_date_to()
            _job, was_created = enqueue_job(
                self._db,
                job_type="discover_subject",
                connector="shamela",
                subject_key=subject.key,
                idempotency_key=f"discover:shamela:{subject.key}:{','.join(map(str, cats))}:{date_to}:w{window}",
                payload={"category_ids": cats, "date_to": date_to, "depth": 0},
                priority=subject.priority,
                settings=self._settings,
            )
            created += int(was_created)
        self._db.commit()
        return created

    # ================================================================ connectors
    def _connector(self, name: str) -> Any | None:
        if name in self._connectors:
            return self._connectors[name]
        conn = self._connector_overrides.get(name) or get_connector(name)
        if conn is not None and hasattr(conn, "before_call"):
            async def _before(name: str = name) -> None:
                await self._rate_limit(name)
                self._ledger.consume(name, "mcp_calls")

            conn.before_call = _before
        self._connectors[name] = conn
        return conn

    async def _rate_limit(self, name: str) -> None:
        gap = self._settings.ACQUISITION_MIN_SECONDS_BETWEEN_CALLS
        last = self._last_call_at.get(name)
        if last is not None and gap > 0:
            wait = gap - (time.monotonic() - last)
            if wait > 0:
                await asyncio.sleep(wait)
        self._last_call_at[name] = time.monotonic()

    async def _charge_if_no_hook(self, conn: Any, name: str) -> None:
        if not hasattr(conn, "before_call"):
            await self._rate_limit(name)
            self._ledger.consume(name, "mcp_calls")

    # ================================================================ live lookup
    async def acquire_for_question(
        self, queries_ar: list[str] | tuple[str, ...], *, max_pages: int = 5,
        deadline: float | None = None, embed_deadline: float | None = None,
    ) -> dict[str, Any]:
        """Search Shamela for one user question and ingest the best pages right now.

        Same rules as the scheduled pipeline: licence policy, integrity/provenance checks,
        quarantine, daily quotas and the emergency pause. Only pages that pass become
        public ``auto_checked`` passages. Returns a small report for the answer response.
        """
        report: dict[str, Any] = {"attempted": False, "found": 0, "imported": 0, "reason": None}
        queries = [q for q in queries_ar if q.strip()][:3]
        if not queries:
            report["reason"] = "no_queries"
            return report
        if not self._settings.ACQUISITION_ENABLED or self._is_paused():
            report["reason"] = "paused"
            return report
        if self._ledger.remaining("shamela", "mcp_calls") < 2:
            report["reason"] = "quota"
            return report
        conn = self._connector("shamela")
        if conn is None:
            report["reason"] = "connector_unavailable"
            return report
        report["attempted"] = True
        if hasattr(conn, "discovery_date_to"):
            conn.discovery_date_to = self._discovery_date_to()
        subject = SubjectQuery(
            key="live_question", label_id="Pertanyaan pengguna", keywords_ar=tuple(queries),
            keywords_id=(), category_hints=tuple(str(c) for c in self._settings.ACQUISITION_FIQH_CATEGORY_IDS),
        )
        try:
            # Ask for more hits than we fetch: the best pages are often already stored,
            # and re-fetching them adds nothing for this question.
            page = await conn.discover(subject, limit=max_pages * 3)
        except QuotaExceeded:
            report["reason"] = "quota"
            return report
        refs = list(page.items)
        report["found"] = len(refs)
        self._register_refs("shamela", refs, None, priority=30)
        self._db.commit()
        known = set(self._db.scalars(select(AcquisitionRecordCheck.external_id).where(
            AcquisitionRecordCheck.connector == "shamela",
            AcquisitionRecordCheck.external_id.in_([r.external_id for r in refs]),
        )).all()) if refs else set()
        licensed: list[str] = []
        for ref in refs:
            book = self._book_by_key("shamela", ref.book_external_id or ref.external_id)
            if book is not None and book.license_status == "approved":
                licensed.append(ref.external_id)
        wanted = [ext for ext in licensed if ext not in known][:max_pages]
        report["already_stored"] = len([ext for ext in licensed if ext in known])
        if not licensed:
            report["reason"] = "no_licensed_pages"
            return report
        if not wanted:
            report["reason"] = "already_in_corpus"
            return report
        if deadline is not None and self._clock() > deadline:
            report["reason"] = "time_budget"
            return report
        try:
            fetched = await conn.fetch_many(wanted)
        except QuotaExceeded:
            report["reason"] = "quota"
            return report
        new_passages: list[uuid.UUID] = []
        for ext in wanted:
            value = fetched.get(ext)
            if value is None or isinstance(value, Exception):
                continue
            job = self._db.scalar(select(AcquisitionJob).where(
                AcquisitionJob.idempotency_key == f"fetch:shamela:{ext}"))
            try:
                status, res = self._ingest_item(value, job)
                if job is not None and job.status in ("queued", "running"):
                    complete_job(job, status=status, result={**res, "via": "live_question"})
                self._db.commit()
                if res.get("outcome") == "imported":
                    report["imported"] += 1
                    check = self._db.scalar(select(AcquisitionRecordCheck).where(
                        AcquisitionRecordCheck.staging_record_id == uuid.UUID(res["staging_record_id"])))
                    if check is not None and check.passage_id is not None:
                        new_passages.append(check.passage_id)
            except Exception as exc:  # noqa: BLE001
                self._db.rollback()
                logger.warning("Live ingest failed for %s: %s", ext, exc)
        if report["imported"]:
            # Embed exactly the pages just added (not the older backlog) so this question
            # can find them now.
            report["embedded"] = self._embed_backlog(
                deadline=embed_deadline if embed_deadline is not None else deadline,
                limit=len(new_passages),
                passage_ids=new_passages,
            )
        report["reason"] = "ok" if report["imported"] else "nothing_passed_checks"
        return report

    # ================================================================ run loop
    async def run(self, *, max_jobs: int | None = None, actor: ActorContext = SYSTEM_ACTOR,
                  trigger: str = "manual") -> RunResult:
        start = self._clock()
        budget = self._settings.ACQUISITION_RUN_TIME_BUDGET_SEC
        max_jobs = max(1, min(max_jobs or self._settings.ACQUISITION_DEFAULT_MAX_JOBS, 100))
        result = RunResult()
        control = self.control()
        if not self._settings.ACQUISITION_ENABLED or control.paused:
            result.stopped_reason = "paused"
            result.duration_ms = (self._clock() - start) * 1000
            return result

        self.seed_subjects()
        if self._settings.ACQUISITION_AUTO_SEED_SUBJECTS:
            self.enqueue_due_discoveries()

        while result.processed < max_jobs:
            if self._clock() - start > budget - _JOB_TIME_RESERVE_SEC:
                result.stopped_reason = "time_budget"
                break
            if self._is_paused():
                result.stopped_reason = "paused"
                break
            due_connectors = self._due_connectors()
            if not due_connectors:
                result.stopped_reason = "done"
                break
            usable = [c for c in due_connectors if self._ledger.remaining(c, "mcp_calls") > 0]
            if not usable:
                result.stopped_reason = "quota"
                break
            claimed, exhausted = claim_jobs(
                self._db, connectors=usable, worker_id=self._worker_id, settings=self._settings, limit=1
            )
            for job in exhausted:
                self._audit("acquisition.job_failed", SYSTEM_ACTOR, resource_type="acquisition_job",
                            resource_id=str(job.id), payload={"reason": "lease_exhausted"})
                result.failed += 1
                result.processed += 1
            if exhausted:
                self._db.commit()
            if not claimed:
                if exhausted:
                    continue
                result.stopped_reason = "done"
                break
            batch = claimed
            head = claimed[0]
            if head.job_type == "fetch_page":
                room = min(self._settings.ACQUISITION_FETCH_BATCH_PAGES - 1, max_jobs - result.processed - 1)
                if room > 0:
                    more, _ = claim_jobs(self._db, connectors=[head.connector], worker_id=self._worker_id,
                                         settings=self._settings, limit=room, job_type="fetch_page")
                    batch = claimed + more
            try:
                statuses = await self._process_batch(batch)
            except QuotaExceeded:
                for job in batch:
                    if job.status == "running":
                        release_job(job)
                self._db.commit()
                result.stopped_reason = "quota"
                break
            for status in statuses:
                result.processed += 1
                if status == "succeeded":
                    result.succeeded += 1
                elif status == "skipped":
                    result.skipped += 1
                else:
                    result.failed += 1
        else:
            # Loop ended because max_jobs was reached: there is likely more work queued.
            result.stopped_reason = "max_jobs"

        if result.stopped_reason != "paused" and self._clock() - start < budget - 5:
            self._embed_backlog(deadline=start + budget - 3)

        result.duration_ms = (self._clock() - start) * 1000
        control = self.control()
        control.last_run_at = utcnow()
        control.last_run_summary = {**result.as_dict(), "trigger": trigger}
        self._audit("acquisition.run_completed", actor, resource_type="acquisition_control",
                    resource_id="1", payload={**result.as_dict(), "trigger": trigger})
        self._db.commit()
        return result

    def _due_connectors(self) -> list[str]:
        now = utcnow()
        rows = self._db.scalars(select(AcquisitionJob.connector).distinct().where(_claimable(now))).all()
        return sorted(str(r) for r in rows)

    async def _process_batch(self, batch: list[AcquisitionJob]) -> list[str]:
        head = batch[0]
        conn = self._connector(head.connector)
        if conn is None:
            for job in batch:
                complete_job(job, status="skipped", result={"reason": f"Konektor '{job.connector}' tidak tersedia."})
            self._db.commit()
            return ["skipped"] * len(batch)
        try:
            if head.job_type == "fetch_page":
                return await self._process_fetch(conn, batch)
            handler = {
                "discover_subject": self._process_discover_subject,
                "discover_kitab": self._process_discover_kitab,
                "license_probe": self._process_license_probe,
            }.get(head.job_type)
            if handler is None:
                complete_job(head, status="skipped", result={"reason": f"Jenis tugas '{head.job_type}' tidak dikenal."})
                self._db.commit()
                return ["skipped"]
            status, res = await handler(conn, head)
            complete_job(head, status=status, result=res)
            self._db.commit()
            return [status]
        except QuotaExceeded:
            raise
        except Exception as exc:  # noqa: BLE001 - every failure is recorded on the job
            self._db.rollback()
            logger.warning("Acquisition job %s failed: %s", head.id, type(exc).__name__)
            out = []
            for job in batch:
                job = self._db.get(AcquisitionJob, job.id) or job
                if job.status == "running":
                    fail_job(job, f"{type(exc).__name__}: {getattr(exc, 'message', str(exc))}", self._settings)
                    self._audit("acquisition.job_failed", SYSTEM_ACTOR, resource_type="acquisition_job",
                                resource_id=str(job.id), payload={"error": job.last_error, "attempts": job.attempts})
                out.append("failed")
            self._db.commit()
            return out

    # ================================================================ discovery
    async def _process_discover_subject(self, conn: Any, job: AcquisitionJob) -> tuple[str, dict[str, Any]]:
        await self._charge_if_no_hook(conn, job.connector)
        subject = self._db.get(AcquisitionSubject, job.subject_key) if job.subject_key else None
        if subject is None:
            return "skipped", {"reason": "Subjek tidak ditemukan."}
        payload = job.payload or {}
        cats = payload.get("category_ids") or self._subject_categories(subject.key)
        query = SubjectQuery(
            key=subject.key,
            label_id=subject.label_id,
            keywords_ar=tuple(subject.keywords_ar or ()),
            keywords_id=tuple(subject.keywords_id or ()),
            category_hints=tuple(str(c) for c in cats),
        )
        if hasattr(conn, "discovery_date_to"):
            conn.discovery_date_to = payload.get("date_to")
        page = await conn.discover(query, cursor=payload.get("cursor"),
                                   limit=self._settings.ACQUISITION_PAGES_PER_DISCOVERY)
        new_jobs = self._register_refs(job.connector, page.items, subject.key, priority=subject.priority + 1)
        depth = int(payload.get("depth") or 0)
        if page.next_cursor and depth + 1 < _MAX_DISCOVERY_DEPTH and page.items:
            enqueue_job(
                self._db,
                job_type="discover_subject",
                connector=job.connector,
                subject_key=subject.key,
                idempotency_key=f"discover:{job.connector}:{subject.key}:cursor:{short_hash(page.next_cursor)}",
                payload={**payload, "cursor": page.next_cursor, "depth": depth + 1},
                priority=subject.priority + 5,
                settings=self._settings,
            )
        subject.last_discovered_at = utcnow()
        return "succeeded", {"refs": len(page.items), "new_fetch_jobs": new_jobs}

    async def _process_discover_kitab(self, conn: Any, job: AcquisitionJob) -> tuple[str, dict[str, Any]]:
        if not hasattr(conn, "discover_kitab"):
            return "skipped", {"reason": "Konektor tidak mendukung pencarian kitab rujukan."}
        p = job.payload or {}
        citation = KitabCitation(kitab_title=p.get("kitab_title", ""), author=p.get("author"),
                                 arabic_excerpt=p.get("arabic_excerpt"))
        if not citation.kitab_title.strip():
            return "skipped", {"reason": "Judul kitab rujukan kosong."}
        refs = await conn.discover_kitab(citation, limit=3)
        new_jobs = self._register_refs(job.connector, refs, job.subject_key, priority=90)
        return ("succeeded" if refs else "skipped"), {"refs": len(refs), "new_fetch_jobs": new_jobs}

    async def _process_license_probe(self, conn: Any, job: AcquisitionJob) -> tuple[str, dict[str, Any]]:
        book = self._db.get(AcquisitionBook, uuid.UUID(str((job.payload or {}).get("book_id"))))
        if book is None or book.license_status != "pending" or not hasattr(conn, "probe_death_year_bound"):
            return "skipped", {"reason": "Tidak perlu diperiksa."}
        limit = self._settings.ACQUISITION_PD_MAX_DEATH_YEAR_HIJRI
        within = await conn.probe_death_year_bound(book.external_book_id, limit)
        meta = dict(book.metadata_json or {})
        meta["death_year_probe"] = {"date_to": limit, "within": within, "at": utcnow().isoformat()}
        book.metadata_json = meta
        if within:
            book.author_death_year_upper_bound_hijri = limit
            book.death_year_source = (
                f"Syamilah MCP shamela_find_scoped(book_ids=[{book.external_book_id}], date_to={limit}) "
                "menerima kitab ini (tanggal katalog = tahun wafat pengarang, Hijriah)."
            )
            if apply_license_policy(book, self._settings):
                self._audit_license(book, SYSTEM_ACTOR, policy=True)
                self._db.flush()
                self.cascade_book_license(book, SYSTEM_ACTOR)
        return "succeeded", {"within_pd_bound": within}

    def _register_refs(self, connector: str, refs: list[DiscoveredRef], subject_key: str | None,
                       *, priority: int) -> int:
        created = 0
        for ref in refs:
            book = self._upsert_book_from_ref(connector, ref)
            if book.license_status in ("restricted", "rejected"):
                continue
            _job, was_created = enqueue_job(
                self._db,
                job_type="fetch_page",
                connector=connector,
                subject_key=subject_key,
                external_id=ref.external_id,
                idempotency_key=f"fetch:{connector}:{ref.external_id}",
                payload={"book_id": str(book.id), "title": ref.title},
                priority=priority,
                settings=self._settings,
            )
            created += int(was_created)
        self._db.flush()
        return created

    def _book_by_key(self, connector: str, key: str) -> AcquisitionBook | None:
        book = self._db.scalar(
            select(AcquisitionBook).where(
                AcquisitionBook.connector == connector, AcquisitionBook.external_book_id == key
            )
        )
        if book is None:
            for pending in self._db.new:
                if (isinstance(pending, AcquisitionBook) and pending.connector == connector
                        and pending.external_book_id == key):
                    return pending
        return book

    def _upsert_book_from_ref(self, connector: str, ref: DiscoveredRef) -> AcquisitionBook:
        key = ref.book_external_id or ref.external_id
        book = self._book_by_key(connector, key)
        raw = ref.raw_metadata or {}
        madhhab = ref.madhhab_hint if ref.madhhab_hint in _MADHHABS else None
        if book is None:
            book = AcquisitionBook(
                connector=connector,
                external_book_id=key,
                title=ref.title,
                author_name=ref.author_name,
                madhhab=madhhab,
                category=",".join(str(c) for c in raw.get("category_ids") or []) or None,
                license_status="pending",
                status="discovered",
                metadata_json={"first_seen_via": raw.get("tool"), "strict_category_scope": raw.get("strict_category_scope")},
            )
            self._db.add(book)
            self._db.flush()
            self._audit("acquisition.book_discovered", SYSTEM_ACTOR, resource_type="acquisition_book",
                        resource_id=str(book.id), payload={"connector": connector, "external_book_id": key,
                                                           "title": ref.title, "author": ref.author_name})
        else:
            book.title = book.title or ref.title
            book.author_name = book.author_name or ref.author_name
            if madhhab and not book.madhhab:
                book.madhhab = madhhab
        date_to = raw.get("date_to")
        bound = book.author_death_year_upper_bound_hijri
        attested = isinstance(date_to, int) and connector == "shamela" and raw.get("strict_category_scope")
        if attested and (bound is None or date_to < bound):
            book.author_death_year_upper_bound_hijri = date_to
            book.death_year_source = (
                f"Syamilah MCP {raw.get('tool')} dengan filter date_to={date_to} mengembalikan kitab ini "
                "(tanggal katalog = tahun wafat pengarang, Hijriah)."
            )
        if apply_license_policy(book, self._settings):
            self._audit_license(book, SYSTEM_ACTOR, policy=True)
        elif (
            book.license_status == "pending"
            and connector == "shamela"
            and self._settings.ACQUISITION_LICENSE_POLICY == "classical_public_domain"
            and self._settings.ACQUISITION_PD_TRUST_SHAMELA_DATE_FILTER
            and book.author_death_year_hijri is None
            and book.author_death_year_upper_bound_hijri is None
            and key.isdigit()
        ):
            enqueue_job(self._db, job_type="license_probe", connector="shamela",
                        idempotency_key=f"license_probe:shamela:{key}:{self._settings.ACQUISITION_PD_MAX_DEATH_YEAR_HIJRI}",
                        payload={"book_id": str(book.id)}, priority=80, settings=self._settings)
        return book

    # ================================================================ fetching & staging
    async def _process_fetch(self, conn: Any, batch: list[AcquisitionJob]) -> list[str]:
        ids = [j.external_id or "" for j in batch]
        if hasattr(conn, "fetch_many"):
            fetched = await conn.fetch_many(ids)
        else:
            fetched = {}
            for ext in ids:
                await self._charge_if_no_hook(conn, batch[0].connector)
                try:
                    fetched[ext] = await conn.fetch(ext)
                except QuotaExceeded:
                    raise
                except Exception as exc:  # noqa: BLE001
                    fetched[ext] = exc
        statuses: list[str] = []
        for job in batch:
            value = fetched.get(job.external_id or "")
            if value is None or isinstance(value, Exception):
                if isinstance(value, QuotaExceeded):
                    raise value
                msg = "Halaman tidak dikembalikan oleh sumber." if value is None else (
                    f"{type(value).__name__}: {getattr(value, 'message', str(value))}")
                fail_job(job, msg, self._settings)
                statuses.append("failed")
                continue
            try:
                status, res = self._ingest_item(value, job)
                complete_job(job, status=status, result=res)
                statuses.append(status)
                self._db.commit()
            except QuotaExceeded:
                raise
            except Exception as exc:  # noqa: BLE001
                self._db.rollback()
                job = self._db.get(AcquisitionJob, job.id) or job
                fail_job(job, f"{type(exc).__name__}: {exc}", self._settings)
                statuses.append("failed")
                self._db.commit()
        self._db.commit()
        if statuses and any(s == "succeeded" for s in statuses):
            self._embed_recent()
        return statuses

    def _book_for_item(self, item: AcquiredItem, job: AcquisitionJob | None) -> AcquisitionBook:
        raw = item.raw_metadata or {}
        key = None
        if job is not None and (job.payload or {}).get("book_id"):
            book = self._db.get(AcquisitionBook, uuid.UUID(str(job.payload["book_id"])))
            if book is not None:
                return book
        if item.connector == "shamela" and isinstance(raw.get("book_id"), int):
            key = str(raw["book_id"])
        key = key or raw.get("book_external_id") or f"{item.connector}:site"
        book = self._book_by_key(item.connector, str(key))
        if book is None:
            book = AcquisitionBook(
                connector=item.connector, external_book_id=str(key),
                title=item.book_title_arabic or item.title, author_name=item.author_name,
                author_death_year_hijri=item.author_death_year_hijri,
                death_year_source=("metadata konektor" if item.author_death_year_hijri else None),
                license_status="pending", status="discovered", metadata_json={"created_from": "fetch"},
            )
            self._db.add(book)
            self._db.flush()
            apply_license_policy(book, self._settings)
        return book

    def _ingest_item(self, item: AcquiredItem, job: AcquisitionJob | None) -> tuple[str, dict[str, Any]]:
        subject_key = job.subject_key if job else None
        # Seed-only connectors (e.g. PISS-KTB, copyrighted): never stage text; keep a
        # restricted title + URL record and use their kitab citations as discovery seeds.
        if (item.connector in self._settings.ACQUISITION_SEED_ONLY_CONNECTORS
                or item.license_hint == "copyrighted_restricted"):
            seeds = self.enqueue_kitab_citations(item.cited_kitab, subject_key=subject_key)
            self._record_link_only(item)
            return "succeeded", {"seed_only": True, "kitab_seeds": seeds}

        book = self._book_for_item(item, job)
        if book.license_status in ("restricted", "rejected"):
            return "skipped", {"reason": "Lisensi kitab dibatasi/ditolak; teks tidak disimpan."}
        raw = item.raw_metadata or {}
        if not (item.original_text or "").strip():
            raise ValueError("Teks kosong: halaman tidak berisi teks dari sumber.")

        provider = getattr(self._connectors.get(item.connector), "provider", None) or item.connector
        content_hash = compute_content_hash(item.original_text)
        book_int = raw.get("book_id") if isinstance(raw.get("book_id"), int) else None
        page_int = raw.get("page_id") if isinstance(raw.get("page_id"), int) else None
        dedup_key = compute_dedup_key(provider=provider, content_hash=content_hash, external_book_id=book_int,
                                      external_page_id=page_int, locator_value=item.printed_page_label or item.external_id)
        existing = self._db.scalar(select(IngestionStagingRecord).where(IngestionStagingRecord.dedup_key == dedup_key))
        if existing is not None:
            existing.retrieved_at = utcnow()
            return "skipped", {"reason": "Tidak berubah (sudah pernah disimpan).", "staging_record_id": str(existing.id)}

        # Update detection: same external page, different content -> supersede old record.
        superseded: list[str] = []
        for old in self._db.scalars(select(AcquisitionRecordCheck).where(
                AcquisitionRecordCheck.connector == item.connector,
                AcquisitionRecordCheck.external_id == item.external_id,
                AcquisitionRecordCheck.outcome != "superseded")).all():
            old.outcome = "superseded"
            superseded.append(str(old.staging_record_id))
            if old.passage_id:
                passage = self._db.get(Passage, old.passage_id)
                if passage is not None and passage.review_level == "auto_checked":
                    passage.auto_checks_passed = False

        title = item.book_title_arabic or item.title or book.title
        author = item.author_name or book.author_name
        page_numbers = list(item.page_numbers)
        madhhab = item.madhhab_hint if item.madhhab_hint in _MADHHABS else book.madhhab
        is_book = item.source_type == SourceType.CLASSICAL_BOOK
        record = IngestionStagingRecord(
            provider=provider,
            source_type=item.source_type.value,
            staging_status=StagingStatus.PENDING.value,
            license_status=book.license_status if book.license_status in {s.value for s in LicenseStatus} else "pending",
            license_evidence=book.license_evidence,
            metadata_only=False,
            original_arabic_text=item.original_text,
            normalized_search_text=normalize_arabic_search_text(item.original_text),
            footnotes_text=item.footnotes_text,
            book_title_arabic=(title or None) and title[:500],
            book_title_latin=item.book_title_latin,
            author_name=(author or None) and author[:255],
            edition_identifier=item.edition_identifier,
            publisher=item.publisher,
            volume_number=item.volume_number if (item.volume_number or 0) >= 1 else None,
            printed_page_label=item.printed_page_label,
            page_numbers_json=page_numbers or None,
            locator_type=None if is_book else "section",
            locator_value=None if is_book else item.external_id[:255],
            madhhab=madhhab,
            external_source_url=item.source_url,
            external_reference_id=item.external_id[:128],
            mcp_tool_name=raw.get("tool") if isinstance(raw.get("tool"), str) else None,
            retrieved_at=utcnow(),
            content_hash=content_hash,
            dedup_key=dedup_key,
            raw_payload_json={k: v for k, v in raw.items() if k != "text"},
        )
        record.validation_errors_json = validate_staging_record(record)
        self._db.add(record)
        self._db.flush()

        subject = self._db.get(AcquisitionSubject, subject_key) if subject_key else None
        outcome = CheckOutcome()
        ok, reasons = check_provenance(item.connector, item.external_id, item.source_url, raw)
        outcome.add("provenance", ok, reasons)
        ok, reasons, metrics = check_integrity(item.original_text, raw, self._settings)
        outcome.add("integrity", ok, reasons, metrics=metrics)
        ok, reasons = check_bibliographic(title=title, author=author, page_label=item.printed_page_label,
                                          page_numbers=page_numbers if is_book else [1],
                                          book_external_id=book.external_book_id)
        outcome.add("bibliographic", ok, reasons, author_source=("item" if item.author_name else "book_registry"))
        lic_state, lic_reasons = license_check(book)
        outcome.add("license", lic_state == "approved", lic_reasons, policy=self._settings.ACQUISITION_LICENSE_POLICY,
                    evidence=book.license_evidence)
        risk, risk_reasons = assess_risk(subject.risk_level if subject else None, item.original_text)
        outcome.risk_level = risk
        outcome.add("risk", True, risk_reasons, level=risk)
        if superseded:
            outcome.checks["update"] = {"passed": True, "reasons": ["Versi baru dari halaman yang sudah ada."],
                                        "superseded_staging_record_ids": superseded}

        if not outcome.integrity_passed:
            state = "quarantined"
        elif lic_state == "approved":
            state = "imported"
        elif lic_state == "restricted":
            state = "license_restricted"
        else:
            state = "awaiting_license"
        check = AcquisitionRecordCheck(
            staging_record_id=record.id, book_id=book.id, connector=item.connector, subject_key=subject_key,
            external_id=item.external_id, checks=outcome.checks,
            reasons=outcome.blocking_reasons if state == "quarantined" else [r for c in outcome.checks.values() for r in c.get("reasons", [])],
            integrity_passed=outcome.integrity_passed, risk_level=risk, outcome="pending",
        )
        self._db.add(check)
        self._db.flush()
        if state == "imported":
            self._import(record, check, book, outcome.report())
        else:
            check.outcome = state
        if state == "quarantined":
            record.last_error = "; ".join(outcome.blocking_reasons)[:2000]
        book.status = "acquired"
        book.last_acquired_at = utcnow()
        self._audit("acquisition.record_checked", SYSTEM_ACTOR, resource_type="ingestion_staging_record",
                    resource_id=str(record.id), payload={"outcome": check.outcome, "risk_level": risk,
                                                         "reasons": check.reasons[:10]})
        seeds = self.enqueue_kitab_citations(item.cited_kitab, subject_key=subject_key)
        return "succeeded", {"outcome": check.outcome, "staging_record_id": str(record.id), "kitab_seeds": seeds}

    def _record_link_only(self, item: AcquiredItem) -> None:
        """Keep only title + canonical URL for a seed-only (restricted) item. No text stored."""
        key = f"item:{item.external_id}"[:128]
        book = self._book_by_key(item.connector, key)
        if book is None:
            book = AcquisitionBook(
                connector=item.connector, external_book_id=key, title=(item.title or "")[:500] or None,
                author_name=None, license_status="restricted",
                license_evidence="Sumber berhak cipta (copyrighted_restricted): hanya judul dan tautan yang disimpan; "
                                 "teks tidak pernah ditampilkan ke publik. Dipakai sebagai petunjuk pencarian kitab.",
                license_decided_by="system:seed_only_connector", license_decided_at=utcnow(),
                status="metadata_only",
                metadata_json={"canonical_url": item.source_url, "seed_only": True, "license_hint": item.license_hint},
            )
            self._db.add(book)
            self._db.flush()

    def enqueue_kitab_citations(self, citations: tuple[KitabCitation, ...] | list[KitabCitation],
                                *, subject_key: str | None) -> int:
        created = 0
        for cit in citations or ():
            title = (cit.kitab_title or "").strip()
            if not title:
                continue
            norm = normalize_arabic_search_text(title)
            _job, was_created = enqueue_job(
                self._db, job_type="discover_kitab", connector="shamela", subject_key=subject_key,
                external_id=title[:255], idempotency_key=f"kitab:shamela:{short_hash(norm + '|' + (cit.author or ''))}",
                payload={"kitab_title": title[:200], "author": cit.author, "arabic_excerpt": (cit.arabic_excerpt or None) and cit.arabic_excerpt[:200]},
                priority=90, settings=self._settings,
            )
            created += int(was_created)
        return created

    def _import(self, record: IngestionStagingRecord, check: AcquisitionRecordCheck, book: AcquisitionBook,
                report: dict[str, Any]) -> None:
        passage = KnowledgeImporterService(self._db).import_auto_checked(
            record,
            source_key=f"{book.connector}:{book.external_book_id}",
            book_title=record.book_title_arabic or book.title or book.external_book_id,
            author_name=record.author_name or book.author_name or "",
            license_evidence=book.license_evidence,
            check_report=report,
            risk_level=check.risk_level,
            actor=SYSTEM_ACTOR,
        )
        check.passage_id = passage.id
        check.outcome = "imported"

    # ================================================================ embeddings
    def _embed_recent(self) -> None:
        self._embed_backlog(deadline=None, limit=self._settings.ACQUISITION_FETCH_BATCH_PAGES)

    def _embed_backlog(self, *, deadline: float | None, limit: int = 50,
                       passage_ids: list[uuid.UUID] | None = None) -> int:
        if not self._settings.ACQUISITION_EMBED_AFTER_IMPORT or self._embedding_provider is None:
            return 0
        from app.retrieval.embeddings import EmbeddingError, EmbeddingPipelineService

        pipeline = EmbeddingPipelineService(self._db, self._embedding_provider)
        done = 0
        stmt = select(AcquisitionRecordCheck).where(
            AcquisitionRecordCheck.outcome == "imported",
            AcquisitionRecordCheck.embedded.is_(False),
            AcquisitionRecordCheck.passage_id.is_not(None),
        )
        if passage_ids is not None:
            stmt = stmt.where(AcquisitionRecordCheck.passage_id.in_(passage_ids))
        checks = self._db.scalars(stmt.order_by(AcquisitionRecordCheck.created_at.asc()).limit(limit)).all()
        for check in checks:
            if deadline is not None and self._clock() > deadline:
                break
            passage = self._db.get(Passage, check.passage_id)
            if passage is None:
                continue
            try:
                self._ledger.consume(check.connector, "embeddings")
            except QuotaExceeded:
                break
            try:
                pipeline.upsert_passage_embedding(passage)
                check.embedded = True
                self._db.commit()
                done += 1
            except EmbeddingError as exc:
                self._db.rollback()
                logger.warning("Embedding failed for passage %s: %s", passage.id, exc)
                break
        return done

    # ================================================================ licence decisions
    def _audit_license(self, book: AcquisitionBook, actor: ActorContext, *, policy: bool) -> None:
        self._audit("acquisition.book_license_decided", actor, resource_type="acquisition_book",
                    resource_id=str(book.id), payload={"decision": book.license_status, "evidence": book.license_evidence,
                                                       "by_policy": policy, "title": book.title})

    def decide_book_license(self, book_id: uuid.UUID, decision: str, evidence: str,
                            actor: ActorContext) -> dict[str, Any]:
        book = self._db.get(AcquisitionBook, book_id)
        if book is None:
            raise NotFoundError(f"Kitab '{book_id}' tidak ditemukan.")
        if decision == "approved" and (book.metadata_json or {}).get("seed_only"):
            raise ConflictError("Sumber ini berhak cipta dan hanya dipakai sebagai petunjuk; tidak boleh dipublikasikan.")
        book.license_status = decision
        book.license_evidence = evidence.strip()
        book.license_decided_by = actor.actor_id
        book.license_decided_at = utcnow()
        self._audit_license(book, actor, policy=False)
        self._db.flush()
        affected = self.cascade_book_license(book, actor)
        self._db.commit()
        item = self.book_item(book)
        item["cascade"] = affected
        return item

    def cascade_book_license(self, book: AcquisitionBook, actor: ActorContext) -> dict[str, int]:
        """Apply a book-level licence decision to all of its staged and imported passages."""
        imported = restricted = 0
        checks = self._db.scalars(select(AcquisitionRecordCheck).where(
            AcquisitionRecordCheck.book_id == book.id, AcquisitionRecordCheck.outcome != "superseded")).all()
        for check in checks:
            record = self._db.get(IngestionStagingRecord, check.staging_record_id)
            if record is None:
                continue
            record.license_status = book.license_status
            record.license_evidence = book.license_evidence
            lic = dict(check.checks or {})
            state, reasons = license_check(book)
            lic["license"] = {"passed": state == "approved", "reasons": reasons, "evidence": book.license_evidence}
            check.checks = lic
            if book.license_status == "approved":
                if not check.integrity_passed:
                    continue
                if check.passage_id is not None:
                    self._set_passage_license(check.passage_id, LicenseStatus.APPROVED.value)
                    check.outcome = "imported"
                elif record.imported_passage_id is None:
                    report = {"checked_at": utcnow().isoformat(), "checks": check.checks,
                              "risk_level": check.risk_level,
                              "review_note": "Dicek otomatis oleh sistem, belum diperiksa ulama."}
                    self._import(record, check, book, report)
                imported += 1
            else:
                if check.passage_id is not None:
                    self._set_passage_license(check.passage_id, LicenseStatus.RESTRICTED.value)
                if check.outcome != "quarantined":
                    check.outcome = "license_restricted"
                restricted += 1
        self._audit("acquisition.license_cascade", actor, resource_type="acquisition_book", resource_id=str(book.id),
                    payload={"decision": book.license_status, "imported": imported, "restricted": restricted})
        self._db.flush()
        return {"imported": imported, "restricted": restricted}

    def _set_passage_license(self, passage_id: uuid.UUID, status: str) -> None:
        passage = self._db.get(Passage, passage_id)
        if passage is None or passage.review_level != "auto_checked":
            return
        source = self._db.get(Source, passage.source_id)
        if source is not None:
            source.license_status = status
        if passage.edition_id:
            edition = self._db.get(Edition, passage.edition_id)
            if edition is not None:
                edition.license_status = status

    # ================================================================ reporting
    def _public_passage_ids_subquery(self) -> Any:
        return apply_public_passage_eligibility(select(Passage.id)).subquery()

    def status(self) -> dict[str, Any]:
        control = self.control()
        db = self._db
        public_ids = self._public_passage_ids_subquery()

        def scalar(stmt: Any) -> int:
            return int(db.scalar(stmt) or 0)

        connectors = sorted({"shamela", *[str(c) for c in db.scalars(select(AcquisitionJob.connector).distinct()).all()]})
        return {
            "paused": bool(control.paused),
            "paused_reason": control.paused_reason,
            "paused_by": control.paused_by,
            "paused_at": _iso(control.paused_at),
            "license_policy": self._settings.ACQUISITION_LICENSE_POLICY,
            "last_run_at": _iso(control.last_run_at),
            "jobs": count_by_status(db),
            "counts": {
                "discovered_books": scalar(select(func.count(AcquisitionBook.id)).where(AcquisitionBook.status != "metadata_only")),
                "acquired_books": scalar(select(func.count(AcquisitionBook.id)).where(AcquisitionBook.status == "acquired")),
                "staged_passages": scalar(select(func.count(AcquisitionRecordCheck.id))),
                "auto_checked_passages": scalar(select(func.count(Passage.id)).where(Passage.review_level == "auto_checked")),
                "scholar_reviewed_passages": scalar(select(func.count(Passage.id)).where(Passage.review_level == "scholar_reviewed")),
                "public_passages": scalar(select(func.count()).select_from(public_ids)),
                "restricted_passages": scalar(select(func.count(AcquisitionRecordCheck.id)).where(AcquisitionRecordCheck.outcome == "license_restricted")),
                "quarantined_passages": scalar(select(func.count(AcquisitionRecordCheck.id)).where(AcquisitionRecordCheck.outcome == "quarantined")),
                "embedded_passages": scalar(select(func.count(distinct(PassageEmbedding.passage_id)))),
                "books_awaiting_license": scalar(select(func.count(AcquisitionBook.id)).where(AcquisitionBook.license_status == "pending")),
            },
            "budgets": self._ledger.snapshot(connectors),
        }

    def coverage(self) -> dict[str, Any]:
        self.seed_subjects()
        db = self._db
        public_ids = self._public_passage_ids_subquery()
        enough = self._settings.ACQUISITION_COVERAGE_ENOUGH_MIN
        items = []
        for subject in db.scalars(select(AcquisitionSubject).order_by(AcquisitionSubject.priority, AcquisitionSubject.key)).all():
            base = select(AcquisitionRecordCheck).where(AcquisitionRecordCheck.subject_key == subject.key,
                                                        AcquisitionRecordCheck.outcome != "superseded").subquery()
            total = int(db.scalar(select(func.count()).select_from(base)) or 0)
            public = int(db.scalar(select(func.count()).select_from(base).where(base.c.passage_id.in_(select(public_ids.c.id)))) or 0)
            books = int(db.scalar(select(func.count(distinct(base.c.book_id)))) or 0)
            last = db.scalar(select(func.max(base.c.created_at)))
            status = "kosong" if public == 0 else ("tipis" if public < enough else "cukup")
            items.append({"key": subject.key, "label_id": subject.label_id, "label_ar": subject.label_ar,
                          "public_passages": public, "total_passages": total, "books": books,
                          "status": status, "last_acquired_at": _iso(last)})
        return {"subjects": items}

    def list_jobs(self, *, status: str | None, limit: int, offset: int) -> dict[str, Any]:
        stmt = select(AcquisitionJob)
        count = select(func.count(AcquisitionJob.id))
        if status:
            stmt = stmt.where(AcquisitionJob.status == status)
            count = count.where(AcquisitionJob.status == status)
        rows = self._db.scalars(stmt.order_by(AcquisitionJob.updated_at.desc(), AcquisitionJob.id).limit(limit).offset(offset)).all()
        return {
            "items": [{"id": str(j.id), "job_type": j.job_type, "connector": j.connector, "subject_key": j.subject_key,
                       "external_id": j.external_id, "status": j.status, "attempts": j.attempts, "last_error": j.last_error,
                       "created_at": _iso(j.created_at), "updated_at": _iso(j.updated_at)} for j in rows],
            "total": int(self._db.scalar(count) or 0),
        }

    def list_quarantine(self, *, limit: int, offset: int) -> dict[str, Any]:
        cond = AcquisitionRecordCheck.outcome == "quarantined"
        rows = self._db.execute(
            select(AcquisitionRecordCheck, IngestionStagingRecord)
            .join(IngestionStagingRecord, IngestionStagingRecord.id == AcquisitionRecordCheck.staging_record_id)
            .where(cond).order_by(AcquisitionRecordCheck.created_at.desc()).limit(limit).offset(offset)
        ).all()
        return {
            "items": [{"staging_record_id": str(rec.id), "book_title": rec.book_title_arabic,
                       "page_label": rec.printed_page_label, "reasons": list(chk.reasons or []),
                       "created_at": _iso(chk.created_at)} for chk, rec in rows],
            "total": int(self._db.scalar(select(func.count(AcquisitionRecordCheck.id)).where(cond)) or 0),
        }

    def book_item(self, book: AcquisitionBook) -> dict[str, Any]:
        public_ids = self._public_passage_ids_subquery()
        staged = int(self._db.scalar(select(func.count(AcquisitionRecordCheck.id)).where(AcquisitionRecordCheck.book_id == book.id)) or 0)
        public = int(self._db.scalar(select(func.count(AcquisitionRecordCheck.id)).where(
            AcquisitionRecordCheck.book_id == book.id, AcquisitionRecordCheck.passage_id.in_(select(public_ids.c.id)))) or 0)
        return {"id": str(book.id), "connector": book.connector, "external_book_id": book.external_book_id,
                "title": book.title, "author_name": book.author_name,
                "author_death_year_hijri": book.author_death_year_hijri,
                "license_status": book.license_status, "license_evidence": book.license_evidence,
                "passages_staged": staged, "passages_public": public}

    def list_books(self, *, license_status: str | None, limit: int, offset: int) -> dict[str, Any]:
        stmt = select(AcquisitionBook)
        count = select(func.count(AcquisitionBook.id))
        if license_status:
            stmt = stmt.where(AcquisitionBook.license_status == license_status)
            count = count.where(AcquisitionBook.license_status == license_status)
        rows = self._db.scalars(stmt.order_by(AcquisitionBook.created_at.asc(), AcquisitionBook.id).limit(limit).offset(offset)).all()
        return {"items": [self.book_item(b) for b in rows], "total": int(self._db.scalar(count) or 0)}

