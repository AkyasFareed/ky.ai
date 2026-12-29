"""Question-time source lookup: Shamela pages (ingested through curation) + PISS-KTB pointers.

- Shamela: when the local corpus has no evidence, search Shamela MCP with the Arabic
  search phrases from the classifier, and ingest the best pages through the exact same
  licence + integrity pipeline as scheduled acquisition. Only pages that pass become
  public ``auto_checked`` passages; the answer is then grounded on them.
- PISS-KTB: search the official Blogger feed for related bahtsul masail / Q&A posts and
  return POINTERS ONLY (title, link, date, labels, names of kitab they cite). Their text
  is never stored, quoted or summarised until the site grants written permission; the
  kitab they cite are queued so the matching Shamela pages are acquired later.
"""

from __future__ import annotations

import asyncio
import logging
import re
import time
from dataclasses import dataclass, field
from typing import Any, Protocol

from sqlalchemy.orm import Session

logger = logging.getLogger(__name__)

PISS_KTB_MAX_RESULTS = 3
EMBED_GRACE_SEC = 7.0


@dataclass
class LiveLookupResult:
    shamela: dict[str, Any] = field(default_factory=lambda: {"attempted": False, "reason": "skipped"})
    discussions: list[dict[str, Any]] = field(default_factory=list)
    piss_ktb_reason: str | None = None
    duration_ms: float = 0.0

    @property
    def imported(self) -> int:
        return int(self.shamela.get("imported") or 0)


class LiveLookup(Protocol):
    def run(
        self,
        *,
        queries_ar: tuple[str, ...],
        keywords_id: tuple[str, ...],
        search_shamela: bool,
        search_piss_ktb: bool,
        time_budget_sec: float,
        max_pages: int,
    ) -> LiveLookupResult: ...


_SPELLING = (
    (r"\b(sholat|salat|solat)\b", "shalat"),
    (r"\b(wudlu|wudu)\b", "wudhu"),
    # No leading \b: also unify prefixed verbs such as "mengqodho".
    (r"(qodho'?|qadla|qodlo|qada)\b", "qadha"),
    (r"\b(shaum|shiyam)\b", "puasa"),
    (r"\b(dzakat)\b", "zakat"),
    (r"\b(nikkah)\b", "nikah"),
    # Indonesian affixes on common fiqh verbs: membatalkan / pembatal / batalnya -> batal.
    (r"\b(?:mem|pem|di|ter)?batal(?:kan|nya)?\b", "batal"),
)


def _normalise(text: str) -> str:
    text = text.lower()
    for pattern, repl in _SPELLING:
        text = re.sub(pattern, repl, text)
    return text


def _is_on_topic(post: Any, keyword: str) -> bool:
    """Blogger search matches anywhere in the body; keep posts whose title or labels
    contain every significant word of the keyword (spelling variants unified)."""
    haystack = _normalise(
        " ".join([str(getattr(post, "title", "") or ""), *map(str, getattr(post, "labels", ()) or ())])
    )
    words = [w for w in _normalise(keyword).split() if len(w) >= 3]
    return bool(words) and all(w in haystack for w in words)


def _pointer(post: Any) -> dict[str, Any] | None:
    url = getattr(post, "url", None)
    title = getattr(post, "title", None)
    if not url or not title:
        return None
    published = getattr(post, "published_at", None)
    kitab = []
    for ref in getattr(post, "kitab_refs", ()) or ():
        name = (getattr(ref, "kitab_title", "") or "").strip()
        if name and name not in kitab:
            kitab.append(name[:120])
        if len(kitab) == 4:
            break
    return {
        "source": "piss_ktb",
        "title": str(title)[:300],
        "url": str(url),
        "published_at": published.isoformat() if published else None,
        "labels": [str(label)[:60] for label in (getattr(post, "labels", ()) or ())][:3],
        "cited_kitab": kitab,
    }


class DefaultLiveLookup:
    """Production implementation backed by the acquisition service and PISS-KTB client."""

    def __init__(self, db: Session, *, embedding_provider: Any | None = None) -> None:
        self._db = db
        self._embedding_provider = embedding_provider

    def run(
        self,
        *,
        queries_ar: tuple[str, ...],
        keywords_id: tuple[str, ...],
        search_shamela: bool,
        search_piss_ktb: bool,
        time_budget_sec: float,
        max_pages: int,
    ) -> LiveLookupResult:
        start = time.perf_counter()
        try:
            result = asyncio.run(
                self._run(queries_ar, keywords_id, search_shamela, search_piss_ktb, time_budget_sec, max_pages)
            )
        except Exception as exc:  # noqa: BLE001 - a lookup failure must never break answering
            logger.warning("Live lookup failed: %s", exc)
            self._db.rollback()
            result = LiveLookupResult(shamela={"attempted": search_shamela, "reason": "error"})
        result.duration_ms = round((time.perf_counter() - start) * 1000, 1)
        return result

    async def _run(
        self,
        queries_ar: tuple[str, ...],
        keywords_id: tuple[str, ...],
        search_shamela: bool,
        search_piss_ktb: bool,
        budget: float,
        max_pages: int,
    ) -> LiveLookupResult:
        from app.acquisition.service import AcquisitionService

        service = AcquisitionService(self._db, embedding_provider=self._embedding_provider)
        out = LiveLookupResult()
        deadline = time.monotonic() + budget

        async def shamela() -> dict[str, Any]:
            if not search_shamela:
                return {"attempted": False, "reason": "local_evidence_found"}
            try:
                # Fetching stops at the budget; embedding the pages just added may run a few
                # seconds past it, because without embeddings an Indonesian question cannot
                # find Arabic pages and the lookup would be wasted.
                return await asyncio.wait_for(
                    service.acquire_for_question(
                        queries_ar, max_pages=max_pages, deadline=deadline,
                        embed_deadline=deadline + EMBED_GRACE_SEC,
                    ),
                    timeout=budget + EMBED_GRACE_SEC + 1,
                )
            except TimeoutError:
                self._db.rollback()
                return {"attempted": True, "imported": 0, "reason": "time_budget"}
            except Exception as exc:  # noqa: BLE001 - e.g. Shamela "busy"; keep PISS-KTB results
                logger.warning("Live Shamela lookup failed: %s", exc)
                self._db.rollback()
                return {"attempted": True, "imported": 0, "reason": "source_busy"}

        async def piss() -> tuple[list[Any], str | None]:
            if not search_piss_ktb or not keywords_id:
                return [], "skipped"
            from app.integrations.piss_ktb.client import PissKtbClient

            client = PissKtbClient()
            # Blogger search needs every word to match, so try one keyword at a time
            # (most specific first) instead of one long query.
            # The first keyword is the most specific; a later one only if it is still specific
            # (two or more words), so "shalat" alone never pulls in unrelated shalat posts.
            candidates = [k for i, k in enumerate(keywords_id[:3]) if i == 0 or len(k.split()) >= 2]
            # Blogger matches exact words, so also try the root form ("membatalkan puasa"
            # -> "batal puasa"), which is how many PISS-KTB titles are written.
            for keyword in list(candidates):
                root = _normalise(keyword)
                if root != keyword.lower() and root not in candidates:
                    candidates.append(root)
            found: list[Any] = []
            seen: set[str] = set()
            for keyword in candidates[:4]:
                if len(found) >= PISS_KTB_MAX_RESULTS:
                    break
                try:
                    page = await asyncio.wait_for(
                        client.search(keyword, max_results=10),
                        timeout=min(budget, 6.0),
                    )
                except Exception as exc:  # noqa: BLE001
                    logger.info("PISS-KTB lookup failed: %s", exc)
                    return found, (None if found else "unavailable")
                for post in page.posts:
                    url = getattr(post, "url", None)
                    if url and url not in seen and _is_on_topic(post, keyword):
                        seen.add(url)
                        found.append(post)
            return found, None

        shamela_report, (posts, piss_reason) = await asyncio.gather(shamela(), piss())
        out.shamela = shamela_report
        out.piss_ktb_reason = piss_reason
        citations: list[Any] = []
        for post in posts:
            pointer = _pointer(post)
            if pointer is not None:
                out.discussions.append(pointer)
                citations.extend(getattr(post, "kitab_refs", ()) or ())
            if len(out.discussions) == PISS_KTB_MAX_RESULTS:
                break
        if citations:
            # Queue the kitab PISS-KTB cites so the scheduled pipeline acquires them later.
            try:
                from app.acquisition.connectors.base import KitabCitation

                service.enqueue_kitab_citations(
                    [KitabCitation(kitab_title=c.kitab_title, author=c.author, arabic_excerpt=None)
                     for c in citations[:8] if getattr(c, "kitab_title", None)],
                    subject_key=None,
                )
                self._db.commit()
            except Exception as exc:  # noqa: BLE001
                self._db.rollback()
                logger.info("Could not queue PISS-KTB kitab seeds: %s", exc)
        return out
