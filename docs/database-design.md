# Database Architecture & Entity Relationships — Ky.ai

## 1. Engine, Conventions, and Integrity Strategy

- **Database:** Managed PostgreSQL 16+ (`psycopg` v3 driver via SQLAlchemy 2)
- **Migrations:** Incremental Alembic migrations (`backend/alembic/versions/`)
- **Primary keys:** UUID (`UUIDPrimaryKeyMixin`)
- **Timestamps:** Timezone-aware UTC `created_at` and `updated_at` (`TimestampMixin`)
- **Status & Enum constraints:** Stored as constrained `VARCHAR` columns with explicit SQL `CHECK` constraints so enums are strictly enforced at the database level while remaining cleanly reversible across migrations.
- **No premature vector dimensions:** Vector embedding columns are intentionally omitted in Sprint 2 until an embedding model is selected and evaluated.
- **Immutable Arabic text & separate translations:** `passages.original_arabic_text` is never overwritten by normalization or OCR. `normalized_search_text` and `indonesian_translation` are stored separately, with `translation_verification_status` tracked independently from `verification_status`.

## 2. Entity Relationship Diagram

```mermaid
erDiagram
    sources ||--o{ documents : "has"
    sources ||--o{ books : "registers"
    sources ||--o{ passages : "attributes"
    books ||--o{ editions : "published as"
    documents |o--o{ editions : "backs"
    editions ||--o{ volumes : "contains"
    editions ||--o{ chapters : "organizes"
    volumes |o--o{ chapters : "scopes"
    chapters |o--o{ chapters : "parent of"
    editions ||--o{ pages : "paginates"
    volumes ||--o{ pages : "contains"
    pages ||--o{ passage_pages : "links"
    passages ||--o{ passage_pages : "spans"
    chapters |o--o{ passages : "classifies"
    documents |o--o{ passages : "locates"
    passage_pages ||--o{ page_anchors : "highlights"
    passages ||--o{ passage_relations : "from"
    passages ||--o{ passage_relations : "to"
```

## 3. Schema Summary

### System Infrastructure (Sprint 1 — `20261220_0001`)
- **`system_metadata`**: Key-value operational metadata.
- **`audit_events`**: Append-only audit log recording `event_type`, `actor_type`, `actor_id`, `resource_type`, `resource_id`, `request_id`, and `payload` inside the same transaction as mutations.

### Source Registry (Sprint 2 — `20261220_0002`)
- **`sources`**: Authoritative registry of knowledge sources (`classical_book`, `institutional_fatwa`, `bahtsul_masail`, `scholarly_article`, `research_publication`, `other_approved`). Tracks `license_status` (`pending`, `approved`, `restricted`, `rejected`) and `verification_status` (`pending`, `verified`, `rejected`).
- **`documents`**: Physical/digital artifacts linked to `sources` via `source_id` (`ON DELETE RESTRICT`) with unique `checksum_sha256`, `file_size_bytes > 0`, and independent `license_status` (defaulting to `pending` — public PDFs are never assumed redistributable).

### Book Metadata (Sprint 2 — `20261220_0003`)
- **`books`**: Canonical bibliographic works storing Arabic and Latin titles, author identity, `madhhab`, `original_language`, and `verification_status`.
- **`editions`**: Specific printed/published editions linked to `books` (`ON DELETE RESTRICT`) and optionally `documents` (`ON DELETE SET NULL`). Enforces `UNIQUE (book_id, edition_identifier)` and `UNIQUE (edition_fingerprint)` so editions remain distinct and non-duplicated.
- **`volumes`**: Volume records scoped to an edition with `UNIQUE (edition_id, volume_number)` and composite `UNIQUE (id, edition_id)` for downstream referential integrity.
- **`chapters`**: Hierarchical table-of-contents (`parent_chapter_id` self-FK, `depth >= 0`, `chapter_order >= 1`, valid `start_page_number <= end_page_number`) with **composite FK** `(volume_id, edition_id) -> volumes(id, edition_id)` preventing cross-edition volume references.

### Knowledge Content & Living References (Sprint 2 — `20261220_0004` + Hardening `20261220_0005`)
- **`pages`**: Edition- and volume-scoped page records with scan image metadata (`image_uri`, `image_width`, `image_height`, `image_mime_type`, `image_checksum_sha256`, `image_metadata`). Enforces `UNIQUE (volume_id, page_number)` and **composite FK** `(volume_id, edition_id) -> volumes(id, edition_id)`.
- **`passages`**: Knowledge units supporting both classical books and non-book sources (institutional fatwas, Bahtsul Masail, scholarly articles, digital documents). Stores immutable `original_arabic_text`, `normalized_search_text`, separate `indonesian_translation` + `translation_verification_status`, `content_hash`, optional `document_id`, `locator_type`, and `locator_value`. Enforces conditional checks: every passage must have either a book `edition_id` or a `document_id`/`locator_value`; when book fields are populated, composite FKs `(volume_id, edition_id) -> volumes(id, edition_id)` and `(page_id, edition_id, volume_id) -> pages(id, edition_id, volume_id)` enforce exact consistency.
- **`passage_pages`**: Ordered many-to-many join table enabling passages to span multiple pages (`page_order`) and pages to contain multiple passages (`sequence_on_page`). Enforces composite FK `(page_id, edition_id, volume_id) -> pages(id, edition_id, volume_id)` and `UNIQUE (id, page_id, passage_id)` for anchor binding.
- **`page_anchors`**: Visual highlight boxes/polygons for Living References bound strictly via **composite FK** `(passage_page_id, page_id, passage_id) -> passage_pages(id, page_id, passage_id)`. Enforces `x >= 0, y >= 0, width > 0, height > 0` and for `normalized_0_1`: `x + width <= 1.0` and `y + height <= 1.0`.
- **`passage_relations`**: Directed passage graph (`previous`, `next`, `commentary_on`, `abridgment_of`, `cross_reference`, `translation_of`) with `from_passage_id != to_passage_id` and `UNIQUE (from_passage_id, to_passage_id, relation_type)`.

### Knowledge Ingestion Staging (Sprint 3 — `20261220_0006` + Sprint 6 — `20261222_0009`)
- **`ingestion_staging_records`**: Strictly separated staging table for Shamela MCP and manual curation candidates before approval and controlled import. Tracks `provider`, `source_type`, `staging_status` (`pending`/`processing`/`correction_requested`/`approved`/`rejected`), `correction_notes` (nullable `TEXT` added in `20261222_0009` for reviewer feedback), four distinct non-interchangeable verification flags (`source_metadata_verified`, `text_transcription_verified`, `translation_verified`, `scholarly_attribution_verified`), explicit licensing (`license_status`, `license_evidence`, `metadata_only`), separate text representations (`original_arabic_text` immutable, `normalized_search_text`, `footnotes_text`, `indonesian_translation`), multi-page `page_numbers_json`, non-book document/locator fields, provenance (`external_source_url`, `mcp_tool_name`, `retrieved_at`), unique `dedup_key`, `retry_count`, `last_error`, and `imported_passage_id` (preventing duplicate imports).

### Vector Embeddings (Sprint 5 Batch A — `20261222_0008`)
- **`passage_embeddings`**: Stores versioned multilingual semantic vectors (`vector(1536)` on PostgreSQL with HNSW cosine index `ix_passage_embeddings_hnsw_cosine`; JSON fallback on SQLite). Enforces `UNIQUE (passage_id, model_name, model_version)` and `CHECK (dimensions > 0 AND dimensions <= 2000)` to prevent silently mixing incompatible embedding models and enable side-by-side re-embedding. Tracks `embedded_text_scope` (`arabic_and_verified_id` vs `arabic_only`) and `content_hash` so unverified translations never enter vectors.

## 4. Alembic Migration Revisions

| Revision ID | Revises | Description |
| :--- | :--- | :--- |
| `20261220_0001` | *(base)* | PostgreSQL `vector` extension, `system_metadata`, `audit_events` |
| `20261220_0002` | `20261220_0001` | Source registry tables (`sources`, `documents`) |
| `20261220_0003` | `20261220_0002` | Book metadata tables (`books`, `editions`, `volumes`, `chapters`) |
| `20261220_0004` | `20261220_0003` | Knowledge content & visual reference tables (`pages`, `passages`, `page_anchors`, `passage_relations`) |
| `20261220_0005` | `20261220_0004` | Architecture hardening: `chapters` composite FK, `passage_pages` + safe data backfill, non-book `document_id`/locators, `page_anchors` composite FK to `passage_pages` |
| `20261220_0006` | `20261220_0005` | Knowledge ingestion staging table (`ingestion_staging_records`) |
| `20261222_0007` | `20261220_0006` | Granular `passages` verification gates (`text_transcription_verified`, `scholarly_attribution_verified`) + 4 PostgreSQL FTS GIN indexes |
| `20261222_0008` | `20261222_0007` | `passage_embeddings` (`pgvector` `vector(1536)` + HNSW `vector_cosine_ops` index + model/version isolation) |
| `20261222_0009` | `20261222_0008` | Reviewer correction workflow: `correction_notes` column + `correction_requested` status in `ingestion_staging_records` CHECK constraint |

> **Sprint 4 Note:** The Living References Viewer cleanly reuses the existing 14-table schema (`20261220_0006`), including `passage_pages`, `page_anchors`, and `pages` image metadata, with no additional schema migration required.

## 5. Migration Operations

```bash
cd backend
# Apply all migrations
.venv/bin/alembic upgrade head

# Check active revision
.venv/bin/alembic current

# Roll back one revision safely (after backing up production DB)
.venv/bin/alembic downgrade -1
```
