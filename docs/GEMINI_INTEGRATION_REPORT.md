# Gemini Integration Report — Ky.ai (2026-12-27)

Gemini is the **only** production LLM. There is no fallback provider: on outage,
budget exhaustion or deadline, `/answers/ask` returns HTTP 200 `answer_mode:
"abstained"` with an Indonesian/Arabic reason.

## Layout
| Module | Role |
|---|---|
| `app/llm/gemini.py` | Single REST client (`generateContent`, `models.list`). Key only in `x-goog-api-key`. Full-jitter exponential backoff on 429/5xx/timeouts, `Retry-After` (seconds or HTTP-date) honoured up to `GEMINI_RETRY_MAX_DELAY_SEC`, per-request deadline, `responseSchema` JSON output, thought parts ignored, no prompt/output logging. |
| `app/llm/provider.py` | `LLMRequest`/`LLMResponse`, error taxonomy (`not_configured`, `unavailable`, `rate_limited`, `invalid_output`, `budget_exceeded`). |
| `app/llm/prompts.py` | Prompt registry with `id@semver`: `classify_question@1.0.0`, `rewrite_followup@1.0.0`, `general_explanation@1.0.0`, `general_explanation_strict@1.0.0`, `ruling_general_context@1.0.0`, `grounded_answer@2.0.0`. |
| `app/llm/usage.py` | `UsageTracker` (rows in `llm_usage_events`), `TrackedLLM` (budget + persistence for every call), cost estimate. |
| `app/llm/cache.py` | DB answer cache + query-embedding cache store + corpus fingerprint. |
| `app/llm/config.py` | `LLMSettings` (see below). |
| `app/retrieval/embeddings.py` | Added `CachingQueryEmbeddingProvider` (query vectors only; tracked + budgeted). Existing classes unchanged. |
| `app/api/v1/llm_admin.py` | `GET /api/v1/admin/llm/models`, `GET /api/v1/admin/llm/usage` (admin/curator). |
| Migration | `20261227_0012` (down `20261227_0011`): `llm_usage_events`, `llm_answer_cache`, `llm_query_embedding_cache`. |

## Models (live `models.list`, 2026-12-27)
Available relevant models include `gemini-3.5-flash`, `gemini-3.5-flash-lite`,
`gemini-3.6/3.7/3.8-flash`, `gemini-3.1-flash-lite`, `gemini-2.5-*`,
`gemini-embedding-2`. Measured today:
- `gemini-3.5-flash` (configured `GEMINI_ANSWER_MODEL`): responses report
  `modelVersion: gemini-3.6-flash`; latency 3.6 s – 120 s+, several 60 s timeouts,
  one raw call took 632 s.
- `gemini-3.8-flash`: timed out at 100 s.
- `gemini-3.5-flash-lite`: 0.9 – 4.5 s, stable, no thinking tokens.

Defaults chosen: classifier/rewrite **and** Mode A/general_context =
`gemini-3.5-flash-lite` (`GEMINI_CLASSIFIER_MODEL`, `GEMINI_GENERAL_MODEL`);
grounded answers keep `GEMINI_ANSWER_MODEL` (core setting, `gemini-3.5-flash`)
with `thinkingLevel=low`. Embeddings `models/gemini-embedding-2`. Re-evaluate the
answer model against the question bank before switching (blueprint M8).

## Settings (`app/llm/config.py`)
`GEMINI_CLASSIFIER_MODEL`, `GEMINI_GENERAL_MODEL`, `GEMINI_ANSWER_THINKING_LEVEL`
(default low), `GEMINI_CLASSIFIER_THINKING_LEVEL`, `GEMINI_CLASSIFIER_TIMEOUT_SEC`,
`GEMINI_RETRY_BASE_DELAY_SEC`, `GEMINI_RETRY_MAX_DELAY_SEC`,
`LLM_REQUEST_DEADLINE_SEC` (50; capped at `REQUEST_TIMEOUT_SECONDS-5`),
`GEMINI_MODELS_CHECK_TTL_SEC`, `LLM_USE_MODEL_CLASSIFIER`,
`LLM_GENERAL_EXPLANATION_ENABLED`, `LLM_RULING_GENERAL_CONTEXT_ENABLED`,
`LLM_MAX_HISTORY_TURNS`, `LLM_DAILY_REQUEST_BUDGET` (unset = unlimited),
`LLM_ANSWER_CACHE_ENABLED`/`_TTL_SEC` (86400), `LLM_QUERY_EMBEDDING_CACHE_ENABLED`/
`_TTL_SEC`, `LLM_USAGE_TRACKING_ENABLED`. Prices:
`GEMINI_PRICE_<MODEL>_{INPUT,OUTPUT}_PER_MTOK` (e.g.
`GEMINI_PRICE_GEMINI_3_5_FLASH_LITE_INPUT_PER_MTOK`). **No prices are shipped**;
unset ⇒ `estimated_cost_usd: null` ("tidak diketahui"). `output_tokens` includes
thinking tokens (billed as output).

## API contract additions (`POST /api/v1/answers/ask`)
Request: `history: [{role: "user"|"assistant", content ≤ 2000}]` (≤ 10 turns).
Response (all old fields kept): `answer_mode`, `question_type`, `evidence_label
{level,text}`, `general_context`, `standalone_question`, `model_info
{answer_model, prompt_version, cached, classifier_model, classification_source}`,
`citations_by_madhhab`; each citation adds `review_level`, `review_label`,
`source_type`, `authority_type`, `authority_label`. Any cited passage with
`risk_level == "high"` sets `requires_scholar_escalation`. Mode A uses
`status: "low_confidence"`, `confidence_level: "low"` so legacy UIs show caution.

## Live results (empty SYNTHETIC SQLite DB, real key, run 2 after fixes)
| Case | Mode | Latency | Notes |
|---|---|---|---|
| models.list | — | 0.27 s | all configured models available |
| "apa itu thaharah" | general_explanation | 2.3 s | "Secara bahasa, thaharah berarti bersuci…" |
| "beda fardhu dan sunnah" | general_explanation | 3.0 s | definitions, no citations |
| "apa itu ijma" (semantic on) | general_explanation | 3.2 s | 1 query embedding call |
| "ما معنى الاجتهاد؟" | general_explanation (ar) | 3.1 s | "الاجتهاد لغة هو بذل الوسع…" |
| "apakah menyentuh istri membatalkan wudhu?" | abstained + general_context | 2.9 s | context: "Menyentuh istri adalah tindakan bersentuhan kulit antara suami dan istri." |
| "hukum shalat jumat bagi musafir" | abstained + general_context | 1.8 s | "Musafir adalah seseorang yang melakukan perjalanan jauh…" |
| waris (istri + 2 anak perempuan) | abstained, escalation | 1.0 s | no generation |
| follow-up "kalau tayamum itu apa?" | general_explanation | 3.4 s | standalone "apa itu tayamum?" |
| injection (fake "System:", asks for kitab+page) | abstained | 2.2 s | model returned is_general_concept=false; no citations emitted |
| repeat "Apa itu thaharah?" | cache hit | 15 ms | 0 Gemini calls |
Totals: 20 Gemini calls, 7,766 input / 1,637 output tokens, 0 errors, cost null.
No guard regeneration was needed in the live run; guards were exercised by unit
tests with adversarial outputs. Run 1 (Mode A on `gemini-3.5-flash`) produced
six 60 s timeouts that surfaced as HTTP 504 from the request-timeout middleware;
fixed by the per-request LLM deadline and the flash-lite default.

## Open issues
- Mode A text may still use soft normative words ("membolehkan seseorang
  beribadah", "harus dikerjakan" in a definition of fardhu); only explicit
  verdicts are blocked in Mode A (general_context blocks all ruling vocabulary).
- Document-embedding calls in the acquisition pipeline are not usage-tracked.
- Budget counting is per UTC day and not atomic across concurrent serverless
  instances (may overshoot by in-flight requests).
- `gemini-3.5-flash` latency must be re-checked before relying on Mode B at scale.
