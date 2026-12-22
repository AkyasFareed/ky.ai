# System Architecture — Ky.ai

## 1. Architectural Goals

Ky.ai is designed around six non-negotiable engineering and domain principles:

1. **Accuracy over answer completion:** Prefer abstention or escalation to qualified scholars over speculative or uncited answers.
2. **Exact Arabic & separate translations:** Original Arabic passages are preserved immutably; search normalization and Indonesian translations are stored separately with independent verification states.
3. **Traceable & visual references:** Every passage is tied to an edition, volume, and page via composite foreign keys, with normalized `page_anchors` supporting future Living References highlights.
4. **Clear separation of madhhabs:** Hanafi, Maliki, Shafi'i (default), and Hanbali attributions are modeled explicitly.
5. **Clean layered backend:** Strict separation of SQLAlchemy models, Pydantic schemas, repositories, transactional services, and FastAPI routers.
6. **Cloud-native deployment without Docker lock-in:** Next.js frontend deploys directly to **Vercel** (`output: "standalone"` is enabled conditionally only when `DOCKER_BUILD=1`), communicating with a separately hosted FastAPI backend and managed PostgreSQL database.

## 2. Backend Layering (`backend/app/`)

- `core/config.py`: Validated Pydantic Settings (`DATABASE_URL`, `DB_SSL_MODE`, `DB_POOL_RECYCLE`, `DEFAULT_MADHHAB=shafii`, `CORS_ORIGINS`, `ADMIN_API_KEY`, `ALLOW_STATIC_ADMIN_KEY`, `JWT_*`, `GEMINI_API_KEY`, `GEMINI_ANSWER_MODEL`, `STORAGE_PROVIDER`, `R2_*`, `RATE_LIMIT_*`, `REQUEST_TIMEOUT_SECONDS`, optional `TELEGRAM_*`).
- `core/security.py`: OIDC/JWT Bearer RBAC (`PyJWT` HS256 / RS256 JWKS) mapping `role`/`roles` claims to `UserRole` (`admin`, `curator`, `scholar_reviewer`, `public_user`) and setting `actor_id = sub`, with `require_roles(*allowed_roles)` and a dev-only `X-Admin-API-Key` fallback rejected in `APP_ENV=production`.
- `core/middleware.py` & `core/metrics.py`: Sliding-window rate limiting (`429` + `Retry-After`), request timeout guard (`504`), security headers (`nosniff`, `DENY`, `Referrer-Policy`, `Permissions-Policy`), and thread-safe `MetricsRegistry` exposed at `GET /api/v1/admin/metrics`.
- `core/logging.py` & `core/exceptions.py`: Structured JSON/text logging with `X-Request-ID` correlation and safe error envelopes.
- `db/base.py` & `db/session.py`: SQLAlchemy 2 base, mixins, pooled engine (`pool_recycle`, optional PostgreSQL `sslmode`), SQLite FK pragma enforcement for tests, and health checks.
- `retrieval/`: Modular Hybrid Retrieval Engine (`normalization.py`, `query_processor.py`, `eligibility.py`, `lexical.py` PostgreSQL FTS, `embeddings.py` Gemini Embedding 2 1536-d REST client + versioning pipeline, `semantic.py` pgvector cosine search, `hybrid.py` RRF fusion + explainable reranker + context & abstention, `evaluation.py` IR metrics & provisional synthetic suite).
- `answers/`: Grounded AI Answer Engine (`policy.py` high-stakes scholar escalation, XML `<verified_source>`/`<user_question>` prompt-injection sanitizer, ikhtilaf detector; `gemini_client.py` lightweight `httpx` structured-JSON Gemini provider; `verifier.py` Citation Integrity Guard building 100% DB-sourced citation cards; `service.py` strict Retrieval-First orchestrator that abstains without calling Gemini when evidence is insufficient).
- `storage/`: Cloud-ready page asset abstraction supporting HMAC CDN signed URLs (`providers.py`) and pure-Python AWS SigV4 Cloudflare R2 presigned GET URLs (`r2_provider.py`, zero `boto3` dependency), both strictly gated by explicit licensing & verification checks.
- `integrations/shamela/`: Backend-only official MCP Python SDK client (`streamablehttp_client`), dynamic tool discovery, read-only search/open helpers, and Arabic/citation normalizer.
- `integrations/notifications/telegram.py`: Optional, non-authoritative `TelegramReviewerNotifier` (disabled by default unless `TELEGRAM_BOT_TOKEN` & `TELEGRAM_CHAT_ID` are configured; fire-and-forget on staging decisions; never a source of truth for review state and never blocks curation).
- `scripts/seed_synthetic_demo.py`: Idempotent `SYNTHETIC-DEMO` seeder creating clearly labeled synthetic staging & verified public records for local end-to-end demonstrations.
- `models/`: Normalized ORM models (`system.py`, `enums.py`, `source.py`, `book.py`, `knowledge.py`, `ingestion.py`).
- `schemas/`: Separated public-safe schemas (`SourcePublicRead`, `BookPublicRead`, `reference.py`, `retrieval.py`, `answers.py`), administrative schemas (`SourceRead`, `BookRead`), and ingestion/curation schemas (`ingestion.py` with `extra="forbid"` immutability enforcement).
- `repositories/`: Pure SQLAlchemy persistence operations (`source_repository.py`, `book_repository.py`, `ingestion_repository.py`, `reference_repository.py`).
- `services/`: Transactional business logic (`source_service.py`, `book_service.py`, `curation_service.py`, `importer_service.py`, `reference_service.py`).
- `api/v1/`: Thin REST route handlers (`health.py`, `sources.py`, `books.py`, `references.py`, `retrieval.py`, `answers.py`, `admin.py`, `ingestion.py`).

## 3. Frontend Application (`frontend/src/`)

- **Vercel-Native Configuration:** `frontend/vercel.json` defines production security headers (`X-Content-Type-Options`, `X-Frame-Options`, `Referrer-Policy`, `Permissions-Policy`) with zero Docker dependency (`output: "standalone"` enabled only when `DOCKER_BUILD=1`).
- **Public Routes:** `/` (landing), `/ask` (Grounded AI Q&A with session history, Shafi'i default, ikhtilaf & high-stakes scholar escalation banners, expandable RTL Arabic citations linked to Living References), `/search` (Hybrid Evidence Search UI), and `/references/[passageId]` (Living References Viewer with synchronized scan highlights, immutable Arabic text, verified-only translation, and bibliographic details).
- **Reviewer Platform Route:** `/admin/review` (`ReviewerDashboard.tsx`, `ReviewDetailPanel.tsx`, `lib/adminReview.ts`) supporting in-memory **Bearer JWT** (`Authorization: Bearer <token>`) or dev-only `X-Admin-API-Key` session authentication (zero hardcoded keys or `NEXT_PUBLIC_*` admin secrets), Shamela MCP search & staging, filterable queues, 5 independent verification gates, Approve / Request Correction / Reject workflows, Controlled Import, and chronological Audit History.
