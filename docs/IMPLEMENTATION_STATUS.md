# Implementation Status Inventory — Ky.ai

## 1. Backend (`backend/`)
- **Core & Security (`app/core/`):**
  - `config.py`: Validated Pydantic Settings (DB SSL/pool, CORS, OIDC/JWT, `ALLOW_STATIC_ADMIN_KEY` production guard, Gemini Embedding 2 & `gemini-3.5-flash` + 45s timeout, Cloudflare R2, rate limit, timeout, optional Telegram).
  - `security.py`: OIDC/JWT Bearer RBAC (`HS256` / `RS256` JWKS) with `UserRole` (`admin`, `curator`, `scholar_reviewer`, `public_user`), `require_roles(*roles)`, dev-only `X-Admin-API-Key` fallback.
  - `middleware.py` & `metrics.py`: Sliding-window rate limiter (`429` + `Retry-After`), request timeout (`504`), security headers, thread-safe `MetricsRegistry`.
- **Database & Migrations (`alembic/versions/`):**
  - 9 reversible migrations (`20261220_0001` through `20261222_0009`), 15 tables, composite FKs, 4 PostgreSQL FTS GIN indexes (`simple`, `arabic`, `indonesian`), `pgvector` `vector(1536)` HNSW cosine index.
- **Ingestion & Shamela MCP (`app/integrations/shamela/`, `app/services/curation_service.py`, `importer_service.py`):**
  - Official `mcp` Python SDK Streamable HTTP client (`shamela_find`, `shamela_open`), staging deduplication, 5 non-interchangeable verification gates, `correction_requested` + `correction_notes`, immutable `original_arabic_text` (`extra="forbid"` HTTP 422), controlled transactional import, chronological `/audit`, optional non-authoritative Telegram notifier (`integrations/notifications/telegram.py`), idempotent `scripts/seed_synthetic_demo.py`.
- **Hybrid Retrieval Engine (`app/retrieval/`):**
  - `normalization.py`, `query_processor.py`, `eligibility.py`, `lexical.py` (PG16 FTS), `embeddings.py` (`models/gemini-embedding-2` 1536-d via `x-goog-api-key`), `semantic.py` (`pgvector`), `hybrid.py` (RRF + explainable reranker + `semantic_min_similarity=0.55`), `evaluation.py`.
- **Grounded AI Answer Engine (`app/answers/`):**
  - `policy.py` (high-stakes escalation, XML `<verified_source>`/`<user_question>` prompt-injection sanitizer, ikhtilaf detector), `gemini_client.py` (`gemini-3.5-flash` via `x-goog-api-key`), `verifier.py` (Citation Integrity Guard, 100% DB-sourced citation cards), `service.py` (strict Retrieval-First abstention).
- **Storage (`app/storage/`):**
  - `providers.py` (HMAC CDN signed URLs) & `r2_provider.py` (pure-Python Cloudflare R2 AWS SigV4 presigned GET URLs), both gated by `resolve_public_page_asset()`.
- **API Routers (`app/api/v1/`):**
  - Public: `/health`, `/health/db`, `/sources`, `/books`, `/references/*`, `POST /retrieval/search`, `POST /answers/ask`.
  - Admin/Reviewer (JWT RBAC): `GET /admin/metrics`, `GET /admin/stats`, `/admin/sources`, `/admin/books`, `/admin/ingestion/shamela/{status,tools,search,open}`, `/admin/ingestion/staging/*` (list, create, detail, validation, decision, import, audit), `POST /admin/ingestion/embeddings/sync`.

## 2. Frontend (`frontend/`)
- **Pages (10/10 built via native Vercel `next build`):**
  - `/` (Landing), `/ask` (Grounded AI Q&A), `/search` (Hybrid Evidence Search), `/references/[passageId]` (Living References Viewer), `/admin` (Admin Operations Dashboard), `/admin/review` (Reviewer Queue & Curation Workbench), `/privacy` (Public Beta Privacy Policy), `/terms` (Public Beta Terms & Scholarly Disclaimer).
- **API Clients (`frontend/src/lib/`):** `retrieval.ts`, `answers.ts`, `references.ts`, `adminReview.ts`, `adminOps.ts` (in-memory Bearer JWT / dev fallback key; zero hardcoded or `NEXT_PUBLIC_*` secrets).
- **Tests (`frontend/tests/`):** 6 Vitest + RTL test suites (`home`, `living-references`, `search`, `review`, `ask`, `public-beta`), 21/21 tests passing.

## 3. Deployment & Operational Artifacts
- `render.yaml` (Render Blueprint for FastAPI backend — `alembic upgrade head && uvicorn`, secret-free `sync: false`).
- `frontend/vercel.json` (Vercel Next.js production security headers, zero Docker dependency).
- `.env.example` & `frontend/.env.example` (placeholder-only templates).
- `docs/` (Architecture, DB Design, API Reference, Living References, Retrieval Engine, Deployment Guide, Operations Runbook, and 12 Public Beta Reports).
