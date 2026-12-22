# Known Limitations & Open Risks — Ky.ai

This document tracks all honest technical, operational, and domain limitations as of 2026-12-23.

1. **Zero Persistent Real Curated Passages in Production DB:**
   - The live E2E test successfully acquired, reviewed, imported, embedded, and answered against a real classical Shamela passage (*المنهاج القويم شرح المقدمة الحضرمية*, `book_id=9973`, `page_id=33`) in an ephemeral Podman PG16 container, which was cleaned up on exit.
   - Real curated kitab/fatwa passages must be reviewed and imported into the persistent production database by human reviewers before public launch.
2. **Provisional Synthetic IR Benchmark Only:**
   - `backend/app/retrieval/evaluation.py` has been verified on a 10-category **provisional synthetic** suite (`Recall@5=1.0`, `MRR@10=1.0`, `nDCG@10=1.0`). Real-world classical fiqh retrieval metrics await a scholar-curated evaluation dataset.
3. **Live `gemini-3.5-flash` Answer Latency (~27 seconds):**
   - Live grounded JSON generation took `26.91s` during E2E testing. Default `GEMINI_ANSWER_TIMEOUT_SEC` has been raised to `45.0s`. For faster interactive beta UX, operators can switch `GEMINI_ANSWER_MODEL` to `gemini-3.5-flash-lite` via environment variable.
4. **Cloud Infrastructure Not Yet Live-Provisioned:**
   - Neon (Managed PG16 + `pgvector`), Render (`render.yaml`), Vercel (`frontend/vercel.json`), Cloudflare R2 private bucket, and production OIDC IdP (`RS256` JWKS) require project owner accounts and credentials.
5. **Cloudflare R2 & Telegram Notifier Not Live-Tested Against Real Cloud Accounts:**
   - `r2_provider.py` (AWS SigV4 presigned URLs) and `telegram.py` (optional non-authoritative alerts) are unit-tested locally but not yet verified against live Cloudflare R2 or Telegram Bot credentials.
6. **Missing Page Scans for Shamela-Only Imports:**
   - Shamela MCP provides digital Arabic text and bibliographic pointers, not scanned page images. The Living References Viewer (`/references/[passageId]`) handles missing scans honestly until licensed scans are uploaded to R2 and linked via `pages` + `page_anchors`.
7. **Deferred Features & Low-Priority Polish:**
   - Interactive PDF canvas rendering and polygon anchor overlays (current viewer supports normalized rectangular `page_anchors`).
   - Automated OCR pipelines (excluded by design without human verification).
   - Low-priority DB schema polish: removing 3 duplicate unique indexes (`ix_*` vs `uq_*`), `JSON -> JSONB`, `updated_at` DB triggers, and automated PostgreSQL CI job alongside SQLite `pytest`.
