# Public Beta Readiness Report — Ky.ai

> **Assessment Date:** 2026-12-23  
> **Overall Status:** **Software & Live E2E Pipeline READY FOR OWNER CLOUD CUTOVER.** Public Beta is **NOT YET LIVE** because Gate D (cloud provisioning) and Gate E (production curated corpus) require project owner credentials and scholarly curation.

---

## Gate-by-Gate Readiness Evaluation

| Gate | Description | Status | Honest Evidence / Blocking Items |
| :---: | :--- | :---: | :--- |
| **Gate A** | **Core Software, Tests, Build & Security** | **PASSED** | `pytest` 63/63, `ruff` 0, `vitest` 21/21, `tsc` 0, native Vercel `next build` 10/10 pages, zero hardcoded or `NEXT_PUBLIC_*` secrets, `httpx` API-key leak fixed & verified |
| **Gate B** | **Database, Backup/Restore & Live Pipeline (Technical)** | **PASSED** | Live PG16 `0001 -> 0009` + downgrade/re-upgrade, real `pg_dump -Fc -> pg_restore` 100% integrity, 20-req concurrent test 20/20 HTTP 200, burst `429` rate limit, live Shamela MCP + live `gemini-embedding-2` + live `gemini-3.5-flash` E2E passed |
| **Gate C** | **Scholarly Safety, Abstention & Legal/UX Readiness** | **PASSED** | Strict Retrieval-First abstention (0 LLM calls on out-of-corpus), `citation_coverage=1.0` DB-only citations, verbatim Arabic preservation, high-stakes scholar escalation, XML prompt-injection defense, `/privacy` & `/terms` non-mufti disclaimers live in build |
| **Gate D** | **Live Cloud Deployment & Infrastructure Verification** | **NOT YET LIVE (Blocked on Owner)** | `render.yaml` & `frontend/vercel.json` validated locally, but live Neon PG16, Render backend, Vercel frontend, Cloudflare R2 private bucket, and production OIDC IdP (`RS256` JWKS) have **not** been provisioned or smoke-tested yet |
| **Gate E** | **Persistent Curated Corpus & Real Fiqh Evaluation** | **NOT YET LIVE (Blocked on Owner / Reviewers)** | Ephemeral E2E container was cleaned up on exit; persistent production DB currently has **0 real curated kitab passages** and real-corpus IR benchmarks (`evaluation.py`) have not been run yet |

---

## Go-Live Sequence for Project Owner
1. Execute `docs/LIVE_DEPLOYMENT_CHECKLIST.md` to clear **Gate D** (Neon + OIDC IdP + Cloudflare R2 + Render + Vercel).
2. Execute `docs/SHAMELA_INGESTION_GUIDE.md` with qualified reviewers to import initial licensed classical Shafi'i passages and sync embeddings to clear **Gate E**.
3. Run live smoke tests against the production URLs and open Public Beta traffic.
