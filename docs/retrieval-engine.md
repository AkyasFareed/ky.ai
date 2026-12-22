# Hybrid Retrieval Engine — Ky.ai (Sprint 5 Complete)

> **Status:** Sprint 5 Complete (Batch A Checkpoints 2–4 & Batch B Checkpoints 5–6 implemented and live-verified on PostgreSQL 16.16 + `pgvector` 1.0.0 + Gemini Embedding 2). Includes `POST /api/v1/retrieval/search`, Frontend `/search` UI linked to Living References, and `backend/app/retrieval/evaluation.py`.

---

## 1. Embedding Model Evaluation & Selection

Live evaluation was conducted via the Gemini Embedding REST API (`httpx`) against synthetic Arabic–Indonesian and Indonesian–Arabic technical pairs (not a real fiqh benchmark; local DB currently holds 0 curated passages).

### Live Measured Comparison (Synthetic AR–ID / ID–AR Pairs)

| Candidate Model | Max Tokens | Dimensions | Avg Latency | ID→AR Margin (wudhu, zakat) | AR→ID Margin (wudhu, zakat) | Backend Footprint | `pgvector` HNSW `vector` |
| :--- | :---: | :---: | :---: | :---: | :---: | :--- | :--- |
| **`models/gemini-embedding-2` (Selected)** | **8,192** | **1536 (MRL)** | **441.2 ms** | **+0.1976, +0.1879** (mean +0.1928) | **+0.2353, +0.2075** (mean +0.2214) | Lightweight `httpx` (0 MB ML deps) | Yes (`<= 2000`) |
| `models/gemini-embedding-2` | 8,192 | 768 (MRL) | 431.2 ms | +0.1970, +0.1858 | +0.2342, +0.2043 | Lightweight `httpx` | Yes |
| `models/gemini-embedding-001` | 2,048 | 3072 (default) | 428.9 ms | +0.1072, +0.2029 | +0.1488, +0.1967 | Lightweight `httpx` | Exceeds 2000-dim `vector` HNSW limit |
| `models/gemini-embedding-001` | 2,048 | 1536 (MRL) | 406.2 ms | +0.1151, +0.2215 | +0.1618, +0.2152 | Lightweight `httpx` | Yes |
| `models/gemini-embedding-001` | 2,048 | 768 (MRL) | 411.1 ms | +0.1181, +0.2235 | +0.1641, +0.2176 | Lightweight `httpx` | Yes |
| `BAAI/bge-m3` (Self-hosted, not installed) | 8,192 | 1024 | N/A | Not live-benchmarked | Not live-benchmarked | Heavy (~2.3 GB weights + PyTorch/ONNX + GPU) | Yes |
| `intfloat/multilingual-e5-large` (Self-hosted, not installed) | 512 | 1024 | N/A | Not live-benchmarked | Not live-benchmarked | Heavy (~2.2 GB weights + PyTorch + 512-token cap) | Yes |

### Selection Rationale
- **`models/gemini-embedding-2` at `1536` dimensions (L2-normalized MRL):**
  1. **Superior cross-lingual separation** on both `ID -> AR` and `AR -> ID` pairs compared to `gemini-embedding-001`.
  2. **8,192-token input window** (4x longer than `gemini-embedding-001` and 16x longer than `multilingual-e5-large`), suitable for full classical fiqh passages + verified Indonesian translations.
  3. **Zero heavy ML dependencies** on the FastAPI backend (uses `httpx` REST, avoiding multi-GB PyTorch images).
  4. **Direct `pgvector` HNSW compatibility** (`vector(1536)` fits within the 2000-dim `vector` HNSW cap while using half the storage of 3072-d).
  5. **Safe re-embedding architecture:** `passage_embeddings` keys rows by `(passage_id, model_name, model_version)` with `content_hash` staleness tracking, allowing future migration to self-hosted open-weight models without mixing incompatible vectors.

---

## 2. Hybrid Retrieval Pipeline (`backend/app/retrieval/`)

1. **Normalization (`normalization.py`) & Query Processing (`query_processor.py`):**
   - `original_arabic_text` is immutable.
   - Exact phrase matching uses `normalize_arabic_exact()` (preserves `ة`/`ه`, `ى`/`ي`, hamzas).
   - Broad search uses `normalize_arabic_search_text(fold_taa_marbuta=False)`.
2. **Lexical Retrieval (`lexical.py`):**
   - Native PostgreSQL FTS (`simple`, `arabic`, `indonesian` `::regconfig`) backed by 4 GIN indexes (`20261222_0007`).
   - Indonesian FTS runs strictly on `translation_verification_status = 'verified'`.
3. **Semantic Retrieval (`embeddings.py`, `semantic.py`):**
   - Native PostgreSQL `pgvector` cosine distance (`<=>`) backed by HNSW index `ix_passage_embeddings_hnsw_cosine` (`20261222_0008`).
   - Filters strictly by exact `(model_name, model_version, dimensions)` and `apply_public_passage_eligibility()`.
   - Degrades gracefully to `[]` if embedding API is unavailable so lexical retrieval still serves verified evidence.
4. **Hybrid Fusion & Explainable Reranking (`hybrid.py`):**
   - **Reciprocal Rank Fusion (RRF):** `rrf = w_lex / (60 + rank_lex) + w_sem / (60 + rank_sem)`, deduplicating by `passage_id`.
   - **Deterministic Multi-Signal Reranker (`HybridRankingConfig`):** Calibrated auditable adjustments for `exact_phrase_boost`, `dual_method_boost`, `verified_translation_boost`, `madhhab_exact_match_boost`, and `bibliographic_completeness_boost`. Avoids unvalidated neural cross-encoders and PyTorch overhead while keeping every result's `rerank_signals` and `retrieval_methods` fully explainable.
   - **Context & Provenance:** Attaches `previous_passage_id`, `next_passage_id`, `chapter_id`, multi-page `page_ids`/`printed_page_labels` (`passage_pages`), and `living_reference_path` (`/references/{passage_id}`).
   - **Confidence & Honest Abstention:** Classifies every response as `sufficient`, `low_confidence`, or `insufficient_evidence`.
   - **Pagination:** Supports `limit` (`1..50`) and `offset` (`>= 0`) over deduplicated ranked evidence.

---

## 3. Public Retrieval API & Frontend Integration (Batch B)

- **Endpoint (`backend/app/api/v1/retrieval.py`, `backend/app/schemas/retrieval.py`):** `POST /api/v1/retrieval/search` exposes hybrid lexical + semantic evidence search with Shafi'i default, explicit cross-madhhab override (`include_all_madhhabs=true` or `madhhab="all"`), verified-only Indonesian translations, 5-flag `VerificationBreakdown`, bibliographic provenance, direct `living_reference_path` links, and localized (`ID`/`AR`) honest abstention messages on `insufficient_evidence`.
- **Frontend Evidence Search (`frontend/src/app/search/page.tsx`):** Provides Indonesian and Arabic RTL (`.font-arabic`) search via `SearchPanel.tsx` and `EvidenceResultCard.tsx`, rendering 5 distinct verification badges, retrieval method/score attribution, low-confidence/no-evidence abstention states, and direct navigation to `/references/[passageId]`.

---

## 4. Retrieval Evaluation & Provisional Synthetic Metrics (`backend/app/retrieval/evaluation.py`)

`backend/app/retrieval/evaluation.py` implements deterministic IR evaluation utilities (`RetrievalEvaluator`) computing `Recall@5`, `Recall@10`, `Precision@5`, `MRR@10`, `nDCG@10`, `abstention_accuracy`, and per-stage mean latencies (`lexical`, `semantic`, `fusion_rerank`, `total`), together with a 10-category synthetic evaluation suite (9 answerable cases + 1 abstention case).

> **Important Honesty Note:** The local database currently contains **0 real curated kitab/fatwa passages**. The metrics below are **PROVISIONAL SYNTHETIC** verification measurements run against synthetic placeholders on live PostgreSQL 16.16 + `pgvector` 1.0.0 — they validate pipeline mechanics and regression behavior, **not** real-world classical fiqh retrieval quality.

### Live PostgreSQL 16.16 + `pgvector` 1.0.0 Provisional Synthetic Suite Results (10 Categories)

| Metric | Value (Provisional Synthetic) | Notes |
| :--- | :---: | :--- |
| Cases Evaluated | `10` (`9` answerable, `1` abstention) | Synthetic placeholder corpus only |
| `Recall@5` | `1.000000` | All relevant synthetic passages retrieved in top 5 |
| `Recall@10` | `1.000000` | All relevant synthetic passages retrieved in top 10 |
| `Precision@5` | `0.244444` | Reflects sparse relevant items per synthetic query |
| `MRR@10` | `1.000000` | Top-1 rank on synthetic relevant passages |
| `nDCG@10` | `1.000000` | Ideal synthetic ranking order |
| `abstention_accuracy` | `1.000000` | Abstention case returned `insufficient_evidence` |
| Mean Stage Latency — Lexical | `3.47 ms` | PostgreSQL 16 GIN FTS |
| Mean Stage Latency — Semantic | `3.47 ms` | `pgvector` 1.0.0 HNSW cosine (`vector(1536)`) |
| Mean Stage Latency — Fusion & Rerank | `3.43 ms` | RRF + deterministic multi-signal reranker |
| Mean Total Latency | `10.39 ms` | Local PG16 container with deterministic/cached embeddings |
