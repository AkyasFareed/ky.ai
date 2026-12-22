# Live Deployment Checklist — Ky.ai (Free / Starter Tier)

> **Current Status:** Application code, `render.yaml`, and `frontend/vercel.json` are verified locally and against live PostgreSQL 16 + `pgvector`. Live cloud provisioning below requires the project owner's accounts and credentials.

---

## 1. Managed PostgreSQL 16 + `pgvector` (Neon)
- [ ] Create a Neon project running **PostgreSQL 16+** in the region closest to your users/backend.
- [ ] Confirm `pgvector` extension is available (`CREATE EXTENSION IF NOT EXISTS vector;`).
- [ ] Copy the **pooled** connection string (for runtime) and **direct** connection string (for Alembic migrations) using `postgresql+psycopg://...`.
- [ ] Verify TLS is enforced (`DB_SSL_MODE=require`).

## 2. OIDC / JWT Identity Provider (Auth0, Clerk, Supabase Auth, or Keycloak)
- [ ] Create an application/API audience (e.g., `ky-ai-api`).
- [ ] Configure custom JWT claims mapping users to `role` in `["admin", "curator", "scholar_reviewer", "public_user"]` with unique `sub`.
- [ ] Record `JWT_JWKS_URL`, `JWT_ISSUER`, `JWT_AUDIENCE`, and `JWT_ALGORITHMS=RS256` (or `JWT_SECRET_KEY` + `HS256` for internal beta).

## 3. Cloudflare R2 (Licensed Page Scans)
- [ ] Create a **private** R2 bucket (e.g., `ky-ai-scans-beta`) with public access disabled.
- [ ] Generate an R2 API token scoped to `Object Read` on that bucket.
- [ ] Configure bucket CORS allowing `GET` from your Vercel domain (`https://<your-domain>`).
- [ ] Record `R2_ACCOUNT_ID`, `R2_BUCKET_NAME`, `R2_ACCESS_KEY_ID`, and `R2_SECRET_ACCESS_KEY`.

## 4. Backend API Deployment (Render via `render.yaml`)
- [ ] Connect the GitHub repository in Render and create a Blueprint from root `render.yaml`.
- [ ] Confirm `render.yaml` settings:
  - `rootDir: backend`
  - `buildCommand: pip install .`
  - `startCommand: alembic upgrade head && uvicorn app.main:app --host 0.0.0.0 --port $PORT`
  - `healthCheckPath: /health`
  - `APP_ENV=production`, `ALLOW_STATIC_ADMIN_KEY=false`, `DB_SSL_MODE=require`, `GEMINI_ANSWER_MODEL=gemini-3.5-flash`, `GEMINI_ANSWER_TIMEOUT_SEC=45.0`
- [ ] Populate all `sync: false` secrets in Render Dashboard (`DATABASE_URL`, `GEMINI_API_KEY`, `JWT_JWKS_URL`/`JWT_SECRET_KEY`, `CORS_ORIGINS`, `R2_*`).
- [ ] Deploy and verify:
  - `GET https://<backend>/health` -> `200 OK`
  - `GET https://<backend>/health/db` -> `200 OK` (`pgvector: true`)
  - `GET https://<backend>/api/v1/admin/stats` without token -> `401 Unauthorized`
  - `GET https://<backend>/api/v1/admin/stats` with `admin` JWT -> `200 OK`

## 5. Frontend Deployment (Vercel via `frontend/vercel.json`)
- [ ] Import the GitHub repository in Vercel and set **Root Directory** to `frontend`.
- [ ] Confirm `DOCKER_BUILD` is **NOT** set (ensures native Vercel Next.js build).
- [ ] Set Vercel environment variables:
  - `NEXT_PUBLIC_API_BASE_URL=https://<backend>`
  - `INTERNAL_API_BASE_URL=https://<backend>`
  - `NEXT_PUBLIC_APP_NAME=Ky.ai`
  - `NEXT_PUBLIC_DEFAULT_MADHHAB=shafii`
- [ ] Confirm **zero** secrets are placed in `NEXT_PUBLIC_*`.
- [ ] Deploy and verify all routes load over HTTPS with security headers (`X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`):
  - `/`, `/ask`, `/search`, `/admin`, `/admin/review`, `/privacy`, `/terms`.
- [ ] Update backend `CORS_ORIGINS` to the exact live Vercel URL(s) and redeploy backend.

## 6. Post-Deployment Corpus & Smoke Verification
- [ ] Sign in to `/admin/review` with a `scholar_reviewer`/`admin` Bearer JWT.
- [ ] Acquire, verify (all 5 gates + license), approve, and import initial classical public-domain Shafi'i passages.
- [ ] Trigger **Sync Embeddings** in `/admin` and verify `embeddings_total > 0`.
- [ ] Test a real Indonesian question on `/ask` -> confirm grounded answer, verbatim Arabic citation, and working `/references/[passageId]` link.
- [ ] Test an out-of-corpus question on `/ask` -> confirm honest abstention.
