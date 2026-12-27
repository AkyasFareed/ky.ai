# Shamela MCP Automation — Live Findings & Run Results

> Verified live against `https://mcp.shamela.ws` on 2026-12-27. Calls were small and rate-limited (≥ 1.5 s apart).

## What the live MCP actually supplies
| Field | Supplied? | Where |
| :-- | :-- | :-- |
| `book_id`, `page_id` | Yes | every result / source |
| Book title | Yes | `results[].title` / `layers[].results[].title`, and in `citation.markdown` |
| Author | **Short name only** (e.g. "النووي") | search results only; `shamela_open(_many)` does **not** return the author |
| Volume / printed page | Yes, in `citation.markdown`: `(ص ١٥)` or `(١/ ٣١٧)` | open / evidence |
| Canonical URL | Yes, `https://shamela.ws/book/{book}/{page}` | citation |
| Neighbour pages | Yes, `navigation.previous_page_id/next_page_id` | open |
| Footnotes | Yes, as a separate request (`field="footnotes"`) | open / open_many |
| **Author death year** | **Not returned as a field** | — |
| Edition / publisher | **No** (sometimes embedded in the title, e.g. "ط المنيرية") | — |

**Death year and the PD policy.** No death-year field is returned. However, `shamela_find_scoped` accepts `date_from`/`date_to` filters, and the catalog date behaves as the **author's death year (Hijri)**. Verified with book 2186 (al-Majmūʿ, an-Nawawī): `date_to=670` gives `scope_conflict`, `date_to=680` returns results. A range of 600–700 also returned al-Rāfiʿī and ʿIzz ad-Dīn. The pipeline uses this only as a *source-attested upper bound*:
- discovery under `date_to=1350` stores `author_death_year_upper_bound_hijri=1350` with `death_year_source` describing the filter call;
- books found without that filter get a `license_probe` job (`book_ids=[id], date_to=1350`; `scope_conflict` means outside the bound).

The exact death year stays `NULL` and is never inferred by an LLM. This behaviour is undocumented by Shamela. If the owner does not accept it as evidence, set `ACQUISITION_PD_TRUST_SHAMELA_DATE_FILTER=false`. Then nothing from Shamela is auto-licensed, because Shamela supplies no explicit death year, and every book goes to the manual book queue.

**Madhhab.** `shamela_find` treats `category_ids` as a *priority*: a Hanafi book appeared when searching with category 16. The pipeline therefore discovers with `shamela_find_scoped` and its **strict** `category_ids`. It tags `shafii` (16), `hanafi` (14), `maliki` (15) or `hanbali` (17) only when the scope is a single madhhab category; otherwise madhhab stays NULL.

**Other observations.** The server sometimes answers `{"error": "busy"}`. That becomes a retryable job failure with backoff. The client now unwraps MCP `ExceptionGroup`s and exposes the server error code (`ShamelaToolResultError.error_code`). The adapter now understands the live `layers` list shape and the `(١/ ٣١٧)` citation form. Before this fix, volume books lost their page number.

## Live runs (local PostgreSQL 16 + pgvector, `classical_public_domain`, real Gemini embeddings)
**Run 1: subject `wudhu`, 8 pages.** 9 jobs, 9 succeeded, about 9.3 s, 4 MCP calls (list_tools, 1 scoped search, 2 open_many). 6 books discovered, all with Shamela-attested bound ≤ 1350 H, so licence approved by policy; madhhab `shafii`. 8 pages staged, **7 imported** as `auto_checked`, **1 quarantined** with the reason "Nomor halaman cetak tidak tersedia dari sumber". That page came from a volume book (`(١/ ٣١٧)` form); the parser bug was then fixed. 7 embedded with `gemini-embedding-2` (7 embedding calls). Public lexical search for "الوضوء" returned these passages (`evidence_status=sufficient`).

**Run 2 (fresh migration): subjects `wudhu` + `talak`, 5 pages per discovery, max 12 jobs.** About 25.4 s, 7 MCP calls. The `wudhu` discovery got `busy` from Shamela and was requeued with backoff (durable retry, not lost). `talak`: 8 books, 9 pages staged, **9 imported**, **0 quarantined**, **9 embedded**, all `risk_level=high` with escalation reasons. 1 fetch job was still queued when the job cap was reached.

These are pipeline/integration numbers only. They say **nothing** about religious accuracy, and no passage has been checked by a scholar.
