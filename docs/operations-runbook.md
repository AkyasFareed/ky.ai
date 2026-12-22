# Operations Runbook — Ky.ai

Operational procedures for maintaining Ky.ai in production: database backups, migrations, monitoring, incident response, and owner-side cutover steps.

---

## 1. Database Backup & Restore (`pg_dump` / `pg_restore`)

### Creating a Consistent Logical Backup
Run backups before every schema migration and on an automated daily schedule (in addition to managed PostgreSQL PITR snapshots):

```bash
export PGSSLMODE=require
pg_dump \
  --format=custom \
  --no-owner \
  --no-privileges \
  --file="ky_ai_$(date -u +%Y%m%dT%H%M%SZ).dump" \
  "postgresql://<user>:<password>@<host>:5432/<db>"
```

### Restoring & Verifying Into a Fresh Database
Always verify backups periodically by restoring into an isolated database:

```bash
createdb ky_ai_restore_check
psql -d ky_ai_restore_check -c "CREATE EXTENSION IF NOT EXISTS vector;"
pg_restore \
  --no-owner \
  --no-privileges \
  --exit-on-error \
  --dbname="ky_ai_restore_check" \
  "ky_ai_YYYYMMDDTHHMMSSZ.dump"
```

### Post-Restore Verification Checklist
1. Confirm Alembic head matches production: `SELECT version_num FROM alembic_version;` (expected `20261222_0009`).
2. Confirm row counts across core tables (`sources`, `books`, `passages`, `passage_pages`, `page_anchors`, `passage_embeddings`, `ingestion_staging_records`, `audit_events`).
3. Confirm `pgvector` HNSW index and GIN FTS indexes are valid (`\di` in `psql`).
4. Run a smoke `POST /api/v1/retrieval/search` against the restored instance.

---

## 2. Safe Migration Rollout & Rollback

### Forward Migration
1. Take a pre-migration `pg_dump` backup (Section 1).
2. Run `.venv/bin/alembic upgrade head` using a direct (non-pooled) DB connection.
3. Verify `GET /health/db` and review structured logs for errors.

### Safe Rollback
Every migration (`20261220_0001` through `20261222_0009`) implements a reversible `downgrade()`:
```bash
cd backend
.venv/bin/alembic downgrade -1
```
> **Warning:** Downgrading drops columns/tables introduced by the rolled-back revision (for example, `20261222_0009 -> 20261222_0008` drops `correction_notes`). Only downgrade after confirming a backup exists or restoring from the pre-migration snapshot.

---

## 3. Monitoring & Observability

### Metrics Endpoint (`GET /api/v1/admin/metrics`)
Protected by `admin` Bearer JWT RBAC. Poll or scrape periodically to track:
- **HTTP traffic & errors:** total requests, `4xx` client errors, `5xx` server errors, `429` rate-limit hits.
- **Security events:** authentication failures (`401`/`403`) and elevated rate-limit bursts.
- **Domain pipelines:** retrieval search counts & latencies, grounded answer counts / abstention rates / latencies, and ingestion/curation activity.

### Recommended Alerts
| Signal | Suggested Threshold | Action |
| :--- | :--- | :--- |
| `GET /health/db` returns `503` | > 2 consecutive checks | Check managed PostgreSQL status, TLS cert, connection pool exhaustion |
| `5xx` error rate | > 1% over 5 min | Inspect structured JSON logs by `X-Request-ID` |
| Auth failure spike (`401`/`403`) | > 20/min | Check JWKS reachability, clock skew, or credential stuffing |
| Grounded answer abstention spike | Sudden jump to ~100% | Check Gemini API quota/outage or embedding model mismatch |
| Rate-limit `429` spike | Sustained > 50/min | Inspect client IPs; adjust `RATE_LIMIT_REQUESTS_PER_MINUTE` or block abusive IPs at WAF |

---

## 4. Incident Recovery Playbooks

### A. Gemini API Outage or Quota Exhaustion
- **Expected graceful behavior:**
  - `POST /api/v1/retrieval/search` automatically degrades semantic search to `[]` and continues serving verified PostgreSQL FTS lexical results.
  - `POST /api/v1/answers/ask` degrades honestly to `status="abstained"` rather than fabricating answers.
- **Action:** Check Gemini API billing/quota dashboard; rotate `GEMINI_API_KEY` if revoked; verify `GEMINI_ANSWER_TIMEOUT_SEC`.

### B. Shamela MCP Unavailable
- **Expected graceful behavior:** Public endpoints (`/search`, `/ask`, `/references/*`) are completely unaffected because Shamela MCP is admin-ingestion-only.
- **Action:** Check `GET /api/v1/admin/ingestion/shamela/status`; retry staging later (deduplication via `dedup_key` prevents duplicate records).

### C. Incorrectly Approved or Imported Passage
1. Immediately revoke public visibility by updating the parent source/book/passage status via Admin API (e.g., `license_status="restricted"` or `verification_status="rejected"`). Public eligibility (`apply_public_passage_eligibility()`) immediately hides it from `/references/*`, `/retrieval/search`, and `/answers/ask`.
2. Inspect `GET /api/v1/admin/ingestion/staging/{record_id}/audit` to trace actor (`actor_id`), timestamp, and `request_id`.
3. Never mutate `original_arabic_text` in place without recording an audit trail.

### D. Secret / Key Compromise
- **JWT / OIDC:** Rotate keys at the IdP (JWKS auto-refreshes) or rotate `JWT_SECRET_KEY` immediately.
- **Cloudflare R2:** Revoke compromised R2 API token, generate new token, update `R2_ACCESS_KEY_ID` / `R2_SECRET_ACCESS_KEY`, restart backend. Existing presigned URLs expire automatically after `ASSET_URL_TTL_SECONDS`.
- **Telegram Notifier:** Revoke bot token via `@BotFather`; unset `TELEGRAM_BOT_TOKEN` to disable immediately without affecting review workflows.

---

## 5. Manual Production Cutover Steps (Project Owner)

Before opening Ky.ai to public traffic, the project owner must complete these external steps:
1. **Provision Infrastructure:** Create managed PostgreSQL 16+ (`pgvector`), Cloudflare R2 private bucket, backend host, and Vercel project.
2. **Configure Identity Provider (OIDC/JWT):** Set up IdP (Auth0, Clerk, Keycloak, or Supabase Auth) issuing JWTs with `sub` and `role` (`admin`, `curator`, `scholar_reviewer`, `public_user`), and set `ALLOW_STATIC_ADMIN_KEY=false`.
3. **Set Real Secrets:** Populate `DATABASE_URL`, `GEMINI_API_KEY`, `JWT_JWKS_URL` (or `JWT_SECRET_KEY`), `R2_*`, and `CORS_ORIGINS` in the backend host, and `NEXT_PUBLIC_API_BASE_URL` in Vercel.
4. **Curate Real Knowledge Corpus:** Replace synthetic demo fixtures (`seed_synthetic_demo.py`) with licensed, scholar-verified classical kitab passages, verified Indonesian translations, and licensed page scans/anchors through `/admin/review`.
5. **Re-run Real Retrieval Evaluation:** Benchmark `backend/app/retrieval/evaluation.py` against a real scholar-curated fiqh evaluation set once real passages are imported.
