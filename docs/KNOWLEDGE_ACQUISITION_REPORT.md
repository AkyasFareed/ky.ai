# Knowledge Acquisition Pipeline — Implementation Report

> Date: 2026-12-27 · Migration `20261227_0011` · Code: `backend/app/acquisition/`, `backend/app/api/v1/acquisition.py`

## Why
Production had 0 public passages, so every answer abstained. The owner does not want to upload books or approve thousands of passages one by one. This pipeline fills the corpus from Shamela MCP autonomously, in bounded, durable, auditable steps.

## Architecture (serverless-safe, no in-memory scheduler)
| Table | Purpose |
| :-- | :-- |
| `acquisition_jobs` | Durable queue: `job_type`, `connector`, `subject_key`, `external_id`, `status` (queued/running/succeeded/failed/skipped), `attempts`/`max_attempts`, `next_attempt_at` (exponential backoff), `locked_until`/`locked_by` (lease), unique `idempotency_key`. |
| `acquisition_control` | Single row (`id=1`): global emergency stop (`paused`, reason, who, when) + `last_run_at`. |
| `acquisition_budgets` | Per connector, per UTC day, per kind (`mcp_calls`, `embeddings`); consumed with an atomic conditional `UPDATE`. |
| `acquisition_books` | Discovered-book registry: title/author as supplied, death year (only if supplied), Shamela-attested death-year upper bound, madhhab, **book-level licence decision** + evidence. |
| `acquisition_subjects` | Subject taxonomy seeded from `app/acquisition/subjects.py` (27 subjects). |
| `acquisition_record_checks` | Per staged record: independent check results, reasons (Indonesian), risk level, outcome, linked passage, embedded flag. |

Passages gained `review_level` (`unreviewed` / `auto_checked` / `scholar_reviewed`), `auto_checks_passed`, `auto_check_report`, `risk_level`. Existing passages with both human flags were migrated to `scholar_reviewed`.

### Run loop (`AcquisitionService.run`)
1. Stop immediately if paused. Seed subjects; enqueue due discovery jobs (one per subject per re-discovery window, so they are idempotent).
2. Repeatedly: check the time budget (45 s, with a 12 s reserve per job), re-check the pause flag, keep only connectors that still have budget, and lease one job with `SELECT … FOR UPDATE SKIP LOCKED` on PostgreSQL (a plain select on SQLite). `fetch_page` jobs are claimed in batches of up to 4 pages, which is one `shamela_open_many` call for body and footnotes.
3. Stop reasons: `done`, `time_budget`, `paused`, `quota`. If quota runs out mid-job, the job is released without counting an attempt.
4. Failures requeue with `base·2^(attempts-1)` backoff until `max_attempts`. If a run crashes, its lease expires and the next run recovers the job (`result.lease_recovered`).
5. Any time left is spent on the embedding backlog, within the daily embedding budget.

Job types: `discover_subject`, `fetch_page`, `discover_kitab` (seeds from other connectors' `cited_kitab`), `license_probe`.

### Connectors
`connectors/base.py` is the shared contract. The only changes are additive optional fields on `DiscoveredRef`: `book_external_id`, `author_name`, `madhhab_hint`, `raw_metadata`. `connectors/shamela.py` implements it. `registry.py` loads `piss_ktb` lazily if that module exists.

**PISS-KTB (owner decision):** `piss_ktb` and any item with `license_hint="copyrighted_restricted"` are **seed-only** (`ACQUISITION_SEED_ONLY_CONNECTORS`). Their text is never staged. The pipeline keeps only a restricted `acquisition_books` row holding the title and canonical URL (`status=metadata_only`), and turns each `cited_kitab` into a Shamela `discover_kitab` job. Trying to approve such a record returns 409.

## API (all under `/api/v1`)
`GET /admin/acquisition/status` · `POST /admin/acquisition/pause` (admin) · `POST /admin/acquisition/resume` (admin) · `POST /admin/acquisition/run` · `GET /admin/acquisition/coverage` · `GET /admin/acquisition/jobs` · `GET /admin/acquisition/quarantine` · `GET /admin/acquisition/books` · `POST /admin/acquisition/books/{id}/license` (admin; evidence ≥ 10 chars; cascades) · `GET /cron/acquisition` (`Authorization: Bearer <ACQUISITION_CRON_SECRET>`; 503 if unset, 401 if wrong). Every state change writes `audit_events` (`acquisition.*`).

## Scheduling
- `backend/vercel.json`: one daily cron at `0 3 * * *` calling `/api/v1/cron/acquisition`. Vercel Hobby only allows daily crons. Vercel sends `Authorization: Bearer $CRON_SECRET`, so set `CRON_SECRET` to the same value as `ACQUISITION_CRON_SECRET`.
- `.github/workflows/acquisition-cron.yml`: hourly at minute 17. It needs repo secrets `KYAI_BACKEND_URL` and `ACQUISITION_CRON_SECRET`, and exits 0 without doing anything if they are missing.

## Settings (`app/acquisition/config.py`, env vars)
`ACQUISITION_LICENSE_POLICY` (default **`classical_public_domain`**, owner decision; switch: `manual`), `ACQUISITION_PD_MAX_DEATH_YEAR_HIJRI=1350`, `ACQUISITION_PD_TRUST_SHAMELA_DATE_FILTER=true`, `PUBLIC_AUTO_CHECKED_ENABLED=true`, `ACQUISITION_CRON_SECRET`, `ACQUISITION_DAILY_MCP_CALLS=300`, `ACQUISITION_DAILY_EMBEDDINGS=500`, `ACQUISITION_BUDGET_OVERRIDES`, `ACQUISITION_MIN_SECONDS_BETWEEN_CALLS=1.0`, `ACQUISITION_PAGES_PER_DISCOVERY=10`, `ACQUISITION_FIQH_CATEGORY_IDS=[16]`, `ACQUISITION_COVERAGE_ENOUGH_MIN=20`, `ACQUISITION_SEED_ONLY_CONNECTORS=["piss_ktb"]`, run/lease/backoff knobs.

## Tests
`tests/test_acquisition_pipeline.py` (17) and `tests/test_acquisition_shamela_connector.py` (3). They run on SQLite with mocked MCP and embeddings, and every fixture is labelled SYNTHETIC. Covered: idempotency, pause, quota, lease recovery, backoff, quarantine reasons, both licence modes, the probe job, the supplied-death-year rule, book-level cascade (approve, restrict, re-approve), the visibility switch, update detection, PISS-KTB seed-only, coverage, the API contract, and cron secret enforcement. Full suite: **202 passed** (2026-12-27). Alembic `0011` upgrade → downgrade → upgrade was verified on PostgreSQL 16 + pgvector (podman, port 55431, container removed afterwards). Live results: see `SHAMELA_AUTOMATION_REPORT.md`.

## Known gaps / follow-ups (outside this module's files)
- `api/v1/retrieval.py::_to_evidence_item_read` must pass `review_level=item.review_level, risk_level=item.risk_level`; until then the API returns `null`. It also hardcodes `source_metadata_verified=True`, which is not true for `auto_checked` items.
- `repositories/reference_repository.py` (Living References viewer) only admits human-verified passages, so `/references/{id}` returns 404 for `auto_checked` passages until it uses `is_passage_public_auto_checked`.
- The answer layer should escalate when `risk_level == "high"` and label `auto_checked` evidence as "dicek otomatis, belum diperiksa ulama".
- Upgrading an `auto_checked` passage to `scholar_reviewed` through human review is not implemented. Imported staging records cannot be re-reviewed in the current human flow.
