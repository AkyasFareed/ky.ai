# Environment Variables Template — Ky.ai

> **Security Rule:** NEVER commit real credentials, API keys, or JWT secrets to Git. NEVER put `ADMIN_API_KEY`, `GEMINI_API_KEY`, `JWT_SECRET_KEY`, `R2_SECRET_ACCESS_KEY`, or `TELEGRAM_BOT_TOKEN` in any `NEXT_PUBLIC_*` frontend variable.

---

## 1. Backend Environment Variables (`backend/` / Render)

| Variable | Required in Prod | Default / Example | Description |
| :--- | :---: | :--- | :--- |
| `APP_ENV` | Yes | `production` | `development`, `test`, or `production` |
| `DATABASE_URL` | Yes | `postgresql+psycopg://user:pass@host:5432/db` | Managed PostgreSQL 16+ connection string |
| `DB_SSL_MODE` | Yes | `require` | PostgreSQL TLS mode (`require`, `verify-full`) |
| `DB_POOL_RECYCLE` | No | `1800` | Seconds before recycling pooled DB connections |
| `CORS_ORIGINS` | Yes | `https://ky.ai,https://www.ky.ai` | Exact allowed frontend origins (never `*` in prod) |
| `DEFAULT_MADHHAB` | No | `shafii` | Default school of jurisprudence |
| `ALLOW_STATIC_ADMIN_KEY` | Yes | `false` | Must be `false` in production (startup fails if `true`) |
| `ADMIN_API_KEY` | Dev only | *(unset in prod)* | Dev-only fallback key when `ALLOW_STATIC_ADMIN_KEY=true` |
| `JWT_JWKS_URL` | Yes (RS256) | `https://<idp>/.well-known/jwks.json` | OIDC JWKS endpoint for RS256 Bearer tokens |
| `JWT_SECRET_KEY` | Yes (HS256) | `<32+ char secret>` | Symmetric secret if using HS256 JWTs |
| `JWT_ISSUER` | Recommended | `https://<idp>/` | Expected JWT `iss` claim |
| `JWT_AUDIENCE` | Recommended | `ky-ai-api` | Expected JWT `aud` claim |
| `JWT_ALGORITHMS` | No | `HS256,RS256` | Allowed JWT signing algorithms |
| `GEMINI_API_KEY` | Yes | `<secret>` | Google Gemini API key (sent via `x-goog-api-key` header) |
| `GEMINI_EMBEDDING_MODEL` | No | `models/gemini-embedding-2` | Embedding model name |
| `GEMINI_EMBEDDING_DIMENSIONS` | No | `1536` | MRL vector dimensions (`<= 2000` for pgvector HNSW) |
| `GEMINI_ANSWER_MODEL` | No | `gemini-3.5-flash` | Grounded answer generation model |
| `GEMINI_ANSWER_TIMEOUT_SEC` | No | `45.0` | HTTP timeout for Gemini answer generation |
| `GEMINI_ANSWER_MAX_RETRIES` | No | `2` | Retries on transient Gemini failures |
| `STORAGE_PROVIDER` | Yes | `r2` | `r2` (Cloudflare R2 SigV4) or `hmac_cdn` |
| `ASSET_URL_TTL_SECONDS` | No | `300` | Presigned page-scan URL expiration (seconds) |
| `R2_ACCOUNT_ID` | If `r2` | `<account_id>` | Cloudflare account ID |
| `R2_BUCKET_NAME` | If `r2` | `ky-ai-scans-prod` | Private R2 bucket name |
| `R2_ACCESS_KEY_ID` | If `r2` | `<access_key_id>` | Scoped R2 access key ID |
| `R2_SECRET_ACCESS_KEY` | If `r2` | `<secret>` | Scoped R2 secret access key |
| `R2_ENDPOINT_URL` | No | `https://<acct>.r2.cloudflarestorage.com` | Optional custom S3-compatible endpoint |
| `RATE_LIMIT_ENABLED` | No | `true` | Enables sliding-window rate limiter (`429` + `Retry-After`) |
| `RATE_LIMIT_REQUESTS_PER_MINUTE` | No | `120` | Public read/search/ask limit per client IP |
| `RATE_LIMIT_WRITE_PER_MINUTE` | No | `30` | Write/admin limit per client IP |
| `REQUEST_TIMEOUT_SECONDS` | No | `60.0` | Returns structured `504` on runaway requests |
| `SHAMELA_MCP_URL` | No | `https://mcp.shamela.ws` | Shamela MCP Streamable HTTP endpoint |
| `TELEGRAM_BOT_TOKEN` | No | *(unset)* | Optional non-authoritative reviewer alert bot token |
| `TELEGRAM_CHAT_ID` | No | *(unset)* | Optional reviewer alert chat ID |
| `TELEGRAM_TIMEOUT_SEC` | No | `5.0` | Timeout for fire-and-forget Telegram alerts |

---

## 2. Frontend Environment Variables (`frontend/` / Vercel)

| Variable | Required | Example | Description |
| :--- | :---: | :--- | :--- |
| `NEXT_PUBLIC_API_BASE_URL` | Yes | `https://api.ky.ai` | Public FastAPI backend base URL for browser requests |
| `INTERNAL_API_BASE_URL` | Yes | `https://api.ky.ai` | Backend base URL for Next.js SSR fetches |
| `NEXT_PUBLIC_APP_NAME` | No | `Ky.ai` | Display application name |
| `NEXT_PUBLIC_DEFAULT_MADHHAB` | No | `shafii` | Default UI madhhab selection |

> **Warning:** Never define `NEXT_PUBLIC_ADMIN_API_KEY`, `NEXT_PUBLIC_GEMINI_API_KEY`, `NEXT_PUBLIC_JWT_SECRET`, or any R2 credential. All admin/reviewer tokens are entered at runtime into in-memory React state only.
