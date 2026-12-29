"""Autonomous acquisition + automated curation tests (SQLite, mocked MCP and embeddings).

All texts, titles, and authors here are SYNTHETIC test fixtures; none of them is a
real kitab, quote, author, page, or death year.
"""

import asyncio
from datetime import timedelta

import pytest
from sqlalchemy import func, select
from sqlalchemy.orm import Session, sessionmaker

from app.acquisition.config import AcquisitionSettings, get_acquisition_settings
from app.acquisition.connectors.base import (
    AcquiredItem,
    DiscoveredRef,
    DiscoveryPage,
    KitabCitation,
)
from app.acquisition.jobs import enqueue_job, utcnow
from app.acquisition.service import SYSTEM_ACTOR, AcquisitionService
from app.api.v1.acquisition import (
    get_acquisition_connectors,
    get_acquisition_embedding_provider,
)
from app.core.exceptions import ConflictError
from app.models.acquisition import (
    AcquisitionBook,
    AcquisitionJob,
    AcquisitionRecordCheck,
)
from app.models.enums import SourceType
from app.models.ingestion import IngestionStagingRecord
from app.models.knowledge import Passage
from app.models.retrieval import PassageEmbedding
from app.retrieval.eligibility import apply_public_passage_eligibility
from app.retrieval.embeddings import EmbeddingSpec

SYN = "SYNTHETIC "
ARABIC = "هذا نص تجريبي مصطنع للاختبار فقط وليس من كتاب حقيقي ولا ينسب إلى أحد من العلماء "
GOOD_TEXT = SYN + ARABIC * 3
SHORT_TEXT = SYN + "نص قصير"
MOJIBAKE_TEXT = SYN + ARABIC * 3 + " Ø§Ù„Ø"


def make_settings(**overrides) -> AcquisitionSettings:
    base = {
        "ACQUISITION_LICENSE_POLICY": "manual",
        "ACQUISITION_AUTO_SEED_SUBJECTS": False,
        "ACQUISITION_MIN_SECONDS_BETWEEN_CALLS": 0.0,
        "ACQUISITION_DAILY_MCP_CALLS": 100,
        "ACQUISITION_DAILY_EMBEDDINGS": 100,
        "ACQUISITION_BACKOFF_BASE_SEC": 60,
    }
    base.update(overrides)
    return AcquisitionSettings(**base)


class FakeShamela:
    """SYNTHETIC stand-in for the Shamela MCP connector (same duck-typed surface)."""

    name = "shamela"
    provider = "shamela_mcp"

    def __init__(self, pages: dict[str, dict], *, pd_books: set[str] | None = None, fail_ids=()):
        self.pages = pages
        self.pd_books = pd_books or set()
        self.fail_ids = set(fail_ids)
        self.before_call = None
        self.discovery_date_to = None
        self.calls = 0
        self.kitab_queries: list[str] = []

    async def _charge(self):
        self.calls += 1
        if self.before_call is not None:
            await self.before_call()

    async def discover(self, subject, *, cursor=None, limit=20):
        await self._charge()
        refs = []
        for ext, p in list(self.pages.items())[:limit]:
            book, page = ext.split(":")
            refs.append(
                DiscoveredRef(
                    connector="shamela",
                    external_id=ext,
                    title=p.get("title"),
                    book_external_id=book,
                    author_name=p.get("author"),
                    madhhab_hint="shafii",
                    raw_metadata={
                        "book_id": int(book),
                        "page_id": int(page),
                        "tool": "shamela_find_scoped",
                        "strict_category_scope": True,
                        "category_ids": [16],
                        "date_to": self.discovery_date_to,
                    },
                )
            )
        return DiscoveryPage(items=refs)

    async def fetch_many(self, ids):
        await self._charge()
        out = {}
        for ext in ids:
            if ext in self.fail_ids:
                out[ext] = RuntimeError("SYNTHETIC network failure")
                continue
            p = self.pages[ext]
            book, page = ext.split(":")
            out[ext] = AcquiredItem(
                connector="shamela",
                source_type=SourceType.CLASSICAL_BOOK,
                external_id=ext,
                original_text=p["text"],
                title=p.get("title"),
                book_title_arabic=p.get("title"),
                edition_identifier=f"shamela-book-{book}",
                volume_number=1,
                printed_page_label=str(page),
                page_numbers=(int(page),),
                footnotes_text=p.get("footnotes"),
                source_url=f"https://shamela.ws/book/{book}/{page}",
                raw_metadata={"book_id": int(book), "page_id": int(page), "tool": "shamela_open_many",
                              "truncated": p.get("truncated", False)},
            )
        return out

    async def probe_death_year_bound(self, book_external_id, max_year):
        await self._charge()
        return book_external_id in self.pd_books

    async def discover_kitab(self, citation, *, limit=3):
        await self._charge()
        self.kitab_queries.append(citation.kitab_title)
        return []


class FakeEmbeddings:
    spec = EmbeddingSpec(model_name="synthetic-embed", model_version="t1", dimensions=1536)

    def __init__(self):
        self.calls = 0

    def embed_text(self, text, *, task_type):
        self.calls += 1
        return [1.0] + [0.0] * 1535


def two_books() -> dict[str, dict]:
    return {
        "101:5": {"text": GOOD_TEXT, "title": "SYNTHETIC كتاب الاختبار الأول", "author": "SYNTHETIC مؤلف أول"},
        "101:6": {"text": GOOD_TEXT + " ثانية", "title": "SYNTHETIC كتاب الاختبار الأول", "author": "SYNTHETIC مؤلف أول"},
        "202:9": {"text": GOOD_TEXT + " ثالثة", "title": "SYNTHETIC كتاب الاختبار الثاني", "author": "SYNTHETIC مؤلف ثان"},
    }


@pytest.fixture()
def db(test_engine) -> Session:
    session = sessionmaker(bind=test_engine, expire_on_commit=False)()
    try:
        yield session
    finally:
        session.close()


def run(service: AcquisitionService, max_jobs: int = 50):
    return asyncio.run(service.run(max_jobs=max_jobs))


def start(db, settings, fake, provider=None, subjects=("wudhu",)) -> AcquisitionService:
    svc = AcquisitionService(db, settings=settings, connectors={"shamela": fake}, embedding_provider=provider)
    svc.seed_subjects()
    svc.enqueue_due_discoveries(subject_keys=list(subjects))
    return svc


def public_count(db) -> int:
    return int(db.scalar(select(func.count()).select_from(apply_public_passage_eligibility(select(Passage.id)).subquery())))


# --------------------------------------------------------------------------- policy: manual
def test_manual_policy_waits_for_book_level_licence_then_cascades(db):
    settings = make_settings()
    fake = FakeShamela(two_books())
    svc = start(db, settings, fake)
    result = run(svc)
    assert result.stopped_reason == "done"
    assert result.failed == 0
    checks = db.scalars(select(AcquisitionRecordCheck)).all()
    assert len(checks) == 3
    assert {c.outcome for c in checks} == {"awaiting_license"}
    assert public_count(db) == 0
    status = svc.status()
    assert status["counts"]["books_awaiting_license"] == 2
    assert status["license_policy"] == "manual"

    book = db.scalar(select(AcquisitionBook).where(AcquisitionBook.external_book_id == "101"))
    item = svc.decide_book_license(book.id, "approved", "SYNTHETIC bukti lisensi dari pemilik", SYSTEM_ACTOR)
    assert item["passages_staged"] == 2 and item["passages_public"] == 2
    assert public_count(db) == 2
    passages = db.scalars(select(Passage)).all()
    for p in passages:
        assert p.review_level == "auto_checked"
        assert p.text_transcription_verified is False
        assert p.scholarly_attribution_verified is False
        assert p.madhhab == "shafii"
    # A future page of an approved book is imported automatically.
    fake.pages["101:7"] = {"text": GOOD_TEXT + " رابعة", "title": "SYNTHETIC كتاب الاختبار الأول", "author": "SYNTHETIC مؤلف أول"}
    enqueue_job(db, job_type="fetch_page", connector="shamela", subject_key="wudhu", external_id="101:7",
                idempotency_key="fetch:shamela:101:7", settings=settings, payload={"book_id": str(book.id)})
    db.commit()
    run(svc)
    assert public_count(db) == 3


def test_rerun_is_idempotent(db):
    settings = make_settings()
    fake = FakeShamela(two_books())
    svc = start(db, settings, fake)
    run(svc)
    staged = db.scalar(select(func.count(IngestionStagingRecord.id)))
    jobs = db.scalar(select(func.count(AcquisitionJob.id)))
    # Same window: re-enqueue is a no-op; re-running processes nothing new.
    assert svc.enqueue_due_discoveries(subject_keys=["wudhu"]) == 0
    again = run(svc)
    assert again.processed == 0
    # Force a re-fetch of the same pages: content unchanged -> skipped, no duplicates.
    for job in db.scalars(select(AcquisitionJob).where(AcquisitionJob.job_type == "fetch_page")).all():
        job.status = "queued"
    db.commit()
    third = run(svc)
    assert third.skipped == 3
    assert db.scalar(select(func.count(IngestionStagingRecord.id))) == staged
    assert db.scalar(select(func.count(AcquisitionJob.id))) == jobs
    assert db.scalar(select(func.count(AcquisitionBook.id))) == 2


# --------------------------------------------------------------------------- policy: PD
def test_classical_pd_policy_uses_shamela_date_filter_and_embeds(db):
    settings = make_settings(ACQUISITION_LICENSE_POLICY="classical_public_domain")
    fake = FakeShamela(two_books())
    provider = FakeEmbeddings()
    svc = start(db, settings, fake, provider)
    run(svc)
    books = db.scalars(select(AcquisitionBook)).all()
    assert all(b.license_status == "approved" for b in books)
    assert all(b.author_death_year_hijri is None for b in books)  # never inferred
    assert all(b.author_death_year_upper_bound_hijri == 1350 for b in books)
    assert all("1350" in (b.license_evidence or "") for b in books)
    assert public_count(db) == 3
    assert db.scalar(select(func.count(PassageEmbedding.id))) == 3
    assert provider.calls == 3
    p = db.scalars(select(Passage)).first()
    assert p.auto_check_report["checks"]["license"]["passed"] is True
    assert svc.status()["counts"]["embedded_passages"] == 3


def test_classical_pd_without_attested_death_year_stays_manual(db):
    settings = make_settings(ACQUISITION_LICENSE_POLICY="classical_public_domain",
                             ACQUISITION_PD_TRUST_SHAMELA_DATE_FILTER=False)
    svc = start(db, settings, FakeShamela(two_books()))
    run(svc)
    assert all(b.license_status == "pending" for b in db.scalars(select(AcquisitionBook)).all())
    assert public_count(db) == 0


def test_classical_pd_probe_job_for_books_found_without_date_filter(db):
    settings = make_settings(ACQUISITION_LICENSE_POLICY="classical_public_domain")
    fake = FakeShamela(two_books(), pd_books={"101"})
    svc = AcquisitionService(db, settings=settings, connectors={"shamela": fake})
    svc.seed_subjects()
    # Discovery without date_to (e.g. manual-mode history) -> probe jobs decide.
    enqueue_job(db, job_type="discover_subject", connector="shamela", subject_key="wudhu",
                idempotency_key="discover:test", payload={"category_ids": [16], "date_to": None}, settings=settings)
    db.commit()
    run(svc)
    by_id = {b.external_book_id: b for b in db.scalars(select(AcquisitionBook)).all()}
    assert by_id["101"].license_status == "approved"
    assert by_id["202"].license_status == "pending"
    assert public_count(db) == 2


def test_supplied_death_year_rule(db):
    settings = make_settings(ACQUISITION_LICENSE_POLICY="classical_public_domain")
    svc = AcquisitionService(db, settings=settings, connectors={})
    for ext, year in (("old", 676), ("new", 1400)):
        item = AcquiredItem(connector="other", source_type=SourceType.CLASSICAL_BOOK, external_id=ext,
                            original_text=GOOD_TEXT + ext, title="SYNTHETIC " + ext, book_title_arabic="SYNTHETIC " + ext,
                            author_name="SYNTHETIC author", author_death_year_hijri=year, printed_page_label="1",
                            page_numbers=(1,), source_url=f"https://example.test/{ext}",
                            raw_metadata={"book_external_id": ext})
        svc._ingest_item(item, None)
    db.commit()
    by_id = {b.external_book_id: b for b in db.scalars(select(AcquisitionBook)).all()}
    assert by_id["old"].license_status == "approved"
    assert "676" in by_id["old"].license_evidence
    assert by_id["new"].license_status == "pending"


# --------------------------------------------------------------------------- quarantine
def test_quarantine_reasons_are_recorded_and_never_public(db, client, admin_headers):
    pages = {
        "301:1": {"text": SHORT_TEXT, "title": "SYNTHETIC قصير", "author": "SYNTHETIC م"},
        "301:2": {"text": MOJIBAKE_TEXT, "title": "SYNTHETIC قصير", "author": "SYNTHETIC م"},
        "302:1": {"text": GOOD_TEXT, "title": "SYNTHETIC بلا مؤلف", "author": None},
        "303:1": {"text": GOOD_TEXT + " مقطوع", "title": "SYNTHETIC مقطوع", "author": "SYNTHETIC م", "truncated": True},
    }
    settings = make_settings(ACQUISITION_LICENSE_POLICY="classical_public_domain")
    svc = start(db, settings, FakeShamela(pages))
    run(svc)
    checks = {c.external_id: c for c in db.scalars(select(AcquisitionRecordCheck)).all()}
    assert {c.outcome for c in checks.values()} == {"quarantined"}
    assert any("terlalu pendek" in r for r in checks["301:1"].reasons)
    assert any("encoding" in r for r in checks["301:2"].reasons)
    assert any("pengarang" in r for r in checks["302:1"].reasons)
    assert any("terpotong" in r for r in checks["303:1"].reasons)
    assert public_count(db) == 0

    resp = client.get("/api/v1/admin/acquisition/quarantine", headers=admin_headers)
    assert resp.status_code == 200
    # API uses its own session/db file; content checked through the service above.
    assert set(resp.json()) == {"items", "total"}


# --------------------------------------------------------------------------- pause / quota / lease / backoff
def test_pause_stops_runs(db):
    settings = make_settings()
    svc = start(db, settings, FakeShamela(two_books()))
    svc.pause("SYNTHETIC uji berhenti darurat", SYSTEM_ACTOR)
    result = run(svc)
    assert result.stopped_reason == "paused" and result.processed == 0
    assert svc.status()["paused"] is True
    svc.resume(SYSTEM_ACTOR)
    assert run(svc).processed > 0


def test_quota_stops_runs_and_releases_jobs(db):
    settings = make_settings(ACQUISITION_DAILY_MCP_CALLS=1)
    fake = FakeShamela(two_books())
    svc = start(db, settings, fake)
    result = run(svc)
    assert result.stopped_reason == "quota"
    assert fake.calls == 1  # discover consumed the only call; no fetch was attempted
    queued = db.scalars(select(AcquisitionJob).where(AcquisitionJob.job_type == "fetch_page")).all()
    assert queued and all(j.status == "queued" and j.attempts == 0 for j in queued)
    budget = next(b for b in svc.status()["budgets"] if b["kind"] == "mcp_calls")
    assert budget["used_today"] == 1 and budget["daily_limit"] == 1


def test_lease_recovery_after_crashed_run(db):
    settings = make_settings()
    fake = FakeShamela(two_books())
    svc = AcquisitionService(db, settings=settings, connectors={"shamela": fake})
    svc.seed_subjects()
    job, _ = enqueue_job(db, job_type="fetch_page", connector="shamela", subject_key="wudhu",
                         external_id="101:5", idempotency_key="fetch:shamela:101:5", settings=settings)
    job.status = "running"
    job.attempts = 1
    job.locked_until = utcnow() - timedelta(minutes=5)
    job.locked_by = "crashed-run"
    db.commit()
    result = run(svc)
    db.refresh(job)
    assert result.succeeded == 1
    assert job.status == "succeeded" and job.attempts == 2
    assert job.result.get("lease_recovered") is True


def test_failure_retries_with_exponential_backoff(db):
    settings = make_settings(ACQUISITION_MAX_ATTEMPTS=2)
    fake = FakeShamela(two_books(), fail_ids={"202:9"})
    svc = start(db, settings, fake)
    result = run(svc)
    assert result.failed == 1
    job = db.scalar(select(AcquisitionJob).where(AcquisitionJob.external_id == "202:9"))
    assert job.status == "queued" and job.attempts == 1 and job.next_attempt_at is not None
    assert "SYNTHETIC network failure" in job.last_error
    job.next_attempt_at = utcnow() - timedelta(seconds=1)
    db.commit()
    run(svc)
    db.refresh(job)
    assert job.status == "failed" and job.attempts == 2


# --------------------------------------------------------------------------- eligibility
def test_restricted_book_is_never_public_and_cascade_hides_imported(db):
    settings = make_settings(ACQUISITION_LICENSE_POLICY="classical_public_domain")
    svc = start(db, settings, FakeShamela(two_books()))
    run(svc)
    assert public_count(db) == 3
    book = db.scalar(select(AcquisitionBook).where(AcquisitionBook.external_book_id == "101"))
    svc.decide_book_license(book.id, "restricted", "SYNTHETIC penerbit meminta dibatasi", SYSTEM_ACTOR)
    assert public_count(db) == 1
    assert svc.status()["counts"]["restricted_passages"] == 2
    svc.decide_book_license(book.id, "approved", "SYNTHETIC izin diberikan kembali", SYSTEM_ACTOR)
    assert public_count(db) == 3


def test_auto_checked_visibility_switch(db, monkeypatch):
    settings = make_settings(ACQUISITION_LICENSE_POLICY="classical_public_domain")
    svc = start(db, settings, FakeShamela(two_books()))
    run(svc)
    assert public_count(db) == 3
    monkeypatch.setenv("PUBLIC_AUTO_CHECKED_ENABLED", "false")
    get_acquisition_settings.cache_clear()
    try:
        assert public_count(db) == 0
    finally:
        monkeypatch.delenv("PUBLIC_AUTO_CHECKED_ENABLED")
        get_acquisition_settings.cache_clear()


def test_update_detection_supersedes_old_passage(db):
    settings = make_settings(ACQUISITION_LICENSE_POLICY="classical_public_domain")
    fake = FakeShamela(two_books())
    svc = start(db, settings, fake)
    run(svc)
    fake.pages["101:5"]["text"] = GOOD_TEXT + " نسخة محدثة"
    job = db.scalar(select(AcquisitionJob).where(AcquisitionJob.external_id == "101:5"))
    job.status = "queued"
    db.commit()
    run(svc)
    outcomes = [c.outcome for c in db.scalars(select(AcquisitionRecordCheck).where(
        AcquisitionRecordCheck.external_id == "101:5")).all()]
    assert sorted(outcomes) == ["imported", "superseded"]
    assert public_count(db) == 3


# --------------------------------------------------------------------------- seed-only connector
def test_piss_ktb_items_are_seed_only_and_cannot_be_published(db):
    settings = make_settings()
    fake = FakeShamela({})
    svc = AcquisitionService(db, settings=settings, connectors={"shamela": fake})
    item = AcquiredItem(connector="piss_ktb", source_type=SourceType.COMMUNITY_QA, external_id="post-1",
                        original_text=GOOD_TEXT, license_hint="copyrighted_restricted", title="SYNTHETIC tanya jawab",
                        source_url="https://example.test/post-1",
                        cited_kitab=(KitabCitation(kitab_title="SYNTHETIC كتاب مذكور"),))
    _status, res = svc._ingest_item(item, None)
    db.commit()
    assert res["seed_only"] is True and res["kitab_seeds"] == 1
    assert db.scalar(select(func.count(IngestionStagingRecord.id))) == 0
    book = db.scalar(select(AcquisitionBook).where(AcquisitionBook.connector == "piss_ktb"))
    assert book.license_status == "restricted" and book.metadata_json["canonical_url"] == "https://example.test/post-1"
    with pytest.raises(ConflictError):
        svc.decide_book_license(book.id, "approved", "SYNTHETIC coba setujui", SYSTEM_ACTOR)
    run(svc)
    assert fake.kitab_queries == ["SYNTHETIC كتاب مذكور"]


# --------------------------------------------------------------------------- coverage
def test_coverage_counts(db):
    settings = make_settings(ACQUISITION_LICENSE_POLICY="classical_public_domain", ACQUISITION_COVERAGE_ENOUGH_MIN=3)
    svc = start(db, settings, FakeShamela(two_books()))
    run(svc)
    cov = {s["key"]: s for s in svc.coverage()["subjects"]}
    assert cov["wudhu"]["public_passages"] == 3
    assert cov["wudhu"]["total_passages"] == 3
    assert cov["wudhu"]["books"] == 2
    assert cov["wudhu"]["status"] == "cukup"
    assert cov["shalat"]["status"] == "kosong"
    assert cov["wudhu"]["last_acquired_at"] is not None


# --------------------------------------------------------------------------- API
def test_api_contract_and_cron_secret(client, admin_headers, monkeypatch):
    fake = FakeShamela(two_books())
    client.app.dependency_overrides[get_acquisition_connectors] = lambda: {"shamela": fake}
    client.app.dependency_overrides[get_acquisition_embedding_provider] = lambda: None
    client.app.dependency_overrides[get_acquisition_settings] = lambda: make_settings(
        ACQUISITION_AUTO_SEED_SUBJECTS=True, ACQUISITION_CRON_SECRET=None)
    try:
        st = client.get("/api/v1/admin/acquisition/status", headers=admin_headers)
        assert st.status_code == 200
        body = st.json()
        assert set(body) == {"paused", "paused_reason", "paused_by", "paused_at", "license_policy", "last_run_at",
                             "jobs", "counts", "budgets"}
        assert set(body["jobs"]) == {"queued", "running", "succeeded", "failed", "skipped"}
        assert client.get("/api/v1/admin/acquisition/status").status_code in (401, 403)

        r = client.post("/api/v1/admin/acquisition/run", json={"max_jobs": 5}, headers=admin_headers)
        assert r.status_code == 200, r.text
        assert set(r.json()) == {"processed", "succeeded", "failed", "skipped", "stopped_reason", "more_work", "duration_ms"}
        assert client.post("/api/v1/admin/acquisition/run", json={"max_jobs": 101}, headers=admin_headers).status_code == 422

        books = client.get("/api/v1/admin/acquisition/books?license_status=pending", headers=admin_headers).json()
        assert books["total"] >= 1
        book_id = books["items"][0]["id"]
        bad = client.post(f"/api/v1/admin/acquisition/books/{book_id}/license",
                          json={"decision": "approved", "evidence": "short"}, headers=admin_headers)
        assert bad.status_code == 422
        ok = client.post(f"/api/v1/admin/acquisition/books/{book_id}/license",
                         json={"decision": "approved", "evidence": "SYNTHETIC bukti lisensi cukup panjang"},
                         headers=admin_headers)
        assert ok.status_code == 200 and ok.json()["license_status"] == "approved"

        p = client.post("/api/v1/admin/acquisition/pause", json={"reason": "SYNTHETIC berhenti"}, headers=admin_headers)
        assert p.json()["paused"] is True and p.json()["paused_reason"] == "SYNTHETIC berhenti"
        assert client.post("/api/v1/admin/acquisition/resume", json={}, headers=admin_headers).json()["paused"] is False

        jobs = client.get("/api/v1/admin/acquisition/jobs?status=succeeded&limit=5", headers=admin_headers).json()
        assert set(jobs) == {"items", "total"}
        cov = client.get("/api/v1/admin/acquisition/coverage", headers=admin_headers).json()
        assert {"key", "label_id", "label_ar", "public_passages", "total_passages", "books", "status",
                "last_acquired_at"} <= set(cov["subjects"][0])

        # Cron: secret unset -> 503
        assert client.get("/api/v1/cron/acquisition").status_code == 503
        client.app.dependency_overrides[get_acquisition_settings] = lambda: make_settings(
            ACQUISITION_CRON_SECRET="synthetic-cron-secret")
        assert client.get("/api/v1/cron/acquisition").status_code == 401
        assert client.get("/api/v1/cron/acquisition", headers={"Authorization": "Bearer wrong"}).status_code == 401
        good = client.get("/api/v1/cron/acquisition", headers={"Authorization": "Bearer synthetic-cron-secret"})
        assert good.status_code == 200 and "stopped_reason" in good.json()
    finally:
        client.app.dependency_overrides.clear()
