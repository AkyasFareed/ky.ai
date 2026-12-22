# Shamela MCP Integration — Ky.ai (Implemented in Sprint 3)

> **Status:** Implemented & Live-Verified in Sprint 3  
> **Endpoint:** `https://mcp.shamela.ws`  
> **Verified Server:** `shamela` (`المكتبة الشاملة`) `v8.1.0` (`https://shamela.ws`)  
> **Verified Transport:** Official MCP **Streamable HTTP** (`POST`, JSON-RPC 2.0, `Accept: application/json, text/event-stream`, negotiated `protocolVersion: 2025-11-25`; `GET` returns `405 Method Not Allowed`)

---

## 1. Dynamically Discovered Tools (Live Verified)

Tools are discovered dynamically at runtime via `session.list_tools()` (`backend/app/integrations/shamela/discovery.py`) rather than hardcoded. Live discovery against `https://mcp.shamela.ws` returns 4 read-only tools (`readOnlyHint: true`):

| Tool Name | Required Inputs | Key Optional Parameters | Purpose |
| :--- | :--- | :--- | :--- |
| `shamela_find` | `keywords` (array of Arabic phrases) | `author_queries`, `book_queries`, `category_ids`, `cursor`, `difficulty`, `field` | Primary read-only search across Shamela sources |
| `shamela_find_scoped` | *(none)* | `author_ids`, `author_names`, `book_ids`, `book_names`, `category_ids`, `query`, `queries`, `within_pages`, `field`, `limit`, `sort` | Scoped follow-up search |
| `shamela_open` | `book_id`, `page_id` | `cursor`, `field` (`body` \| `footnotes`), `max_chars` | Read a single page (body or footnotes) |
| `shamela_open_many` | `pages` (1–8 items with `book_id`, `page_id`) | `context` (0–3 neighboring pages), `max_total_chars` | Batch read pages with optional neighboring context |

---

## 2. Implemented Backend Package (`backend/app/integrations/shamela/`)

- `config.py` — Backend-only `ShamelaConfig` loaded from `SHAMELA_MCP_*` environment variables (never exposed to frontend).
- `exceptions.py` — `ShamelaError`, `ShamelaUnavailableError` (`503`), `ShamelaTimeoutError` (`504`), `ShamelaRateLimitError` (`429`), `ShamelaToolNotFoundError` (`502`).
- `schemas.py` — `DiscoveredToolInfo`, `ShamelaConnectionStatus`, `NormalizedShamelaRecord`.
- `client.py` — Official `mcp` Python SDK (`streamablehttp_client` + `ClientSession`) with connection/request timeouts, bounded retries with backoff, HTTP 429 `Retry-After` handling, structured logging, and graceful fallback when disabled or unreachable.
- `discovery.py` — Dynamic read-only capability resolution (`resolve_search_tool`, `resolve_open_page_tool`).
- `tools.py` — Read-only `search_books` and `read_page` operations backed by dynamic discovery.
- `adapter.py` — Response normalizer preserving exact `original_arabic_text`, generating separate `normalized_search_text`, separating `footnotes_text` when exposed, extracting provided citation metadata without fabricating missing fields, and computing SHA-256 `content_hash` + `dedup_key`.

---

## 3. Governance & Safety Guarantees

- **Untrusted External Content:** All MCP payloads are treated as untrusted data; embedded instructions inside retrieved texts are never executed.
- **No Auto-Publish:** Search results staged via `POST /api/v1/admin/ingestion/shamela/search` (`stage_results=true`) land strictly in `ingestion_staging_records` with `staging_status='pending'` and `license_status='pending'`.
- **Licensing Enforcement:** MCP availability does **not** grant redistribution rights. Records require explicit `license_status='approved'` (and `metadata_only=False`) plus `source_metadata_verified` and `text_transcription_verified` before controlled import.
- **No Raw MCP Public Answering:** Public endpoints remain strictly isolated from staging records and raw MCP responses.
