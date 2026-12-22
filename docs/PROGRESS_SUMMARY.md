# Ky.ai — Project Progress Summary (Living Handoff Document)

> **Terakhir diperbarui:** 2026-12-23 (Public Beta Gap Closure & **Zero-Mock Live E2E** selesai & terverifikasi penuh pada Shamela MCP live + PostgreSQL 16/`pgvector` + Gemini Embedding 2 + Gemini 3.5 Flash)  
> **Status Saat Ini:** **Sprint 1–8 + Public Beta Gap Closure SELESAI & TERVERIFIKASI LIVE E2E.** Gates A, B (teknis), dan C **LULUS**. **Gate D** (provisioning cloud live: Neon, Render, Vercel, Cloudflare R2, OIDC IdP) dan **Gate E** (populasi korpus kitab nyata permanen) menunggu tindakan & kredensial pemilik proyek.  
> **Tujuan Dokumen:** Rangkuman menyeluruh progres teknis, keputusan arsitektur, hasil pengujian, dan pekerjaan tersisa agar mudah dibaca ulang atau dibagikan ke AI/reviewer lain.

---

## 1. Konteks & Keputusan Inti Proyek

- **Nama Produk:** `Ky.ai`
- **Target Audiens:** Masyarakat umum (*general public*)
- **Prinsip Utama:**
  - **Akurasi di atas kelengkapan jawaban** (*accuracy over answer completion*).
  - **Teks Arab asli immutable:** `original_arabic_text` tidak pernah ditimpa normalisasi atau OCR; `normalized_search_text`, `footnotes_text`, dan `indonesian_translation` disimpan terpisah.
  - **Pemisahan 4 mazhab Sunni:** Hanafi, Maliki, Shafi'i (**default**), Hanbali.
  - **Sumber terkurasi & berlisensi:** PDF publik maupun ketersediaan di MCP **tidak pernah** diasumsikan boleh dipublikasikan ulang tanpa persetujuan lisensi eksplisit.
  - **Living References:** Referensi visual halaman kitab hasil pindai dengan `passage_pages` (multi-halaman) dan `page_anchors` (koordinat `[0, 1]` terikat composite FK).
- **Tech Stack & Deployment:**
  - **Frontend:** Next.js 15 + TypeScript + Tailwind CSS -> target **Vercel** (`output: "standalone"` kondisional `DOCKER_BUILD=1`).
  - **Backend:** Python 3.12+ + FastAPI + SQLAlchemy 2 + Alembic + Pydantic + official `mcp` Python SDK -> host terpisah.
  - **Database:** Managed PostgreSQL 16+ dengan `pgvector` (kolom embedding ditunda sampai evaluasi model embedding).
  - **Primary LLM (Sprint selanjutnya):** Gemini API.

---

## 2. Progres Per Tahap

- **Sprint 1 — Platform Foundation (Selesai):** Monorepo, FastAPI core (config, structured logging, `X-Request-ID`, error envelope, CORS aman), `/health` & `/health/db`, Alembic `20261220_0001` (`pgvector`, `system_metadata`, `audit_events`), Next.js responsive shell, dokumentasi kebijakan awal.
- **Sprint 2 — Knowledge Base Database Foundation (Selesai):** 10 tabel domain (`sources`, `documents`, `books`, `editions`, `volumes`, `chapters`, `pages`, `passages`, `page_anchors`, `passage_relations`), migrasi `20261220_0002` s.d. `20261220_0004`, pemisahan `models/schemas/repositories/services/api`, endpoint sources/books + `X-Admin-API-Key`.
- **Post-Sprint 2 — Live PostgreSQL Audit & Architecture Hardening (Selesai):** Pemisahan strict public API (`SourcePublicRead`/`BookPublicRead`, hanya `approved` + `verified`) vs admin API (`/api/v1/admin/*`), composite FK `chapters`, multi-page `passage_pages` + migrasi backfill aman (`20261220_0005`), dukungan non-book sources (`document_id`, `locator_type`, `locator_value`), kondisional `output: "standalone"` untuk Vercel, dan desain jalur migrasi OIDC/JWT + `UserRole`.
- **Sprint 3 — Knowledge Ingestion & Shamela MCP Connector (Selesai):**
  - **Shamela MCP Backend Adapter (`backend/app/integrations/shamela/`):** Official `mcp` Python SDK (`streamablehttp_client` + `ClientSession`) ke `https://mcp.shamela.ws`, verifikasi live transport **Streamable HTTP** (`protocolVersion: 2025-11-25`, server `shamela v8.1.0`), dynamic tool discovery (`shamela_find`, `shamela_find_scoped`, `shamela_open`, `shamela_open_many`), timeout/retry/429 rate-limit, graceful fallback, normalisasi teks Arab + footnotes + provenance tanpa fabrikasi metadata.
  - **Ingestion Staging (`20261220_0006`):** Tabel `ingestion_staging_records` terpisah total dari KB publik, status `pending`/`processing`/`approved`/`rejected`, deduplikasi `dedup_key` & retry aman, 5 gerbang verifikasi non-interchangeable (`source_metadata_verified`, `text_transcription_verified`, `translation_verified`, `scholarly_attribution_verified`, `license_status='approved'`), dan `metadata_only` untuk sumber berhak cipta terbatas.
  - **Controlled Importer (`importer_service.py`):** Impor transaksional hanya untuk record `approved` & `license_status='approved'` (`metadata_only=False`), mendukung kitab multi-halaman (`passage_pages`) dan dokumen non-kitab (`document_id`/locator), mencegah duplikasi impor, dan mencatat `AuditEvent`.
  - **Admin Ingestion API (`/api/v1/admin/ingestion/*`):** Seluruh endpoint Shamela MCP, staging, validation, approval/rejection, dan import diproteksi `X-Admin-API-Key`.
- **Sprint 4 — Living References Viewer (Selesai):**
  - **Reusing Existing Schema:** Menggunakan 14 tabel terverifikasi dari `20261220_0006` (`passage_pages`, `page_anchors`, `pages`, `passages`, `books`, `editions`, `volumes`, `sources`, `documents`) tanpa migrasi atau tabel duplikat.
  - **Storage Abstraction (`backend/app/storage/`):** `SignedUrlStorageProvider` (HMAC-SHA256 signed URLs dengan TTL untuk object storage, tidak pernah mengekspos path lokal atau credential bucket) + gerbang lisensi ketat (`resolve_public_page_asset`).
  - **Read-Only Living References API:** `GET /api/v1/references/{passage_id}`, `/pages`, `/context`, dan `/pages/{page_id}` dengan schema publik ketat, filtering `approved` + `verified` saja, dan 5 indikator verifikasi terpisah.
  - **Frontend Viewer (`/references/[passageId]`):** Desain modern perpustakaan Islam (kertas hangat, tipografi Arab RTL `dir="rtl" lang="ar"`), desktop 2-panel terkoordinasi (Scan + zoom/pan/highlight overlay di kiri; Digital Text + context + toggle terjemahan + Bibliographic Details di kanan), mobile 3-tab (`Scan` | `Digital Text` | `Details`), sinkronisasi highlight dua arah, navigasi multi-halaman, dan handling jujur saat scan/anchor belum tersedia.
  - **Dokumentasi:** Menambahkan `docs/living-references.md` dan memperbarui seluruh dokumentasi arsitektur, database, API, dan progress summary.
- **Sprint 5 Checkpoint 2 — Retrieval Foundation (Selesai — Live PostgreSQL 16 Verified):**
  - **Shared Arabic & Indonesian Normalization (`backend/app/retrieval/normalization.py`):** Memisahkan `normalize_arabic_exact()` (hanya hapus harakat/tatweel; menjaga `ة/ه`, `ى/ي`, dan hamza) dari `normalize_arabic_search_text()` (normalisasi luas dengan `fold_taa_marbuta=False` secara default agar tidak mencampur istilah fiqh). `integrations/shamela/adapter.py` kini me-reuse modul yang sama (zero duplication).
  - **Query Processor (`backend/app/retrieval/query_processor.py`):** Deteksi bahasa (`ar`/`id`/`mixed`), deteksi *exact phrase* dalam tanda kutip, dan pemisahan query exact vs normalized.
  - **Granular Verification Gates Preservation (`20261222_0007`):** Audit menemukan `importer_service.py` sebelumnya melipat `text_transcription_verified` dan `scholarly_attribution_verified` ke satu kolom `passages.verification_status`. Kini keduanya disimpan sebagai kolom boolean independen di `passages`, di-backfill aman dari data lama, dan dibaca langsung oleh `ReferenceService`.
  - **Shared Public Eligibility (`backend/app/retrieval/eligibility.py`):** Single source of truth yang juga memperbaiki bug halus di `ReferenceRepository.get_public_passage_bundle()` dimana `edition.document_id` sebelumnya di-load setelah pengecekan `license_status`.
  - **PostgreSQL FTS Lexical Baseline (`backend/app/retrieval/lexical.py`):** Menggunakan `regconfig` eksplisit (`simple`, `arabic`, `indonesian`) + 4 indeks GIN pada PostgreSQL 16. Terbukti live menolak *exact phrase* `'حكمه عظيمة'` terhadap `'حكمة عظيمة'`, mencocokkan terjemahan Indonesia terverifikasi saja, menghormati filter default Syafi'i & cross-madhhab, dan mengembalikan list kosong secara jujur saat tidak ada bukti. Tidak ada tabel/dimensi embedding dibuat sebelum Checkpoint 3.
- **Sprint 5 Batch A — Semantic Retrieval + Hybrid Ranking (Checkpoints 3 & 4 Selesai — Live PostgreSQL 16 + Gemini Embedding 2 Verified):**
  - **Evaluasi & Pemilihan Model Embedding (`docs/retrieval-engine.md`):** Evaluasi live dilakukan pada `models/gemini-embedding-2` (8192 token) vs `models/gemini-embedding-001` (2048 token) pada 3072/1536/768 dimensi. Dipilih **`models/gemini-embedding-2` @ 1536 dimensi (L2-normalized MRL)** karena margin cross-lingual tertinggi (`ID->AR` mean +0.1928, `AR->ID` mean +0.2214), konteks 8192 token, kompatibel langsung dengan `pgvector` HNSW `vector(1536)` (`<= 2000`), dan nol dependency ML berat (memakai `httpx` REST).
  - **Skema & Migrasi (`20261222_0008`):** Tabel `passage_embeddings` (`vector(1536)` + HNSW `vector_cosine_ops` pada PostgreSQL, JSON fallback di SQLite) dengan `UNIQUE (passage_id, model_name, model_version)` dan `content_hash` untuk mencegah pencampuran model yang tidak kompatibel.
  - **Embedding Pipeline & `pgvector` Semantic Retriever (`embeddings.py`, `semantic.py`):** Hanya meng-embed teks Arab + terjemahan Indonesia yang sudah `verified`; memfilter ketat berdasarkan `(model_name, model_version, dimensions)`, `apply_public_passage_eligibility()`, dan mazhab; fallback aman jika provider gagal.
  - **Hybrid RRF + Explainable Reranker (`hybrid.py`):** Reciprocal Rank Fusion (`k=60`), deduplikasi, reranker multi-sinyal terkalibrasi (exact phrase, dual method, verified translation, madhhab alignment, bibliographic completeness), pengayaan konteks (`previous_passage_id`, `next_passage_id`, multi-page `passage_pages`, `living_reference_path`), serta klasifikasi `sufficient` / `low_confidence` / `insufficient_evidence`.
- **Sprint 5 Batch B — Retrieval API, Search UI, Living References Integration & Provisional Evaluation (Checkpoints 5 & 6 Selesai — Live PostgreSQL 16 Verified):**
  - **Public Retrieval API (`backend/app/api/v1/retrieval.py`, `backend/app/schemas/retrieval.py`):** Menambahkan `POST /api/v1/retrieval/search` dengan schema publik ketat (tanpa kebocoran catatan admin, URI internal, staging, atau terjemahan belum terverifikasi), default mazhab Syafi'i + opsi cross-madhhab, pagination `limit`/`offset`, 5 flag `VerificationBreakdown` terpisah, provenance bibliografis lengkap, tautan `living_reference_path`, serta pesan abstention jujur terlokalisasi (`ID`/`AR`) saat `insufficient_evidence`.
  - **Frontend Evidence Search UI (`frontend/src/app/search/page.tsx`, `SearchPanel.tsx`, `EvidenceResultCard.tsx`, `lib/retrieval.ts`):** Antarmuka pencarian bukti ber-RTL Arab (`.font-arabic`) & Indonesia, pemilih mazhab (default Syafi'i + All Madhhabs), pemilih bahasa (`Auto`/`Indonesian`/`Arabic`), kartu hasil dengan 5 lencana verifikasi terpisah, atribusi metode/skor retrieval, penanganan status `low_confidence` & abstention jujur, serta tautan langsung ke `/references/[passageId]`.
  - **Evaluation Framework (`backend/app/retrieval/evaluation.py`):** Mengimplementasikan metrik IR (`Recall@5`, `Recall@10`, `Precision@5`, `MRR@10`, `nDCG@10`, `abstention_accuracy`, dan latensi per tahap) bersama suite evaluasi **PROVISIONAL SYNTHETIC** 10 kategori (9 answerable, 1 abstention) yang terverifikasi live di PostgreSQL 16 + `pgvector`.
- **Sprint 6 — Knowledge Ingestion & Reviewer Platform (Selesai — Live PostgreSQL 16 Verified):**
  - **Reviewer Correction Workflow (`20261222_0009`):** Menambahkan `StagingStatus.CORRECTION_REQUESTED` (`correction_requested`) pada `CHECK` constraint `staging_status` serta kolom `correction_notes` pada `ingestion_staging_records` (reversibel di PostgreSQL & SQLite).
  - **Immutability & Audit Trail (`curation_service.py`, `schemas/ingestion.py`, `api/v1/ingestion.py`):** `StagingValidationUpdate` menerapkan `extra="forbid"` (menolak mutasi `original_arabic_text` dengan HTTP 422) ditambah *defense-in-depth* di service; menambahkan `GET /api/v1/admin/ingestion/staging/{record_id}/audit` untuk riwayat kronologis `AuditEvent` staging dan passage hasil impor.
  - **Optional Non-Authoritative Telegram Notifier (`backend/app/integrations/notifications/telegram.py`):** Notifikasi reviewer *fire-and-forget* yang nonaktif secara default kecuali `TELEGRAM_BOT_TOKEN` & `TELEGRAM_CHAT_ID` disetel; tidak pernah menjadi *source of truth* status review dan tidak pernah menggagalkan keputusan kurasi.
  - **Idempotent Synthetic Demo Seeder (`backend/app/scripts/seed_synthetic_demo.py`):** Membuat data contoh bertanda eksplisit `SYNTHETIC-DEMO` (2 verified public passages + 3 staging queue items) secara idempoten tanpa mengklaim kutipan kitab nyata.
  - **Frontend Reviewer Dashboard (`/admin/review`):** `ReviewerDashboard.tsx`, `ReviewDetailPanel.tsx`, dan `lib/adminReview.ts` menyediakan gerbang *in-memory* `X-Admin-API-Key` (tanpa hardcoded key atau `NEXT_PUBLIC_*` secret), pencarian & staging Shamela MCP, antrean review terfilter, tampilan Arab RTL immutable, 5 gerbang verifikasi independen, tombol Approve / Request Correction / Reject, Controlled Import, timeline Audit History, serta tautan langsung ke `/references/{imported_passage_id}`.
- **Sprint 7 — Grounded AI Answer Engine (Selesai — Live PostgreSQL 16 Verified):**
  - **Policy & Safety Guardrails (`backend/app/answers/policy.py`):** Detektor topik *high-stakes* (talak/perceraian/khulu, waris/faraid, hak asuh, hudud/qisas, medis/krisis -> `requires_scholar_escalation=True`), sanitasi *prompt-injection* dengan batas XML `<verified_source>` / `<user_question>`, detektor *ikhtilaf* lintas mazhab, serta disclaimer non-mufti terlokalisasi (`ID`/`AR`).
  - **Gemini Structured Client & Citation Integrity Guard (`gemini_client.py`, `verifier.py`, `service.py`):** `GeminiAnswerProvider` (`httpx`, default `gemini-2.5-flash`) + **Strict Retrieval-First** (abstention langsung tanpa memanggil Gemini jika bukti kosong/tidak cukup). `verifier.py` memvalidasi setiap `cited_passage_id` terhadap passage eligible hasil retrieval, membuang ID fabrikasi, menandai klaim tanpa bukti (`verified=false`), menghitung `citation_coverage`, dan membangun kartu sitasi 100% dari database (`original_arabic_text` eksak, terjemahan Indonesia terverifikasi saja, provenance bibliografis, `living_reference_path`).
  - **Public Answer API (`POST /api/v1/answers/ask`):** Schema `AnswerAskRequest` / `AnswerAskResponse` terverifikasi 100% selaras dengan `frontend/src/lib/answers.ts`.
  - **Frontend Q&A UI (`/ask`):** `AskPanel.tsx` & `AnswerCard.tsx` dengan riwayat percakapan sesi, input Arab RTL/Indonesia, pemilih mazhab (default Syafi'i + All Madhhabs), banner eskalasi ulama & *ikhtilaf*, kartu sitasi Arab RTL expandable dengan tautan langsung ke `/references/[passageId]`, serta status abstention jujur.
- **Sprint 8 — Production Readiness & Deployment (Selesai — Final Validation Verified):**
  - **OIDC/JWT Bearer RBAC (`backend/app/core/security.py`, `config.py`):** Autentikasi `Authorization: Bearer <token>` via `PyJWT` (`HS256` atau `RS256` JWKS) dengan pemetaan `UserRole` (`admin`, `curator`, `scholar_reviewer`, `public_user`) dan `require_roles(*roles)`. `X-Admin-API-Key` dibatasi sebagai fallback dev saja (`ALLOW_STATIC_ADMIN_KEY=True` ditolak otomatis saat `APP_ENV="production"`).
  - **Cloudflare R2 SigV4 Presigned URLs (`backend/app/storage/r2_provider.py`, `providers.py`):** Generator presigned GET URL AWS SigV4 murni Python (nol dependency `boto3`), menghormati `ASSET_URL_TTL_SECONDS`, tidak pernah membocorkan `R2_SECRET_ACCESS_KEY`, dan tetap berada di balik gerbang lisensi & verifikasi ketat.
  - **Production Hardening & Monitoring (`core/middleware.py`, `core/metrics.py`, `db/session.py`, `api/v1/admin.py`):** Sliding-window rate limiter (`429` + `Retry-After`), request timeout guard (`504`), security headers (`X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy`, `Permissions-Policy`), PostgreSQL `DB_SSL_MODE` & `DB_POOL_RECYCLE`, serta `MetricsRegistry` di `GET /api/v1/admin/metrics` (dilindungi RBAC `admin`).
  - **Vercel Production Config & Reviewer JWT Mode (`frontend/vercel.json`, `adminReview.ts`, `ReviewerDashboard.tsx`, `frontend/.env.example`):** Konfigurasi Vercel native tanpa Docker dengan security headers, serta autentikasi *in-memory* Bearer JWT (default) atau Dev Fallback API Key di `/admin/review` tanpa secret di `NEXT_PUBLIC_*`.
  - **Dokumentasi Operasional:** Menambahkan `docs/deployment-guide.md`, `docs/operations-runbook.md`, memperbarui `.env.example`, `docs/api-endpoints.md`, dan `docs/architecture.md`.
- **Public Beta Gap Closure & Live E2E Verification (Selesai — Zero-Mock Live Verified):**
  - **Backend Gaps Closed:** Menambahkan `POST /api/v1/admin/ingestion/shamela/open`, `POST /api/v1/admin/ingestion/embeddings/sync`, `GET /api/v1/admin/stats` (RBAC), dan Blueprint `render.yaml` (bebas secret, `ALLOW_STATIC_ADMIN_KEY=false`, `DB_SSL_MODE=require`).
  - **Frontend Gaps Closed:** Menambahkan Admin Operations Dashboard (`/admin`), Public Beta Privacy Policy (`/privacy`), dan Terms & Scholarly Disclaimer (`/terms`) terhubung di `Header.tsx` & `Footer.tsx`.
  - **4 Bug Produksi Nyata Ditemukan & Diperbaiki Saat Live E2E (#40 -> #41, #44):** (1) Memindahkan `GEMINI_API_KEY` dari URL query param ke header `x-goog-api-key` (menutup kebocoran log `httpx`), (2) mengganti model deprecated `gemini-2.5-flash` -> `gemini-3.5-flash`, (3) menaikkan `semantic_min_similarity` `0.35 -> 0.55` agar kueri out-of-corpus melakukan abstention sebelum memanggil LLM, dan (4) menaikkan `GEMINI_ANSWER_TIMEOUT_SEC` ke `45.0s`.
  - **Live E2E Tanpa Mock (#43):** Akuisisi nyata Shamela MCP (*المنهاج القويم شرح المقدمة الحضرمية*, `book_id=9973`, `page_id=33`, 981 karakter Arab) -> isolasi staging -> 5-gate review & controlled import -> `models/gemini-embedding-2` live (`866.99ms`) -> retrieval lintas bahasa ID->AR (`cosine=0.635239`) -> jawaban grounded live `gemini-3.5-flash` (`citation_coverage=1.0`, Arab verbatim, `27.51s`), abstention out-of-corpus (`0` panggilan LLM, `613.14ms`), eskalasi *high-stakes*, dan pertahanan *prompt-injection* (`0` sumber fabrikasi).

---

## 3. Migrasi Alembic (`backend/alembic/versions/`)

| Revision ID | Revises | Deskripsi |
| :--- | :--- | :--- |
| `20261220_0001` | *(base)* | Ekstensi `pgvector`, `system_metadata`, `audit_events` |
| `20261220_0002` | `20261220_0001` | `sources`, `documents` |
| `20261220_0003` | `20261220_0002` | `books`, `editions`, `volumes`, `chapters` |
| `20261220_0004` | `20261220_0003` | `pages`, `passages`, `page_anchors`, `passage_relations` |
| `20261220_0005` | `20261220_0004` | Hardening: `chapters` composite FK, `passage_pages` + backfill aman, non-book locators, `page_anchors` composite FK |
| `20261220_0006` | `20261220_0005` | `ingestion_staging_records` (staging, lisensi, kurasi, deduplikasi, provenance) |
| `20261222_0007` | `20261220_0006` | Granular `passages` verification gates (`text_transcription_verified`, `scholarly_attribution_verified`) + 4 indeks GIN PostgreSQL FTS (`simple`, `arabic`, `indonesian`) |
| `20261222_0008` | `20261222_0007` | `passage_embeddings` (`pgvector` `vector(1536)` + HNSW `vector_cosine_ops` + isolasi `model_name`/`model_version`) |
| `20261222_0009` | `20261222_0008` | Reviewer correction workflow: kolom `correction_notes` + status `correction_requested` pada `ingestion_staging_records` |

---

## 4. Ringkasan Endpoint API Aktual (`/api/v1`)

- **Publik (Health):** `GET /health`, `GET /health/db`, `GET /api/v1/health`, `GET /api/v1/health/db`
- **Publik (Approved & Verified Only, Public-Safe Schemas):**
  - `GET /api/v1/sources`, `GET /api/v1/sources/{id}`, `GET /api/v1/books`, `GET /api/v1/books/{id}`
  - `GET /api/v1/references/{passage_id}`, `GET /api/v1/references/{passage_id}/pages`, `GET /api/v1/references/{passage_id}/context`, `GET /api/v1/references/pages/{page_id}`
  - `POST /api/v1/retrieval/search`
  - `POST /api/v1/answers/ask`
- **Admin Registry & Metrics (Bearer JWT RBAC / Dev `X-Admin-API-Key`):** `GET /api/v1/admin/stats`, `GET /api/v1/admin/metrics`, `GET /api/v1/admin/sources`, `GET /api/v1/admin/sources/{id}`, `POST /api/v1/sources`, `PATCH /api/v1/sources/{id}`, `GET /api/v1/admin/books`, `GET /api/v1/admin/books/{id}`, `POST /api/v1/books`
- **Admin Ingestion & Shamela MCP (Bearer JWT RBAC / Dev `X-Admin-API-Key`):**
  - `GET /api/v1/admin/ingestion/shamela/status`
  - `GET /api/v1/admin/ingestion/shamela/tools`
  - `POST /api/v1/admin/ingestion/shamela/search`
  - `POST /api/v1/admin/ingestion/shamela/open`
  - `POST /api/v1/admin/ingestion/embeddings/sync`
  - `GET /api/v1/admin/ingestion/staging` & `POST /api/v1/admin/ingestion/staging`
  - `GET /api/v1/admin/ingestion/staging/{id}`
  - `PATCH /api/v1/admin/ingestion/staging/{id}/validation`
  - `POST /api/v1/admin/ingestion/staging/{id}/decision`
  - `POST /api/v1/admin/ingestion/staging/{id}/import`
  - `GET /api/v1/admin/ingestion/staging/{id}/audit`

---

## 5. Hasil Pengujian Terkini

| Pengujian | Status | Detail |
| :--- | :--- | :--- |
| Live Shamela MCP (`https://mcp.shamela.ws`) | **Verified (Live)** | Streamable HTTP `2025-11-25`, `shamela 8.1.0`, 4 tools discovered, live search returned 19 results, staged & deduplicated (19 duplicates handled on retry) |
| Zero-Mock Live E2E (Shamela MCP + PG16 + `pgvector` + Gemini Embedding 2 + `gemini-3.5-flash`) | **Verified (Live)** | Shamela `shamela_find` (19 records, *المنهاج القويم*, `book_id=9973`, `page_id=33`) + `shamela_open` -> staging isolation -> controlled import -> `POST /embeddings/sync` (`866.99ms`) -> ID->AR semantic retrieval (`cosine=0.635239`) -> live `gemini-3.5-flash` grounded Q&A (`citation_coverage=1.0`, Arab verbatim, `27.51s`), out-of-corpus abstention (`613.14ms`, `0` LLM calls), high-stakes escalation, prompt-injection defense (`0` fabricated sources), JWT `/admin/stats` & `/admin/metrics` |
| Live PostgreSQL 16.16 + `pgvector` v1.0.0 (`0001 -> 0009`, `pg_dump`/`pg_restore`, Concurrent Load Test & Rate Limiter) | **Verified (Live)** | `alembic upgrade head` (`0001 -> 0009`) lulus. Backup & restore nyata (`pg_dump -Fc -> pg_restore` ke DB baru `kyai_restored`) lulus 100% utuh (`alembic_version=20261222_0009`, 8 passages, 3 staging records, 8 `pgvector(1536)` embeddings). Concurrent smoke/load test (20 request konkuren): **20/20 HTTP 200** (`wall=873.05ms`, `p50=397.08ms`, `p95=740.30ms`). Burst rate limiter mengembalikan `HTTP 429` + `Retry-After: 60` |
| Backend unit & API suite (`pytest`) | **Verified (SQLite)** | **63/63 passed** (`3.95s`), `ruff check app tests alembic` 0 errors |
| Frontend (`vitest`, `tsc`, Vercel native `next build`) | **Verified** | **6 files / 21/21 tests passed**, `tsc --noEmit` 0 errors, Vercel native `next build` pass (**10/10 pages**: `/`, `/admin`, `/admin/review`, `/ask`, `/privacy`, `/references/[passageId]`, `/search`, `/terms`), `frontend/vercel.json` headers terverifikasi |
| Audit Keamanan & Secrets | **Verified (Clean)** | 0 hardcoded secrets di `backend/` & `frontend/`, 0 secret di `NEXT_PUBLIC_*`, `render.yaml` & `.env.example` placeholder-only, kebocoran log `httpx` `GEMINI_API_KEY` ditutup (`x-goog-api-key` header) |
| Live Cloud Cutover (Gate D: Neon, Render, Vercel, R2, OIDC) & Curated Corpus (Gate E) | **Blocked (Owner Action)** | Belum live di cloud; menunggu kredensial & provisioning pemilik proyek (`docs/LIVE_DEPLOYMENT_CHECKLIST.md`) serta kurasi korpus nyata (`docs/SHAMELA_INGESTION_GUIDE.md`) |

---

## 6. Problem, Risiko & Keterbatasan Saat Ini (Update Sprint 5 Checkpoint 2)

### Sudah Diselesaikan di Checkpoint 2
- ~~**Indeks Pencarian FTS belum ada**~~ -> 4 indeks GIN PostgreSQL (`simple`, `arabic`, `indonesian`) aktif lewat migrasi `20261222_0007`.
- ~~**Risiko Over-Normalisasi Bahasa Arab (`ة -> ه`)**~~ -> Dipisahkan antara `normalize_arabic_exact()` dan `normalize_arabic_search_text(fold_taa_marbuta=False)`.
- ~~**Granularitas `scholarly_attribution_verified` hilang setelah import**~~ -> Dipertahankan sebagai kolom boolean independen pada tabel `passages` dan dibaca langsung oleh `ReferenceService` & `eligibility.py`.
- ~~**Bug pengecekan lisensi `edition.document_id` di `ReferenceRepository`**~~ -> Diperbaiki dan diuji pada SQLite maupun PostgreSQL 16.
- ~~**Bug SQLAlchemy `to_tsvector(character varying, text)` di PostgreSQL 16**~~ -> Ditemukan oleh integration test live PostgreSQL 16 dan diperbaiki dengan explicit `::regconfig` (`literal_column`).

### Sudah Diselesaikan di Batch A (Checkpoints 3 & 4)
- ~~**Belum ada tabel/kolom embedding `pgvector`**~~ -> Tabel `passage_embeddings` (`vector(1536)` + HNSW cosine index + isolasi versi model) aktif via `20261222_0008`.
- ~~**Bug SQLAlchemy `TypeDecorator` `.cosine_distance` di PostgreSQL 16**~~ -> Ditemukan oleh live PG16 test dan diperbaiki menggunakan operator `pgvector` eksplisit `.op("<=>", return_type=Float)(bindparam(..., type_=Vector(dim)))`.

### Masih Terbuka
1. **Database Lokal Kosong (0 Verified Public Passages):** Belum ada data kitab/fatwa nyata terkurasi di database lokal. Seluruh pengujian Sprint 5 (termasuk metrik 10 kategori pada `backend/app/retrieval/evaluation.py`) memakai *synthetic fixtures* saja; evaluasi kualitas retrieval riil (`Recall@k`, `MRR`, `nDCG`) tetap menunggu korpus kurasi nyata.
2. **Model Embedding Open-Weight Self-Hosted Belum Di-benchmark Live:** `BAAI/bge-m3` dan `intfloat/multilingual-e5-large` tidak di-install untuk menghindari dependency PyTorch/berat; dibanding secara arsitektural, sementara evaluasi live dilakukan pada `models/gemini-embedding-2` vs `models/gemini-embedding-001`.
3. **Latensi API Eksternal Embedding (~440–500 ms/query):** Panggilan REST `embedContent` berkontribusi ~500 ms pada total latency hybrid search (`lexical_ms: 5.6ms`, `fusion_rerank_ms: 10.0ms`). Query embedding caching atau batching bisa dipertimbangkan di tahap optimasi.
4. **Paritas CI SQLite vs PostgreSQL:** Suite `pytest` standar masih berjalan di SQLite; integrasi PostgreSQL 16 + `pgvector` dijalankan lewat skrip Podman terpisah.
5. **Live Cloud Cutover & Kredensial Pemilik Proyek:** Provisioning & deployment aktual ke **Vercel**, **Managed PostgreSQL 16** (TLS/PgBouncer), **Cloudflare R2** bucket privat, dan **OIDC/JWT Identity Provider** memerlukan akun serta kredensial produksi dari pemilik proyek (panduan lengkap tersedia di `docs/deployment-guide.md` dan `docs/operations-runbook.md`).

---

## 7. Sisa Backlog & Tindakan Manual Pemilik Proyek

- **Tindakan Manual Pemilik Proyek Sebelum Go-Live (lihat `docs/deployment-guide.md` & `docs/operations-runbook.md`):**
  1. Provisioning & cutover live **Vercel**, **Managed PostgreSQL 16 + `pgvector`**, **Cloudflare R2**, dan **OIDC/JWT IdP** (`ALLOW_STATIC_ADMIN_KEY=false`).
  2. Kurasi & impor korpus kitab/fatwa nyata berlisensi (saat ini database lokal masih memiliki **0 real curated kitab passages**, baru memakai *synthetic fixtures*) melalui `/admin/review`.
  3. Jalankan ulang evaluasi retrieval (`backend/app/retrieval/evaluation.py`) terhadap dataset evaluasi fiqh nyata setelah korpus terkurasi tersedia.
- **Low-priority DB polish:** Hapus 3 duplicate unique index (`ix_*` vs `uq_*`), migrasi `JSON -> JSONB`, `NUMERIC(6,5)`/epsilon pada `page_anchors`, trigger `updated_at`, dan CI job PostgreSQL.
- **Out of scope:** Otomatis fatwa dan OCR otomatis tanpa verifikasi manusia.

---

## 8. Indeks Laporan Public Beta (`docs/`)

1. [FINAL_AUDIT_REPORT.md](FINAL_AUDIT_REPORT.md) — Audit jujur Sprints 1–8 & Public Beta
2. [SWARM_EXECUTION_REPORT.md](SWARM_EXECUTION_REPORT.md) — Peran swarm, timeline, & 4 bug produksi yang tertangkap via live E2E
3. [IMPLEMENTATION_STATUS.md](IMPLEMENTATION_STATUS.md) — Inventaris artefak backend, frontend, DB, storage, & deployment
4. [SHAMELA_INGESTION_GUIDE.md](SHAMELA_INGESTION_GUIDE.md) — Panduan akuisisi, verifikasi 5 gerbang, impor terkontrol, & `embeddings/sync`
5. [LIVE_DEPLOYMENT_CHECKLIST.md](LIVE_DEPLOYMENT_CHECKLIST.md) — Checklist deployment Neon, Render, Vercel, Cloudflare R2, & OIDC IdP
6. [ENVIRONMENT_VARIABLES_TEMPLATE.md](ENVIRONMENT_VARIABLES_TEMPLATE.md) — Referensi lengkap variabel lingkungan backend & frontend
7. [SECURITY_AUDIT_REPORT.md](SECURITY_AUDIT_REPORT.md) — Audit keamanan RBAC, rate limit, prompt injection, & perbaikan kebocoran log `httpx`
8. [TEST_REPORT.md](TEST_REPORT.md) — Hasil regresi lokal, migrasi PG16, `pg_dump`/`pg_restore`, & uji beban konkuren
9. [LIVE_TEST_REPORT.md](LIVE_TEST_REPORT.md) — Hasil uji E2E live tanpa mock (Shamela MCP, Gemini Embedding 2, `gemini-3.5-flash`)
10. [PUBLIC_BETA_READINESS_REPORT.md](PUBLIC_BETA_READINESS_REPORT.md) — Evaluasi Gate A–E (Gate D & E menunggu tindakan pemilik proyek)
11. [KNOWN_LIMITATIONS.md](KNOWN_LIMITATIONS.md) — Keterbatasan terbuka & fitur yang ditunda secara sadar
12. [ROLLBACK_AND_RECOVERY.md](ROLLBACK_AND_RECOVERY.md) — Prosedur backup/restore, rollback Alembic/Render/Vercel, & rotasi secret
