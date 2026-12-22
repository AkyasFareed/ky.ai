# Rollback & Recovery Procedures — Ky.ai

## 1. Database Backup & Verified Restore (`pg_dump` / `pg_restore`)
Verified live on PostgreSQL 16.16 + `pgvector` 1.0.0 (`alembic_version=20261222_0009`, passages, staging records, and `vector(1536)` embeddings restored with 100% integrity):

```bash
# Backup (run before every migration and on daily schedule)
export PGSSLMODE=require
pg_dump --format=custom --no-owner --no-privileges \
  --file="ky_ai_$(date -u +%Y%m%dT%H%M%SZ).dump" \
  "$DATABASE_URL_PLAIN"

# Restore into a fresh PostgreSQL 16 database
createdb kyai_restored
psql -d kyai_restored -c "CREATE EXTENSION IF NOT EXISTS vector;"
pg_restore --no-owner --no-privileges --exit-on-error \
  --dbname="kyai_restored" \
  "ky_ai_YYYYMMDDTHHMMSSZ.dump"
```

## 2. Alembic Schema Rollback
All 9 migrations (`20261220_0001` through `20261222_0009`) are reversible:
```bash
cd backend
.venv/bin/alembic downgrade -1
.venv/bin/alembic current
```
- **Caution:** Always take a `pg_dump` snapshot before running `downgrade` because rolling back drops columns/tables introduced by the target revision (e.g., `0009 -> 0008` drops `correction_notes`).

## 3. Application Rollback (Render & Vercel)
- **Backend (Render):** Use Render Dashboard -> **Deploys** -> select the last known-good commit -> **Rollback to this deploy**. If the failed deploy ran a new migration, coordinate DB downgrade or restore first.
- **Frontend (Vercel):** Use Vercel Dashboard -> **Deployments** -> select the previous healthy deployment -> **Instant Rollback**.

## 4. Secret Rotation & Incident Response
- **`GEMINI_API_KEY`:** Revoke in Google AI Studio, update secret in Render, redeploy backend. (Key is sent exclusively via `x-goog-api-key` header and never logged.)
- **OIDC / JWT Keys:** Rotate signing key in IdP (JWKS auto-refreshes) or rotate `JWT_SECRET_KEY` in Render and restart backend.
- **Cloudflare R2 Credentials:** Revoke compromised R2 token in Cloudflare Dashboard, generate new scoped `Object Read` token, update `R2_ACCESS_KEY_ID`/`R2_SECRET_ACCESS_KEY` in Render, restart backend. Existing presigned URLs expire after `ASSET_URL_TTL_SECONDS`.
- **Bad Curated Passage:** Immediately set `license_status="restricted"` or `verification_status="rejected"` via Admin API to remove it from all public endpoints (`apply_public_passage_eligibility()`), then inspect `GET /api/v1/admin/ingestion/staging/{id}/audit`.
- **Gemini / Shamela Outage:**
  - Gemini outage -> lexical FTS search continues serving verified results; `/api/v1/answers/ask` abstains honestly rather than fabricating.
  - Shamela MCP outage -> public endpoints are completely unaffected; retry ingestion later (deduplicated via `dedup_key`).
