# Deployment Guide — Ky.ai

This guide covers deploying Ky.ai in its cloud-native production topology:
1. **Frontend:** Next.js 15 deployed directly to **Vercel** (zero Docker dependency).
2. **Backend API:** FastAPI + Python 3.12+ hosted separately (e.g., Railway, Render, Fly.io, Cloud Run, or dedicated VM/systemd).
3. **Database:** Managed **PostgreSQL 16+** with `pgvector` extension enabled.
4. **Object Storage:** **Cloudflare R2** (S3-compatible private bucket) for licensed book-page scans served via time-limited AWS SigV4 presigned URLs.

---

## 1. Managed PostgreSQL 16 + `pgvector`

### Provisioning & Security
1. Provision a managed PostgreSQL 16+ instance (Neon, Supabase, RDS, Cloud SQL, or Aiven) with the `pgvector` extension available.
2. Enforce TLS in transit: set `DB_SSL_MODE=require` (or `verify-full` with CA certificate) in the backend environment.
3. Configure connection pooling:
   - Set `DB_POOL_RECYCLE=1800` (30 minutes) so stale connections behind PgBouncer or cloud proxies are recycled cleanly.
   - Use a direct (non-transaction-pooled) connection string when running Alembic migrations.

### Running Migrations
```bash
cd backend
export DATABASE_URL="postgresql+psycopg://<user>:<password>@<host>:5432/<db>"
export DB_SSL_MODE="require"
.venv/bin/alembic upgrade head
.venv/bin/alembic current
```
Verify all migrations (`20261220_0001` through `20261222_0009`) apply cleanly and `GET /health/db` reports `database: "ok"` and `pgvector: true`.

---

## 2. Backend API Deployment (FastAPI)

### Required Production Environment Variables
Never commit real secrets to git. Configure these in your backend host's secret manager:

| Variable | Example / Production Value | Notes |
| :--- | :--- | :--- |
| `APP_ENV` | `production` | Enables strict production guards |
| `DATABASE_URL` | `postgresql+psycopg://...` | Managed PostgreSQL 16+ |
| `DB_SSL_MODE` | `require` | Enforces TLS to PostgreSQL |
| `DB_POOL_RECYCLE` | `1800` | Seconds before recycling pooled connections |
| `CORS_ORIGINS` | `https://ky.ai,https://www.ky.ai` | Exact Vercel production origin(s); never `*` |
| `ALLOW_STATIC_ADMIN_KEY` | `false` | **Mandatory in production** — startup fails if `true` when `APP_ENV=production` |
| `JWT_JWKS_URL` | `https://<idp>/.well-known/jwks.json` | Preferred RS256 OIDC verification (or `JWT_SECRET_KEY` for HS256) |
| `JWT_ISSUER` | `https://<idp>/` | Validates `iss` claim |
| `JWT_AUDIENCE` | `ky-ai-api` | Validates `aud` claim |
| `JWT_ALGORITHMS` | `RS256` | Restrict to your IdP's signing algorithm |
| `GEMINI_API_KEY` | `<secret>` | Backend-only; used for Gemini Embedding 2 & Answer Engine |
| `GEMINI_ANSWER_MODEL` | `gemini-2.5-flash` | Configurable Gemini model |
| `RATE_LIMIT_ENABLED` | `true` | Sliding-window rate limit (`429` + `Retry-After`) |
| `RATE_LIMIT_REQUESTS_PER_MINUTE` | `120` | Public read/search/ask rate limit per IP |
| `RATE_LIMIT_WRITE_PER_MINUTE` | `30` | Stricter write/admin rate limit |
| `REQUEST_TIMEOUT_SECONDS` | `60.0` | Returns structured `504` on runaway requests |
| `STORAGE_PROVIDER` | `r2` | Uses `R2PresignedStorageProvider` (or `hmac_cdn`) |
| `ASSET_URL_TTL_SECONDS` | `300` | Presigned scan URL TTL (seconds) |

Optional non-authoritative reviewer notifications:
- `TELEGRAM_BOT_TOKEN` & `TELEGRAM_CHAT_ID` (leave unset to keep disabled; never authoritative for review state).

### Process Command (Gunicorn + Uvicorn Workers)
```bash
uvicorn app.main:app --host 0.0.0.0 --port 8000 --workers 2 --proxy-headers --forwarded-allow-ips="*"
```
Or with Gunicorn:
```bash
gunicorn app.main:app -k uvicorn.workers.UvicornWorker -w 2 --bind 0.0.0.0:8000 --timeout 65
```

### Post-Deploy Smoke Checks
- `GET /health` -> `200 OK`
- `GET /health/db` -> `200 OK` with `pgvector: true`
- `GET /api/v1/admin/metrics` with a valid `admin` Bearer JWT -> `200 OK` (and `401`/`403` without one)
- Verify response headers include `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy`, and `Permissions-Policy`.

---

## 3. Frontend Deployment (Vercel)

Ky.ai's Next.js 15 frontend is configured for native Vercel deployment (`frontend/next.config.ts` enables `output: "standalone"` **only** when `DOCKER_BUILD=1`).

1. Import the repository in Vercel and set **Root Directory** to `frontend`.
2. `frontend/vercel.json` automatically applies production security headers (`X-Content-Type-Options`, `X-Frame-Options`, `Referrer-Policy`, `Permissions-Policy`).
3. Configure Vercel Environment Variables:
   - `NEXT_PUBLIC_API_BASE_URL`: `https://api.ky.ai` (public backend URL)
   - `INTERNAL_API_BASE_URL`: `https://api.ky.ai` (server-side SSR fetches)
   - `NEXT_PUBLIC_APP_NAME`: `Ky.ai`
   - `NEXT_PUBLIC_DEFAULT_MADHHAB`: `shafii`
4. **Never** put `ADMIN_API_KEY`, `GEMINI_API_KEY`, `JWT_SECRET_KEY`, or `R2_SECRET_ACCESS_KEY` into any `NEXT_PUBLIC_*` variable. Reviewers authenticate in `/admin/review` using runtime in-memory Bearer JWT tokens.

---

## 4. Cloudflare R2 Storage Setup & Evaluation

### Why Cloudflare R2 for Living References Scans
- **Zero egress fees** for serving high-resolution book page scans.
- **S3-compatible AWS SigV4 presigned URLs** implemented natively in `backend/app/storage/r2_provider.py` (pure Python HMAC-SHA256, zero `boto3` dependency).
- **Private-by-default bucket:** Objects are never publicly listed; `resolve_public_page_asset()` issues short-lived (`ASSET_URL_TTL_SECONDS`) presigned `GET` URLs **only** after verifying `license_status='approved'` and `verification_status='verified'`.

### Setup Steps
1. Create a private Cloudflare R2 bucket (e.g., `ky-ai-scans-prod`) with public access **disabled**.
2. Create an R2 API token scoped strictly to `Object Read` on that bucket (plus `Object Write` on a separate ingestion credential if needed).
3. Configure backend secrets:
   - `STORAGE_PROVIDER=r2`
   - `R2_ACCOUNT_ID=<cloudflare_account_id>`
   - `R2_BUCKET_NAME=ky-ai-scans-prod`
   - `R2_ACCESS_KEY_ID=<access_key_id>`
   - `R2_SECRET_ACCESS_KEY=<secret_access_key>`
   - `R2_ENDPOINT_URL=https://<account_id>.r2.cloudflarestorage.com` (optional override)
4. Configure R2 bucket CORS to allow `GET` from the Vercel frontend origin (`https://ky.ai`) for `<canvas>`/viewer rendering if needed.
