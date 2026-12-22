# Swarm Execution Report — Ky.ai

## 1. Swarm Architecture & Strict Ownership

| Agent | Role & Ownership |
| :--- | :--- |
| `coordinator` | Sprint orchestration, acceptance criteria, gate reviews, handoffs |
| `backend` | `backend/**`, root `.env.example`, root `render.yaml` |
| `frontend` | `frontend/**` (Next.js 15, TypeScript, Tailwind, Vitest/RTL, `vercel.json`) |
| `verifier` | Independent regression, live PostgreSQL 16 + `pgvector` Podman tests, `pg_dump`/`pg_restore`, live Shamela MCP & Gemini E2E, security audits (zero edits to app code) |
| `docs` | `docs/**` living architecture, API, deployment, runbook, and audit reports |

---

## 2. Execution Timeline & Milestones

1. **Sprint 5 Batch B Completion:** Delivered `POST /api/v1/retrieval/search`, `/search` UI, and `evaluation.py`; verified 48/48 `pytest`, 11/11 `vitest`, and live PG16 provisional synthetic 10-category suite.
2. **Sprint 6 — Knowledge Ingestion & Reviewer Platform:** Delivered migration `20261222_0009` (`correction_requested`, `correction_notes`), HTTP 422 `original_arabic_text` immutability guard, `GET /staging/{id}/audit`, optional non-authoritative Telegram notifier, idempotent `seed_synthetic_demo.py`, and `/admin/review` UI; verified 52/52 `pytest`, 13/13 `vitest`, and live PG16 end-to-end workflow.
3. **Sprint 7 — Grounded AI Answer Engine:** Delivered `backend/app/answers/` (Retrieval-First orchestrator, Citation Integrity Guard, high-stakes escalation, XML prompt-injection defense, ikhtilaf detector), `POST /api/v1/answers/ask`, and `/ask` UI; verified 56/56 `pytest`, 17/17 `vitest`, and live PG16 checks.
4. **Sprint 8 — Production Readiness & Deployment:** Delivered OIDC/JWT Bearer RBAC, pure-Python Cloudflare R2 SigV4 provider, rate limiting, timeout guard, security headers, `GET /api/v1/admin/metrics`, `frontend/vercel.json`, and Bearer JWT mode in `/admin/review`; verified 60/60 `pytest`, 18/18 `vitest`, live PG16 `pg_dump -Fc -> pg_restore`, and 20-request concurrent smoke test.
5. **Public Beta Gap Closure & Live E2E Verification:** Added `POST /shamela/open`, `POST /embeddings/sync`, `GET /admin/stats`, `render.yaml`, `/admin` Operations Dashboard, `/privacy`, and `/terms`; executed **zero-mock live E2E** against real Shamela MCP, live PG16 + `pgvector`, live `models/gemini-embedding-2`, and live `gemini-3.5-flash`.

---

## 3. Real Production Bugs Caught & Fixed via Live E2E Verification

Running live unmocked E2E verification caught **three real production defects** that unit tests with mocks would have missed:

| # | Defect Caught by `verifier` | Root Cause | Fix Applied by `backend` & Re-Verified |
| :---: | :--- | :--- | :--- |
| 1 | **CRITICAL Security Leak:** `GEMINI_API_KEY` printed in plain text in `httpx` INFO logs | `embeddings.py` & `gemini_client.py` passed `params={"key": api_key}` in the URL query string | Switched both clients to `headers={"x-goog-api-key": api_key}`; re-verified zero key leakage in logs |
| 2 | **Live HTTP 404 on Answer Model:** `models/gemini-2.5-flash` rejected for new users | Model deprecated/unavailable on live Gemini endpoint | Updated default `GEMINI_ANSWER_MODEL` to `gemini-3.5-flash` in `config.py`, `.env.example`, and `render.yaml`; re-verified live HTTP 200 structured JSON |
| 3 | **False-Positive Retrieval on Out-of-Corpus Queries:** Unrelated NFT/crypto query retrieved a wudhu passage instead of abstaining | `HybridRankingConfig.semantic_min_similarity = 0.35` was too permissive for live `gemini-embedding-2` cosine distribution | Raised `semantic_min_similarity` to `0.55`; re-verified out-of-corpus query abstained in `613.14ms` with `0` Gemini calls while relevant Indonesian query (`0.635239`) succeeded |
| 4 | **Operational Timeout Margin:** Live `gemini-3.5-flash` took `26.91s` vs `30.0s` default timeout | Complex grounded JSON generation latency | Raised default `GEMINI_ANSWER_TIMEOUT_SEC` to `45.0` across `config.py`, `.env.example`, and `render.yaml` |
