# Security Audit Report — Ky.ai

> **Audit Date:** 2026-12-23  
> **Scope:** Authentication/RBAC, secret handling, HTTP hardening, prompt-injection defense, storage access control, and live E2E log inspection.

---

## 1. Security Controls Verified

| Control | Implementation | Verification Status |
| :--- | :--- | :--- |
| **OIDC/JWT Bearer RBAC** | `backend/app/core/security.py` (`PyJWT` HS256 / RS256 JWKS, `UserRole` mapping, `require_roles(*roles)`) | **Verified** (`401` on invalid/expired token, `403` on `public_user`, `200` on authorized roles) |
| **Production Static-Key Guard** | `config.py` validator rejects `ALLOW_STATIC_ADMIN_KEY=True` when `APP_ENV="production"` | **Verified** in `test_production_readiness.py` & `test_app_startup.py` |
| **Frontend Secret Hygiene** | `/admin` and `/admin/review` use in-memory React session state only; zero `NEXT_PUBLIC_*` secrets | **Verified** across `frontend/src/`, `frontend/.env.example`, and `render.yaml` |
| **CORS Hardening** | Explicit `CORS_ORIGINS` allowlist in `main.py` (no wildcard `*` with credentials) | **Verified** in unit & startup tests |
| **Rate Limiting & Timeout** | Sliding-window limiter (`429` + `Retry-After`) + request timeout (`504`) in `core/middleware.py` | **Verified** live PG16 burst test returned `HTTP 429` with `Retry-After: 60` |
| **HTTP Security Headers** | `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy`, `Permissions-Policy` in backend middleware & `frontend/vercel.json` | **Verified** in live concurrent smoke test & unit tests |
| **Public Eligibility & Staging Isolation** | `apply_public_passage_eligibility()` blocks unlicensed, unverified, and unimported staging records; unverified Indonesian translations stripped (`null`) | **Verified** live PG16 before/after controlled import |
| **Immutable Arabic Text** | `StagingValidationUpdate` enforces `extra="forbid"` (HTTP `422`) + service defense-in-depth | **Verified** live PG16 & unit tests |
| **Prompt-Injection Defense** | `answers/policy.py` sanitizes untrusted text and wraps passages/questions in `<verified_source>` / `<user_question>` XML boundaries; `answers/verifier.py` enforces 100% DB-sourced citations | **Verified** live against `gemini-3.5-flash` (0 fabricated sources, `citation_coverage=1.0`) |
| **Cloudflare R2 SigV4 Signing** | Pure-Python AWS SigV4 presigned GET URLs gated by `resolve_public_page_asset()`, short TTL, `R2_SECRET_ACCESS_KEY` never exposed | **Verified** in unit tests (live R2 bucket pending owner provisioning) |

---

## 2. Critical Security Bug Caught & Remediated During Live E2E

- **Finding (#40):** During live E2E verification, `verifier` observed that `backend/app/retrieval/embeddings.py` and `backend/app/answers/gemini_client.py` passed `params={"key": api_key}` in the HTTP query string, causing `httpx` INFO logs to print `?key=<GEMINI_API_KEY>` in plain text.
- **Remediation (#41):** Switched both clients to send `headers={"x-goog-api-key": api_key}` with zero API key in URLs.
- **Re-Verification (#43):** Re-ran live E2E against `models/gemini-embedding-2` and `gemini-3.5-flash` and confirmed zero API key material appears in URLs or logs.

---

## 3. Remaining Cloud-Side Verification Items (Owner Action)
1. Live `RS256` JWKS validation against the production OIDC Identity Provider.
2. Live TLS (`DB_SSL_MODE=require`) verification against managed Neon PostgreSQL 16.
3. Live Cloudflare R2 private-bucket CORS and presigned-URL expiry check.
4. Edge WAF / DDoS protection configuration in front of Render and Vercel.
