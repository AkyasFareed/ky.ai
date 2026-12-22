# API Endpoints Reference — Ky.ai

Base path: `/api/v1` (root `/health` and `/health/db` are also exposed for load-balancer probes).

## Authentication & Access Control Model

### OIDC/JWT Bearer RBAC + Dev Fallback (Sprint 8)
- **Public endpoints (`/api/v1/sources`, `/api/v1/books`, `/api/v1/references/*`, `POST /api/v1/retrieval/search`, `POST /api/v1/answers/ask`):** Return **only** `license_status='approved'` and verified records using explicit public-safe schemas. Internal storage references (`url_or_storage_ref`), `license_notes`, `verification_notes`, `metadata_json`, staging records, and unverified Indonesian translations are never exposed.
- **Administrative & Reviewer endpoints (`/api/v1/admin/*` and `POST`/`PATCH` writes):** Protected by `require_roles(*allowed_roles)` / `require_admin_write_access` (`backend/app/core/security.py`), supporting:
  1. **OIDC/JWT Bearer Tokens (`Authorization: Bearer <token>`):** Verified via `PyJWT` using `HS256` (`JWT_SECRET_KEY`) or `RS256` via JWKS (`JWT_JWKS_URL`), validating `JWT_ISSUER` / `JWT_AUDIENCE` when configured. Maps `role`/`roles` claim to `UserRole` and sets `actor_id = payload["sub"]`:
     - `admin`: Full registry, licensing, metrics, and system administration.
     - `curator`: Source/document registration, metadata editing, and staging imports.
     - `scholar_reviewer`: Scholarly verification, correction requests, and approval of Arabic passages, translations, and page anchors.
     - `public_user`: Read-only access to approved, verified public endpoints (`403 Forbidden` on admin/reviewer routes).
  2. **Development-Only Static Key Fallback (`X-Admin-API-Key`):** Allowed **only** when `ALLOW_STATIC_ADMIN_KEY=true` in non-production environments (`APP_ENV != "production"`). Setting `ALLOW_STATIC_ADMIN_KEY=true` with `APP_ENV=production` is rejected at startup.

## Health Endpoints

| Method | Path | Access | Description |
| :--- | :--- | :--- | :--- |
| `GET` | `/health` or `/api/v1/health` | Public | Application liveness, version, environment, and supported madhhabs |
| `GET` | `/health/db` or `/api/v1/health/db` | Public | Database connectivity, latency, and `pgvector` status (`503` if unreachable) |

## Public Catalog Endpoints (Approved & Verified Only)

| Method | Path | Access | Response Schema |
| :--- | :--- | :--- | :--- |
| `GET` | `/api/v1/sources` | Public | `SourcePublicListResponse` (filters: `source_type`, `madhhab`, `limit`, `offset`) |
| `GET` | `/api/v1/sources/{source_id}` | Public | `SourcePublicRead` (`404` if missing, pending, restricted, or rejected) |
| `GET` | `/api/v1/books` | Public | `BookPublicListResponse` (filters: `source_id`, `madhhab`, `limit`, `offset`) |
| `GET` | `/api/v1/books/{book_id}` | Public | `BookPublicRead` (`404` if book or parent source is not approved & verified) |

## Public Living References Endpoints (Approved & Verified Only)

| Method | Path | Access | Response Schema |
| :--- | :--- | :--- | :--- |
| `GET` | `/api/v1/references/{passage_id}` | Public | `LivingReferenceResponse` (full bibliographic, 5-state verification breakdown, multi-page assets & verified anchors) |
| `GET` | `/api/v1/references/{passage_id}/pages` | Public | `ReferencePagesResponse` (ordered pages, licensed assets, verified anchors) |
| `GET` | `/api/v1/references/{passage_id}/context` | Public | `ReferenceContextResponse` (surrounding `previous_passages`, `current_passage`, `next_passages`) |
| `GET` | `/api/v1/references/pages/{page_id}` | Public | `PublicPageDetailResponse` (single licensed page with all verified passages & anchors) |

## Public Hybrid Retrieval Endpoints (Approved & Verified Only)

| Method | Path | Access | Response Schema |
| :--- | :--- | :--- | :--- |
| `POST` | `/api/v1/retrieval/search` | Public | `RetrievalSearchResponse` (hybrid lexical FTS + `pgvector` semantic search, explainable reranking, Shafi'i default, strict public eligibility, honest abstention) |

### `POST /api/v1/retrieval/search` Contract

- **Request Body (`RetrievalSearchRequest`):**
  - `query` (`string`, required, `1..1000` chars, non-blank; rejects empty quoted phrases such as `""`, `«»`, `“”`)
  - `madhhab` (`"shafii" | "hanafi" | "maliki" | "hanbali" | "all" | null`, optional; defaults to `"shafii"` unless `include_all_madhhabs=true` or `madhhab="all"`)
  - `include_all_madhhabs` (`boolean`, default `false`)
  - `language_preference` (`"auto" | "ar" | "id"`, default `"auto"`)
  - `limit` (`integer`, `1..50`, default `10`)
  - `offset` (`integer`, `>= 0`, default `0`)
  - `use_semantic` (`boolean`, default `true`)
- **Response Body (`RetrievalSearchResponse`):**
  - `query`: `{ raw_query, detected_language ("ar"|"id"|"mixed"), is_exact_phrase, language_preference }`
  - `madhhab_filter` (`string | null`), `include_all_madhhabs` (`boolean`)
  - `evidence_status`: `"sufficient" | "low_confidence" | "insufficient_evidence"`
  - `config_version` (`string`), `total_returned` (`integer`)
  - `results` (`RetrievalEvidenceItemRead[]`): each item includes `passage_id`, `final_score`, `rrf_score`, `lexical_score`, `lexical_rank`, `semantic_similarity`, `semantic_rank`, `retrieval_methods`, `lexical_match_types`, `rerank_signals`, immutable `original_arabic_text`, verified-only `indonesian_translation` (`null` if unverified), 5-flag `verification` (`VerificationBreakdown`), `madhhab`, nested `bibliographic` (`BibliographicMetadataRead`) plus flat bibliographic provenance fields (`source_id`, `source_name`, `source_type`, `book_id`, `book_title_arabic`, `book_title_latin`, `edition_id`, `edition_identifier`, `volume_number`, `chapter_id`, `printed_page_labels`, `page_ids`, `locator_type`, `locator_value`, `previous_passage_id`, `next_passage_id`), and `living_reference_path` (`/references/{passage_id}`)
  - `stage_timings_ms` (`Record<string, number>`)
  - `no_evidence_message` (`string | null`, localized Indonesian/Arabic honest abstention message when `evidence_status == "insufficient_evidence"`)
- **Security & Isolation Guarantees:** Strictly enforces `apply_public_passage_eligibility()` (`license_status='approved'` & verified passages only), never leaks staging records, admin notes, internal storage URIs, or unverified Indonesian translations.

## Public Grounded AI Answer Engine Endpoints (Approved & Verified Only)

| Method | Path | Access | Response Schema |
| :--- | :--- | :--- | :--- |
| `POST` | `/api/v1/answers/ask` | Public | `AnswerAskResponse` (strict Retrieval-First grounded Q&A, Citation Integrity Guard, DB-only citation cards, Shafi'i default, ikhtilaf & high-stakes scholar escalation, honest abstention) |

### `POST /api/v1/answers/ask` Contract

- **Request Body (`AnswerAskRequest`):**
  - `question` (`string`, required, `1..1500` chars, non-blank)
  - `madhhab` (`"shafii" | "hanafi" | "maliki" | "hanbali" | "all" | null`, optional; defaults to `"shafii"` unless `include_all_madhhabs=true` or `madhhab="all"`)
  - `include_all_madhhabs` (`boolean`, default `false`)
  - `language_preference` (`"auto" | "id" | "ar"`, default `"auto"`)
  - `max_sources` (`integer`, `1..10`, default `5`)
  - `use_semantic` (`boolean`, default `true`)
- **Response Body (`AnswerAskResponse`):**
  - `question` (`string`), `detected_language` (`"ar" | "id" | "mixed"`), `madhhab_filter` (`string | null`), `include_all_madhhabs` (`boolean`)
  - `status`: `"answered" | "abstained" | "low_confidence"`
  - `confidence_level`: `"high" | "medium" | "low" | "none"`
  - `answer_indonesian` (`string | null`), `answer_arabic` (`string | null`)
  - `claims` (`VerifiedClaimRead[]`): `[{ statement, cited_passage_ids, madhhab, verified }]` — fabricated `cited_passage_ids` are stripped and unsupported claims are flagged `verified=false`
  - `citations` (`AnswerCitationRead[]`): 100% database-sourced cards `[{ passage_id, original_arabic_text, indonesian_translation, translation_verified, madhhab, source_name, book_title_arabic, book_title_latin, edition_identifier, volume_number, printed_page_labels, locator_value, living_reference_path }]`
  - `ikhtilaf_detected` (`boolean`), `madhhabs_represented` (`string[]`), `citation_coverage` (`float`, `0.0..1.0`)
  - `requires_scholar_escalation` (`boolean`), `escalation_notice` (`string | null`) — triggered for high-stakes topics (divorce/talaq/khulu, inheritance/waris/faraid, custody, hudud/qisas, medical/crisis)
  - `disclaimer` (`string`, localized non-mufti disclaimer), `abstention_reason` (`string | null`), `stage_timings_ms` (`Record<string, number>`)
- **Strict Retrieval-First Guarantee:** If hybrid retrieval returns `0` eligible passages or `insufficient_evidence`, the endpoint abstains immediately **without calling Gemini** (`status="abstained"`, `confidence_level="none"`, `citations=[]`). All retrieved text and user questions are sanitized and wrapped in `<verified_source>` / `<user_question>` XML boundaries to defend against prompt injection.

## Administrative Registry & Monitoring Endpoints (Bearer JWT RBAC / Dev `X-Admin-API-Key`)

| Method | Path | Access | Description |
| :--- | :--- | :--- | :--- |
| `GET` | `/api/v1/admin/metrics` | Admin (`admin`) | Lightweight operational metrics snapshot (request counts, 4xx/5xx errors, auth failures, retrieval/answer/ingestion counts & latencies) |
| `GET` | `/api/v1/admin/sources` | Admin | Full source list including `pending`/`restricted`/`rejected` & internal metadata |
| `GET` | `/api/v1/admin/sources/{source_id}` | Admin | Full `SourceRead` including storage ref and review notes |
| `POST` | `/api/v1/sources` | Admin | Register a new source (`201 Created`) + `source.created` audit event |
| `PATCH` | `/api/v1/sources/{source_id}` | Admin | Partial update + `source.updated` audit event |
| `GET` | `/api/v1/admin/books` | Admin | Full book list including `pending`/`rejected` |
| `GET` | `/api/v1/admin/books/{book_id}` | Admin | Full `BookRead` |
| `POST` | `/api/v1/books` | Admin | Register a book (`404` if source missing, `409` if source `license_status == 'rejected'`) + audit event |

## Administrative Ingestion & Shamela MCP Endpoints (`X-Admin-API-Key`)

| Method | Path | Access | Description |
| :--- | :--- | :--- | :--- |
| `GET` | `/api/v1/admin/ingestion/shamela/status` | Admin | Live Shamela MCP connectivity & negotiated protocol/server version |
| `GET` | `/api/v1/admin/ingestion/shamela/tools` | Admin | Dynamic MCP tool discovery (`list_tools()`) |
| `POST` | `/api/v1/admin/ingestion/shamela/search` | Admin | Read-only Shamela search with optional staging (`stage_results=true`) & deduplication |
| `GET` | `/api/v1/admin/ingestion/staging` | Admin | List staging records (filters: `provider`, `source_type`, `staging_status`, `license_status`) |
| `POST` | `/api/v1/admin/ingestion/staging` | Admin | Create a staging record manually (book or non-book) with deduplication |
| `GET` | `/api/v1/admin/ingestion/staging/{record_id}` | Admin | Full staging record detail |
| `PATCH` | `/api/v1/admin/ingestion/staging/{record_id}/validation` | Admin | Update distinct verification flags, licensing status/evidence, translation, and metadata (`extra="forbid"`; mutating `original_arabic_text` is rejected with HTTP `422`) |
| `POST` | `/api/v1/admin/ingestion/staging/{record_id}/decision` | Admin | Explicit `approved` / `rejected` / `correction_requested` transition with optional `notes` (enforces verification & licensing gates; persists `correction_notes`; records `AuditEvent`; optional non-blocking Telegram notification) |
| `POST` | `/api/v1/admin/ingestion/staging/{record_id}/import` | Admin | Controlled transactional import into curated KB (supports multi-page books & non-book documents) |
| `GET` | `/api/v1/admin/ingestion/staging/{record_id}/audit` | Admin | Chronological `AuditEvent` history for the staging record (and its imported passage if imported), returning `StagingAuditHistoryResponse` (`{ staging_record_id, imported_passage_id, items }`) |
