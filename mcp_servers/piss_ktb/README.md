# PISS-KTB MCP server (Ky.ai)

Read-only [Model Context Protocol](https://modelcontextprotocol.io) server for
[PISS-KTB](https://www.piss-ktb.com/) (Pustaka Ilmu Sunni Salafiyah – KTB), an
Indonesian community fiqh Q&A archive. It is meant for Claude and other MCP clients,
and for future standalone hosting. The Ky.ai backend does **not** call this server:
it uses the same core in-process (`app.acquisition.connectors.piss_ktb`).

## Copyright and permitted use: pointer only

> All content is **© PISS-KTB** and its original contributors. Redistribution
> rights are **not** granted. Until the PISS-KTB admins give **written permission**,
> Ky.ai uses PISS-KTB content **only as a pointer**:
>
> - to discover the kitab a post cites (the kitab text is then fetched and verified
>   from Shamela), and
> - to show the **post title and a link** to the original post, with attribution.
>
> **The full post text is never displayed publicly.** These tools do not return it:
> they return titles, links, labels, a short snippet, and the extracted kitab
> citations. Every response carries `attribution` and `usage_policy` blocks.
> Republication needs written permission from the PISS-KTB admins.

PISS-KTB answers are community responses that cite kitab. They are not institutional
fatwas.

## Access policy

- Uses only the official Blogger JSON feed (`/feeds/...`). It never fetches HTML pages
  or `/search` (which robots.txt disallows).
- Fetches `robots.txt`, caches it for 24 h, and enforces it on every request.
- Sends at most 1 request every 2 s per process (`PISS_KTB_MIN_REQUEST_INTERVAL_SEC`),
  with timeouts and bounded retries with backoff. 429/503 responses honour
  `Retry-After` (capped).
- Uses conditional requests (ETag / If-Modified-Since) and `updated-min` for
  incremental sync.
- User-Agent: `KyAI-Bot/0.1 (+https://ky-ai-theta.vercel.app)`.
- Privacy: removes asker/answerer names in `[Name]` brackets, e-mails, phone numbers,
  `@handles` and social-media links. Keeps the published author only if it is the
  site/admin account.

## Tools (all `readOnlyHint: true`)

| Tool | Arguments |
| --- | --- |
| `piss_list_labels` | – |
| `piss_search` | `query`, `label?`, `max_results` (≤ 25), `start_index?` |
| `piss_list_by_label` | `label`, `max_results` (≤ 25), `start_index?` |
| `piss_open_post` | `post_id_or_url` (Blogger post id or `https://www.piss-ktb.com/yyyy/mm/x.html`). Pointer mode: metadata, snippet, kitab refs, no full text |
| `piss_recent` | `updated_min?` (ISO 8601), `max_results` (≤ 25) |
| `piss_extract_kitab_refs` | `post_id_or_url` |

## Shared core

The parser and HTTP client live in exactly one place,
`backend/app/integrations/piss_ktb/`. That package depends only on `httpx` and
`pydantic-settings`, and imports nothing else from `app.*`. This server imports it
directly instead of keeping a copy, so the backend connector and the MCP tools can
never parse differently. `piss_ktb_mcp/_core.py` finds the core in this order:

1. it is already importable, or
2. `PISS_KTB_CORE_PATH` points at a directory containing `app/`, or
3. the monorepo layout `<repo>/backend`.

For standalone hosting, ship `backend/app/__init__.py`,
`backend/app/integrations/__init__.py` and `backend/app/integrations/piss_ktb/` next
to this package, and set `PISS_KTB_CORE_PATH`.

## Run

```bash
cd mcp_servers/piss_ktb
python -m venv .venv && .venv/bin/pip install -e .

# stdio (default)
.venv/bin/piss-ktb-mcp
# streamable HTTP on http://127.0.0.1:8765/mcp
.venv/bin/piss-ktb-mcp --transport streamable-http --host 127.0.0.1 --port 8765
```

Inside the monorepo you can also reuse the backend venv:
`backend/.venv/bin/python -m piss_ktb_mcp` (run it from `mcp_servers/piss_ktb`).

Configuration (environment): `PISS_KTB_ENABLED` (default `true`), `PISS_KTB_BASE_URL`,
`PISS_KTB_MIN_REQUEST_INTERVAL_SEC` (default `2.0`), `PISS_KTB_REQUEST_TIMEOUT_SEC`,
`PISS_KTB_CONNECT_TIMEOUT_SEC`, `PISS_KTB_MAX_RETRIES`, `PISS_KTB_MAX_RESULTS_LIMIT`
(default `25`).

### Claude Code

```bash
claude mcp add piss-ktb -- /ABS/PATH/ky.ai/mcp_servers/piss_ktb/.venv/bin/piss-ktb-mcp
# or HTTP
claude mcp add --transport http piss-ktb http://127.0.0.1:8765/mcp
```

### Claude Desktop (`claude_desktop_config.json`)

```json
{
  "mcpServers": {
    "piss-ktb": {
      "command": "/ABS/PATH/ky.ai/mcp_servers/piss_ktb/.venv/bin/piss-ktb-mcp",
      "args": ["--transport", "stdio"],
      "env": { "PISS_KTB_MIN_REQUEST_INTERVAL_SEC": "2.0" }
    }
  }
}
```

## Tests

The tests live in `backend/tests/test_piss_ktb_*.py`. Run them with
`backend/.venv/bin/pytest tests/test_piss_ktb_*.py` from `backend/`. They use
synthetic fixtures and make no network calls.
