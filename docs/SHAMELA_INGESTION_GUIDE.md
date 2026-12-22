# Shamela MCP Ingestion & Curation Guide — Ky.ai

This guide documents the end-to-end human-in-the-loop workflow for acquiring, verifying, licensing, importing, and embedding classical Islamic texts from Shamela MCP into Ky.ai's curated knowledge base.

> **Core Rule:** Nothing acquired from Shamela MCP is ever auto-published. Every record enters `ingestion_staging_records` as `pending`, remains strictly isolated from public search/answers, and can only enter the public knowledge base after passing all 5 independent verification gates and explicit licensing approval.

---

## Step 1: Verify Shamela MCP Connectivity
- `GET /api/v1/admin/ingestion/shamela/status` — Confirms live Streamable HTTP transport (`https://mcp.shamela.ws`, negotiated `shamela` server version).
- `GET /api/v1/admin/ingestion/shamela/tools` — Lists discovered MCP tools (`shamela_find`, `shamela_find_scoped`, `shamela_open`, `shamela_open_many`).

## Step 2: Acquire Candidates Into Staging
Two read-only acquisition endpoints stage records with automatic deduplication (`dedup_key`):
1. **Keyword Search & Stage:**
   ```http
   POST /api/v1/admin/ingestion/shamela/search
   {
     "keywords": ["شروط الوضوء"],
     "stage_results": true
   }
   ```
2. **Exact Page Open & Stage:**
   ```http
   POST /api/v1/admin/ingestion/shamela/open
   {
     "book_id": 9973,
     "page_id": 33,
     "field": "body",
     "stage_results": true
   }
   ```
- All staged items begin with `staging_status="pending"` and `license_status="pending"`.
- `original_arabic_text` is captured verbatim and is **strictly immutable** (any attempt to mutate it via validation returns HTTP `422`).

## Step 3: Scholarly Verification & Licensing (`/admin/review`)
Open `/admin/review` (authenticated with an in-memory Bearer JWT carrying `curator`, `scholar_reviewer`, or `admin` role):
1. Filter the queue by `staging_status` (`pending`, `correction_requested`, `approved`, `rejected`) or `license_status`.
2. Inspect the immutable RTL Arabic text (`.font-arabic`) alongside footnotes and Shamela provenance.
3. Update bibliographic metadata, optional Indonesian translation, and **5 independent, non-interchangeable gates** (`PATCH /api/v1/admin/ingestion/staging/{id}/validation`):
   - `source_metadata_verified` (bibliographic edition, author, volume, page)
   - `text_transcription_verified` (exact Arabic text checked against authoritative edition)
   - `translation_verified` (checked **only** if an Indonesian translation was reviewed by a qualified reviewer; unverified translations are never shown publicly or embedded)
   - `scholarly_attribution_verified` (madhhab & scholarly attribution confirmed)
   - `license_status` (`approved`, `restricted`, `rejected`, `pending`) + `license_evidence` (e.g., classical pre-modern public-domain work or explicit publisher license; never assume availability in Shamela equals redistribution permission)

## Step 4: Reviewer Decision & Correction Loop
Call `POST /api/v1/admin/ingestion/staging/{id}/decision`:
- `correction_requested` + `notes`: Persists `correction_notes`, records an `AuditEvent`, and returns the item for revision.
- `approved`: Enforces required verification & licensing gates before transitioning to `approved`.
- `rejected`: Permanently blocks import and records an `AuditEvent`.
- Every transition is visible chronologically in `GET /api/v1/admin/ingestion/staging/{id}/audit`.

## Step 5: Controlled Transactional Import
Call `POST /api/v1/admin/ingestion/staging/{id}/import`:
- Permitted **only** when `staging_status="approved"`, `license_status="approved"`, and `metadata_only=false`.
- Atomically creates/links `sources`, `books`, `editions`, `volumes`, `pages`, `passages`, and `passage_pages`, sets `imported_passage_id` (preventing duplicate imports), and writes an `AuditEvent`.

## Step 6: Sync Semantic Embeddings (`pgvector`)
After importing passages, run `POST /api/v1/admin/ingestion/embeddings/sync` (or click **Sync Embeddings** in `/admin`):
```json
{ "limit": 50, "force": false }
```
- Embeds eligible verified passages using `models/gemini-embedding-2` (1536-d L2-normalized) into `passage_embeddings` (`pgvector` HNSW cosine index).
- Embeds `original_arabic_text` plus `indonesian_translation` **only** when `translation_verification_status == 'verified'`.
- Safe to re-run: unchanged passages are skipped via `content_hash` + `(model_name, model_version)` tracking.
