"""Shamela MCP connector (https://mcp.shamela.ws) implementing the SourceConnector contract.

Read-only. Tools are discovered dynamically (list_tools) once per connector
instance. Text is preserved exactly as supplied; footnotes are fetched separately
(``field="footnotes"``). Metadata the MCP does not supply stays ``None``.

What the live MCP (v8.x, verified 2026-12-27) actually supplies per page:
book_id, page_id, book title, a short author name (search results only),
citation markdown with volume/printed page and a shamela.ws URL, and neighbouring
page ids. It does NOT return author death year, edition, or publisher. Its
scoped search accepts ``date_from``/``date_to`` filters on the catalog date, which
behaves as the author's death year (Hijri): see ``probe_death_year_bound``.
"""

import asyncio
import re
from collections.abc import Awaitable, Callable
from datetime import UTC, datetime
from typing import Any

from app.acquisition.connectors.base import (
    AcquiredItem,
    DiscoveredRef,
    DiscoveryPage,
    KitabCitation,
    SubjectQuery,
)
from app.acquisition.subjects import SHAMELA_MADHHAB_CATEGORIES
from app.integrations.shamela.adapter import _parse_citation_markdown
from app.integrations.shamela.client import ShamelaMCPClient
from app.integrations.shamela.config import ShamelaConfig
from app.integrations.shamela.exceptions import ShamelaError, ShamelaToolResultError
from app.integrations.shamela.schemas import DiscoveredToolInfo
from app.models.enums import SourceType
from app.retrieval.normalization import normalize_arabic_search_text

_EXTERNAL_ID_RE = re.compile(r"^(\d+):(\d+)$")

BeforeCall = Callable[[], Awaitable[None]]


def parse_external_id(external_id: str) -> tuple[int, int]:
    match = _EXTERNAL_ID_RE.match(external_id.strip())
    if not match:
        raise ValueError(f"Invalid Shamela external id '{external_id}' (expected 'book:page').")
    return int(match.group(1)), int(match.group(2))


def _text_of(entry: dict[str, Any]) -> str:
    text = entry.get("text")
    return text if isinstance(text, str) else ""


class ShamelaConnector:
    """Acquires Shamela pages through the official MCP server."""

    name = "shamela"
    provider = "shamela_mcp"
    source_type = SourceType.CLASSICAL_BOOK

    def __init__(
        self,
        client: ShamelaMCPClient | None = None,
        *,
        before_call: BeforeCall | None = None,
        discovery_date_to: int | None = None,
        request_timeout_sec: float = 20.0,
    ) -> None:
        if client is None:
            base = ShamelaConfig.from_settings()
            # Job-level retries with backoff replace in-call retries (keeps runs < 60s).
            client = ShamelaMCPClient(
                ShamelaConfig(
                    endpoint_url=base.endpoint_url,
                    enabled=base.enabled,
                    connect_timeout_sec=min(base.connect_timeout_sec, 10.0),
                    request_timeout_sec=min(base.request_timeout_sec, request_timeout_sec),
                    max_retries=0,
                    retry_backoff_sec=base.retry_backoff_sec,
                )
            )
        self._client = client
        self.before_call = before_call
        self.discovery_date_to = discovery_date_to
        self._tools: list[DiscoveredToolInfo] | None = None

    # ------------------------------------------------------------------ plumbing
    async def _call(self, tool: str, arguments: dict[str, Any]) -> dict[str, Any]:
        if self.before_call is not None:
            await self.before_call()
        return await self._client.call_tool(tool, arguments)

    async def _get_tools(self) -> list[DiscoveredToolInfo]:
        if self._tools is None:
            if self.before_call is not None:
                await self.before_call()
            self._tools = await self._client.list_tools()
        return self._tools

    async def _tool(self, kind: str) -> DiscoveredToolInfo:
        tools = [t for t in await self._get_tools() if t.read_only_hint is not False]

        def props(t: DiscoveredToolInfo) -> dict[str, Any]:
            return t.input_schema.get("properties", {}) or {}

        def required(t: DiscoveredToolInfo) -> list[str]:
            return list(t.input_schema.get("required") or [])

        for t in tools:
            p, r = props(t), required(t)
            is_scoped = "category_ids" in p and "book_ids" in p and ("queries" in p or "query" in p)
            if kind == "scoped" and is_scoped and "keywords" not in r:
                return t
            if kind == "find" and "keywords" in r:
                return t
            if kind == "open_many" and "pages" in r:
                return t
        raise ShamelaError(f"Shamela MCP does not expose a compatible '{kind}' tool.")

    # ------------------------------------------------------------------ discovery
    async def discover(
        self, subject: SubjectQuery, *, cursor: str | None = None, limit: int = 20
    ) -> DiscoveryPage:
        category_ids = [int(c) for c in subject.category_hints if str(c).isdigit()]
        keywords = [k for k in subject.keywords_ar if k.strip()]
        if not keywords:
            return DiscoveryPage(items=[])

        try:
            tool = await self._tool("scoped")
            strict = True
            args: dict[str, Any] = {"difficulty": "easy", "limit": max(1, min(limit, 20))}
            if len(keywords) == 1:
                args["query"] = keywords[0]
            else:
                args["queries"] = keywords
            if category_ids:
                args["category_ids"] = category_ids
            if self.discovery_date_to is not None and "date_to" in tool.input_schema.get("properties", {}):
                args["date_to"] = self.discovery_date_to
        except ShamelaError:
            tool = await self._tool("find")
            strict = False  # shamela_find treats category_ids as priority only
            args = {"keywords": keywords, "difficulty": "easy"}
            if category_ids:
                args["category_ids"] = category_ids
        if cursor:
            args["cursor"] = cursor

        try:
            payload = await self._call(tool.name, args)
        except ShamelaToolResultError as exc:
            if exc.error_code == "scope_conflict":
                return DiscoveryPage(items=[])
            raise

        madhhab = None
        if strict and len(category_ids) == 1:
            madhhab = SHAMELA_MADHHAB_CATEGORIES.get(category_ids[0])
        common = {
            "tool": tool.name,
            "category_ids": category_ids,
            "strict_category_scope": strict,
            "date_to": args.get("date_to"),
            "subject_key": subject.key,
        }
        items = self._refs_from_payload(payload, common=common, madhhab=madhhab, limit=limit)
        next_cursor = payload.get("next_cursor") if isinstance(payload.get("next_cursor"), str) else None
        return DiscoveryPage(items=items, next_cursor=next_cursor)

    def _refs_from_payload(
        self,
        payload: dict[str, Any],
        *,
        common: dict[str, Any],
        madhhab: str | None,
        limit: int,
        title_filter: Callable[[str | None], bool] | None = None,
    ) -> list[DiscoveredRef]:
        entries: list[dict[str, Any]] = []
        if isinstance(payload.get("results"), list):
            entries.extend(e for e in payload["results"] if isinstance(e, dict))
        layers = payload.get("layers")
        if isinstance(layers, list):
            for layer in layers:
                if isinstance(layer, dict) and isinstance(layer.get("results"), list):
                    entries.extend(e for e in layer["results"] if isinstance(e, dict))
        book_meta: dict[int, dict[str, Any]] = {}
        for e in entries:
            if isinstance(e.get("book_id"), int):
                book_meta.setdefault(e["book_id"], e)

        evidence = payload.get("evidence")
        sources = evidence.get("sources") if isinstance(evidence, dict) else None
        ordered: list[tuple[int, int, dict[str, Any]]] = []
        # Opened evidence pages first (the MCP's best pages), then remaining result pages.
        for src in sources if isinstance(sources, list) else []:
            if isinstance(src, dict) and isinstance(src.get("book_id"), int) and isinstance(src.get("page_id"), int):
                ordered.append((src["book_id"], src["page_id"], src))
        for e in entries:
            if isinstance(e.get("book_id"), int) and isinstance(e.get("page_id"), int):
                ordered.append((e["book_id"], e["page_id"], e))

        refs: list[DiscoveredRef] = []
        seen: set[str] = set()
        for book_id, page_id, entry in ordered:
            ext = f"{book_id}:{page_id}"
            if ext in seen:
                continue
            meta = book_meta.get(book_id, {})
            title = meta.get("title") if isinstance(meta.get("title"), str) else None
            citation = entry.get("citation") if isinstance(entry.get("citation"), dict) else {}
            cit_title, _vol, _page, url = _parse_citation_markdown(citation.get("markdown"))
            title = title or cit_title
            if title_filter is not None and not title_filter(title):
                continue
            seen.add(ext)
            author = meta.get("author") if isinstance(meta.get("author"), str) else None
            refs.append(
                DiscoveredRef(
                    connector=self.name,
                    external_id=ext,
                    title=title,
                    url=url or f"https://shamela.ws/book/{book_id}/{page_id}",
                    snippet=entry.get("preview") if isinstance(entry.get("preview"), str) else None,
                    book_external_id=str(book_id),
                    author_name=author,
                    madhhab_hint=madhhab,
                    raw_metadata={**common, "book_id": book_id, "page_id": page_id},
                )
            )
            if len(refs) >= limit:
                break
        return refs

    async def discover_kitab(self, citation: KitabCitation, *, limit: int = 3) -> list[DiscoveredRef]:
        """Search Shamela for a kitab cited by another connector (title match required)."""
        tool = await self._tool("find")
        props = tool.input_schema.get("properties", {})
        phrase = (citation.arabic_excerpt or citation.kitab_title).strip()[:200]
        args: dict[str, Any] = {"keywords": [phrase], "difficulty": "easy"}
        if "book_queries" in props:
            args["book_queries"] = [citation.kitab_title[:200]]
        if citation.author and "author_queries" in props:
            args["author_queries"] = [citation.author[:200]]
        payload = await self._call(tool.name, args)
        wanted = normalize_arabic_search_text(citation.kitab_title)

        def matches(title: str | None) -> bool:
            return bool(title) and wanted in normalize_arabic_search_text(title or "")

        return self._refs_from_payload(
            payload,
            common={"tool": tool.name, "cited_kitab": citation.kitab_title, "strict_category_scope": False},
            madhhab=None,
            limit=limit,
            title_filter=matches,
        )

    async def probe_death_year_bound(self, book_external_id: str, max_year_hijri: int) -> bool:
        """True if Shamela's catalog places the book's date (author death, Hijri) <= max_year.

        Uses the scoped search's date_to filter on the single book. The server answers
        'scope_conflict' when the book falls outside the date range.
        """
        tool = await self._tool("scoped")
        args = {
            "query": "قال",
            "book_ids": [int(book_external_id)],
            "date_to": int(max_year_hijri),
            "limit": 1,
            "difficulty": "easy",
        }
        try:
            await self._call(tool.name, args)
        except ShamelaToolResultError as exc:
            if exc.error_code == "scope_conflict":
                return False
            raise
        return True

    # ------------------------------------------------------------------ fetching
    async def fetch(self, external_id: str) -> AcquiredItem:
        results = await self.fetch_many([external_id])
        value = results[external_id]
        if isinstance(value, Exception):
            raise value
        return value

    async def fetch_many(self, external_ids: list[str]) -> dict[str, AcquiredItem | Exception]:
        """Fetch up to 4 pages per MCP call (body + footnotes = 8 open requests)."""
        tool = await self._tool("open_many")
        out: dict[str, AcquiredItem | Exception] = {}
        parsed: list[tuple[str, int, int]] = []
        for ext in external_ids:
            try:
                b, p = parse_external_id(ext)
                parsed.append((ext, b, p))
            except ValueError as exc:
                out[ext] = exc
        for i in range(0, len(parsed), 4):
            chunk = parsed[i : i + 4]
            pages: list[dict[str, Any]] = []
            for _ext, b, p in chunk:
                pages.append({"book_id": b, "page_id": p})
                pages.append({"book_id": b, "page_id": p, "field": "footnotes"})
            retrieved_at = datetime.now(UTC)
            try:
                payload = await self._call(
                    tool.name, {"pages": pages, "context": 0, "max_total_chars": 64000}
                )
            except Exception as exc:  # noqa: BLE001 - recorded per job
                for ext, _b, _p in chunk:
                    out[ext] = exc
                continue
            body: dict[tuple[int, int], dict[str, Any]] = {}
            notes: dict[tuple[int, int], dict[str, Any]] = {}
            for src in payload.get("sources") or []:
                if not isinstance(src, dict):
                    continue
                key = (src.get("book_id"), src.get("page_id"))
                target = notes if src.get("field") == "footnotes" else body
                target.setdefault(key, src)  # type: ignore[arg-type]
            for ext, b, p in chunk:
                src = body.get((b, p))
                if src is None:
                    out[ext] = ShamelaError(f"Shamela MCP did not return page {ext}.")
                    continue
                out[ext] = self._item_from_source(ext, b, p, src, notes.get((b, p)), tool.name, retrieved_at)
            await asyncio.sleep(0)
        return out

    def _item_from_source(
        self,
        ext: str,
        book_id: int,
        page_id: int,
        src: dict[str, Any],
        note_src: dict[str, Any] | None,
        tool_name: str,
        retrieved_at: datetime,
    ) -> AcquiredItem:
        citation = src.get("citation") if isinstance(src.get("citation"), dict) else {}
        md = citation.get("markdown") if isinstance(citation.get("markdown"), str) else None
        title, volume, page_label, url = _parse_citation_markdown(md)
        footnotes = _text_of(note_src) if note_src else ""
        truncated = bool(src.get("next_cursor") or src.get("cursor"))
        return AcquiredItem(
            connector=self.name,
            source_type=SourceType.CLASSICAL_BOOK,
            external_id=ext,
            original_text=_text_of(src),
            license_hint="unknown",
            title=title,
            book_title_arabic=title,
            # The Shamela digital edition of this book (its catalog id), not a print edition.
            edition_identifier=f"shamela-book-{book_id}",
            volume_number=volume,
            printed_page_label=page_label,
            page_numbers=(int(page_label),) if page_label and page_label.isdigit() else (),
            footnotes_text=footnotes if footnotes.strip() else None,
            source_url=url or f"https://shamela.ws/book/{book_id}/{page_id}",
            raw_metadata={
                "book_id": book_id,
                "page_id": page_id,
                "citation_markdown": md,
                "navigation": src.get("navigation"),
                "tool": tool_name,
                "truncated": truncated,
                "footnotes_requested": True,
                "footnotes_returned": note_src is not None,
                "retrieved_at": retrieved_at.isoformat(),
            },
        )
