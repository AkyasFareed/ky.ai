# Ky.ai — Islamic Knowledge Assistant Platform

A production-oriented Islamic knowledge assistant prioritizing **exact Arabic quotation accuracy**, **verified Indonesian and Arabic translations**, **scholarly attribution**, **clear separation between the four Sunni madhhabs**, and **visual scanned-book references (Living References)**.

> **Current Status:** Sprint 2 Complete — Knowledge Base Database Foundation & Source/Book Registry APIs. Gemini generation, RAG retrieval, embeddings, and public chat UI remain out of scope until later sprints.

## Architecture & Deployment Model

- **Frontend:** Next.js + TypeScript + Tailwind CSS (deployment target: **Vercel**, zero Docker dependency)
- **Backend:** Python 3.12+ + FastAPI + SQLAlchemy 2 + Alembic + Pydantic (separately hosted)
- **Database:** Managed PostgreSQL (with `pgvector` prepared; vector columns deferred until embedding model evaluation)
- **Local Containers:** Docker Compose (`docker-compose.yml`) is **optional** for local development.

## Core Decisions

- **Product name:** `Ky.ai`
- **Target audience:** General public
- **Madhhab coverage:** Hanafi, Maliki, Shafi'i, Hanbali (**default: Shafi'i**)
- **Knowledge management:** Curated and verified sources only; never assume publicly accessible PDFs are licensed for redistribution
- **Primary AI provider (later sprints):** Gemini API
- **Guiding principle:** Accuracy over answer completion

## Environment Configuration

Copy the environment template and configure values before running locally:

```bash
cp .env.example .env
```

Key variables (see [.env.example](.env.example)):
- `DATABASE_URL`: PostgreSQL SQLAlchemy URL (`postgresql+psycopg://...`)
- `ADMIN_API_KEY`: Explicit secret required in `X-Admin-API-Key` for write endpoints (`POST`/`PATCH`). Leave empty to keep writes disabled. Never expose to frontend code.
- `CORS_ORIGINS`: Comma-separated allowed frontend origins (wildcard `*` with credentials is rejected).

## Database Migrations (Alembic)

Run all Alembic commands from `backend/` with `DATABASE_URL` configured:

1. **Run migrations (upgrade to latest):**
   ```bash
   cd backend
   .venv/bin/alembic upgrade head
   ```
2. **Check current migration status and history:**
   ```bash
   .venv/bin/alembic current
   .venv/bin/alembic history --verbose
   ```
3. **Roll back a migration safely (one revision at a time):**
   ```bash
   # Roll back one step (e.g., 20261220_0004 -> 20261220_0003)
   .venv/bin/alembic downgrade -1
   # Or roll back to a specific revision identifier
   .venv/bin/alembic downgrade 20261220_0002
   ```
   > Always take a database backup before running `downgrade` in staging or production. Never manually edit `alembic_version`.

## Running Automated Tests

### Backend (`pytest` + `ruff`)
```bash
cd backend
.venv/bin/pytest
.venv/bin/ruff check app tests alembic
```

### Frontend (`vitest` + `tsc` + `next build`)
```bash
cd frontend
npm test
npm run typecheck
npm run build
```

## Creating a Source Registry Record

Write endpoints require `ADMIN_API_KEY` configured in the backend environment and passed via `X-Admin-API-Key`:

```bash
curl -X POST http://localhost:8000/api/v1/sources \
  -H "Content-Type: application/json" \
  -H "X-Admin-API-Key: $ADMIN_API_KEY" \
  -d '{
    "name": "Minhaj al-Talibin Classical Registry",
    "source_type": "classical_book",
    "institution_or_publisher": "Dar al-Minhaj",
    "author_or_organization": "Imam al-Nawawi",
    "madhhab": "shafii",
    "license_status": "pending",
    "verification_status": "pending"
  }'
```

## Documentation

- [Architecture Overview](docs/architecture.md)
- [Database Architecture & ERD](docs/database-design.md)
- [API Endpoints Reference](docs/api-endpoints.md)
- [Source & Curation Policy](docs/source-policy.md)
- [Fiqh & Madhhab Policy](docs/fiqh-policy.md)
- [Safety & Governance Policy](docs/safety-policy.md)
- [Testing Guide](tests/README.md)
