# Automated & Integration Test Report — Ky.ai

> **Test Date:** 2026-12-23  
> **Note:** All results below reflect actual executed commands reported by `verifier` (#31, #43) with zero fabricated passes.

---

## 1. Local Automated Regression Suites

| Suite | Command | Result | Details |
| :--- | :--- | :---: | :--- |
| Backend Unit & API | `cd backend && .venv/bin/pytest` | **63/63 PASSED** | `3.95s` (Sprints 1–8 + Public Beta gap closure) |
| Backend Lint | `cd backend && .venv/bin/ruff check app tests alembic` | **0 ERRORS** | All checks passed |
| Frontend Unit & RTL | `cd frontend && npm test` | **6 files / 21/21 PASSED** | `home`, `living-references`, `search`, `review`, `ask`, `public-beta` |
| Frontend Typecheck | `cd frontend && npm run typecheck` | **0 ERRORS** | `tsc --noEmit` clean |
| Frontend Production Build | `cd frontend && npm run build` (`DOCKER_BUILD` unset) | **PASS (10/10 pages)** | Native Vercel build: `/`, `/admin` (4.59 kB), `/admin/review` (6.96 kB), `/ask` (4.78 kB), `/privacy` (123 B), `/references/[passageId]` (4.1 kB), `/search` (4.47 kB), `/terms` (123 B) |

---

## 2. Live PostgreSQL 16.16 + `pgvector` 1.0.0 Validation (Podman)

Executed against an ephemeral `docker.io/pgvector/pgvector:pg16` container (cleaned up on exit):

1. **Alembic Migrations (`20261220_0001 -> 20261222_0009`):**
   - Full forward upgrade (`0001 -> 0009`), downgrade (`0009 -> 0008`), and re-upgrade (`0008 -> 0009`) **PASSED**.
   - Verified 15 tables, composite FKs, 4 PostgreSQL FTS GIN indexes, `pgvector(1536)` HNSW cosine index, `correction_notes` column, and `staging_status` CHECK constraint.
2. **Backup & Restore Integrity (`pg_dump -Fc -> pg_restore`):**
   - Dumped live database and restored cleanly into a fresh database (`kyai_restored`) with **100% integrity**: `alembic_version=20261222_0009`, 8 passages, 3 staging records, and 8 `pgvector(1536)` embeddings verified intact.
3. **Concurrent Smoke & Load Test (20 Concurrent Requests on Restored PG16):**
   - Endpoints exercised concurrently: `/health`, `/health/db`, `/api/v1/retrieval/search`, `/api/v1/answers/ask`, and JWT-authenticated `/api/v1/admin/metrics`.
   - Result: **20/20 HTTP 200** with security headers (`X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`).
   - Latencies: `wall = 873.05 ms`, `p50 = 397.08 ms`, `p95 = 740.30 ms`.
4. **Rate Limiter Enforcement:**
   - Burst exceeding configured threshold returned **`HTTP 429 Too Many Requests`** with header **`Retry-After: 60`**.
5. **Provisional Synthetic 10-Category Retrieval Evaluation (Sprint 5):**
   - 10 synthetic cases (9 answerable, 1 abstention; **not** a real fiqh benchmark): `Recall@5=1.0`, `Recall@10=1.0`, `Precision@5=0.244444`, `MRR@10=1.0`, `nDCG@10=1.0`, `abstention_accuracy=1.0`, mean total latency `10.39 ms`.
