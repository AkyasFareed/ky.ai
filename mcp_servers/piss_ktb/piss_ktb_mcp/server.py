"""FastMCP server exposing read-only PISS-KTB feed tools (stdio or streamable HTTP).

Content is (c) PISS-KTB. Tools return it for search/indexing with attribution;
full-text republication requires permission from the PISS-KTB admins.
"""

import argparse
from typing import Any

from mcp.server.fastmcp import FastMCP
from mcp.types import ToolAnnotations

from ._core import core

PissKtbClient = core.PissKtbClient
ATTRIBUTION: dict[str, str] = core.ATTRIBUTION

READ_ONLY = ToolAnnotations(
    readOnlyHint=True, destructiveHint=False, idempotentHint=True, openWorldHint=True
)
TOOL_NAMES = (
    "piss_list_labels",
    "piss_search",
    "piss_list_by_label",
    "piss_open_post",
    "piss_recent",
    "piss_extract_kitab_refs",
)
_INSTRUCTIONS = (
    "Read-only access to PISS-KTB (piss-ktb.com), an Indonesian community fiqh Q&A "
    "archive, through its official Blogger feed. Answers are community responses citing "
    "kitab, not institutional fatwas. Content is copyright PISS-KTB: quote briefly, always "
    "attribute and link the post URL. Until written permission from the PISS-KTB admins "
    "exists, posts are pointers only: use them to discover cited kitab (verify the kitab "
    "text in Shamela) and show only the post title + link, never the full post text."
)


USAGE_POLICY = (
    "pointer_only: show title + link to the original post; use cited kitab to locate the "
    "source text in Shamela. No full-text display without written PISS-KTB permission."
)


def _summary(post: Any) -> dict[str, Any]:
    data = post.as_dict(include_text=False)
    base = post.question or post.answer or post.text or ""
    flat = " ".join(base.split())
    data["snippet"] = flat[:240] + ("…" if len(flat) > 240 else "")
    return data


def _page(page: Any) -> dict[str, Any]:
    return {
        "results": [_summary(p) for p in page.posts],
        "total_results": page.total_results,
        "start_index": page.start_index,
        "next_start_index": page.next_start_index,
        "usage_policy": USAGE_POLICY,
        "attribution": ATTRIBUTION,
    }


def build_server(
    client: Any | None = None, *, host: str = "127.0.0.1", port: int = 8000
) -> FastMCP:
    piss = client or PissKtbClient()
    limit = piss.settings.MAX_RESULTS_LIMIT
    mcp = FastMCP("piss-ktb", instructions=_INSTRUCTIONS, host=host, port=port)

    @mcp.tool(annotations=READ_ONLY)
    async def piss_list_labels() -> dict[str, Any]:
        """List PISS-KTB topic labels (e.g. 'Fiqih Shalat') and the total post count."""
        labels, total = await piss.feed_info()
        return {"labels": list(labels), "total_posts": total, "attribution": ATTRIBUTION}

    @mcp.tool(annotations=READ_ONLY)
    async def piss_search(
        query: str, label: str | None = None, max_results: int = 10, start_index: int = 1
    ) -> dict[str, Any]:
        """Full-text search of PISS-KTB posts via the feed `q` parameter (max 25 results).

        Optionally restrict to one label. Returns titles, URLs, labels, snippets and kitab refs.
        """
        page = await piss.search(
            query, label=label, max_results=min(max_results, limit), start_index=start_index
        )
        return _page(page)

    @mcp.tool(annotations=READ_ONLY)
    async def piss_list_by_label(
        label: str, max_results: int = 10, start_index: int = 1
    ) -> dict[str, Any]:
        """List posts carrying a label, newest first (max 25 per call)."""
        page = await piss.list_by_label(
            label, max_results=min(max_results, limit), start_index=start_index
        )
        return _page(page)

    @mcp.tool(annotations=READ_ONLY)
    async def piss_open_post(post_id_or_url: str) -> dict[str, Any]:
        """Open one post (pointer mode): title, link, labels, short snippet, cited kitab.

        Full post text is deliberately not returned (no republication permission).
        Asker/answerer names in [brackets], e-mails and phone numbers are redacted.
        """
        post = await piss.get_post(post_id_or_url)
        return {"post": _summary(post), "usage_policy": USAGE_POLICY, "attribution": ATTRIBUTION}

    @mcp.tool(annotations=READ_ONLY)
    async def piss_recent(updated_min: str | None = None, max_results: int = 10) -> dict[str, Any]:
        """Recently updated posts; pass updated_min (ISO 8601) for incremental sync."""
        page = await piss.recent(updated_min=updated_min, max_results=min(max_results, limit))
        return _page(page)

    @mcp.tool(annotations=READ_ONLY)
    async def piss_extract_kitab_refs(post_id_or_url: str) -> dict[str, Any]:
        """Heuristically extract cited kitab (title/author/volume/page) from one post."""
        post = await piss.get_post(post_id_or_url)
        return {
            "post_id": post.post_id,
            "title": post.title,
            "url": post.url,
            "kitab_refs": [ref.as_dict() for ref in post.kitab_refs],
            "note": "Heuristic extraction (precision over recall); verify the kitab in Shamela.",
            "usage_policy": USAGE_POLICY,
            "attribution": ATTRIBUTION,
        }

    return mcp


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="PISS-KTB read-only MCP server")
    parser.add_argument("--transport", choices=["stdio", "streamable-http"], default="stdio")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8000)
    args = parser.parse_args(argv)
    build_server(host=args.host, port=args.port).run(transport=args.transport)


if __name__ == "__main__":
    main()
