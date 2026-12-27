"""PISS-KTB community fiqh Q&A connector (official Blogger JSON feed only).

Acquires posts from https://www.piss-ktb.com/ through ``/feeds/`` (robots.txt
compliant, rate limited). It never decides licensing: every item carries
``license_hint="copyrighted_restricted"`` because the site states
"Copyright (c) PISS-KTB" and grants no redistribution rights.

Owner policy until written PISS-KTB permission exists: POINTER ONLY. ``original_text``
is kept for internal indexing / kitab-citation discovery; public surfaces may show
only the title + link to the original post, never the full text. ``raw_metadata``
carries ``usage_policy="pointer_only"`` and ``public_display="title_and_link_only"``.
"""

import re
from typing import Any

from app.acquisition.connectors.base import (
    AcquiredItem,
    DiscoveredRef,
    DiscoveryPage,
    KitabCitation,
    SubjectQuery,
)
from app.integrations.piss_ktb import ATTRIBUTION, PissKtbClient, PissPost
from app.models.enums import SourceType

_CURSOR_RE = re.compile(r"^s(\d+):(\d+)$")
_LABEL_PREFIXES = {"fiqih", "fiqh", "fikih", "fiqhi", "kajian", "ilmu"}
_MAX_LABELS = 2
_MAX_KEYWORDS = 4
_SNIPPET_CHARS = 240


def _fold(word: str) -> str:
    """Loose Indonesian transliteration key: thoharoh == thaharah == taharah."""
    word = re.sub(r"[^a-z]", "", word.casefold())
    for src, dst in (
        ("th", "t"),
        ("dh", "d"),
        ("dl", "d"),
        ("sh", "s"),
        ("sy", "s"),
        ("dz", "z"),
        ("kh", "k"),
        ("ts", "s"),
        ("o", "a"),
    ):
        word = word.replace(src, dst)
    return word.rstrip("ht")


def _label_key(label: str) -> tuple[str, ...]:
    words = [w for w in re.split(r"[\s\-_/&,]+", label.casefold()) if w]
    core = [w for w in words if w not in _LABEL_PREFIXES] or words
    return tuple(_fold(w) for w in core if _fold(w))


def match_labels(hints: list[str], labels: tuple[str, ...]) -> list[str]:
    """Map subject hints to existing feed labels (exact key match, precision first)."""
    matched: list[str] = []
    keyed = [(label, _label_key(label)) for label in labels]
    for hint in hints:
        hint_key = _label_key(hint)
        if not hint_key:
            continue
        for label, key in keyed:
            if label in matched:
                continue
            if key == hint_key or (len(hint_key) == 1 and len(key) == 1 and key[0] == hint_key[0]):
                matched.append(label)
    return matched


def _snippet(post: PissPost) -> str | None:
    base = post.question or post.answer or post.text
    if not base:
        return None
    flat = " ".join(base.split())
    return flat if len(flat) <= _SNIPPET_CHARS else flat[:_SNIPPET_CHARS].rstrip() + "…"


class PissKtbConnector:
    """``SourceConnector`` implementation for PISS-KTB."""

    name = "piss_ktb"

    def __init__(self, client: PissKtbClient | None = None) -> None:
        self.client = client or PissKtbClient()

    async def _streams(self, subject: SubjectQuery) -> list[tuple[str | None, str | None]]:
        labels = await self.client.list_labels()
        hints = [*subject.category_hints, subject.key, subject.label_id]
        matched = match_labels([h for h in hints if h], labels)[:_MAX_LABELS]
        keywords: list[str] = []
        for kw in (*subject.keywords_id, *subject.keywords_ar):
            kw = kw.strip()
            if kw and kw not in keywords:
                keywords.append(kw)
        keywords = keywords[:_MAX_KEYWORDS]

        streams: list[tuple[str | None, str | None]] = []
        for label in matched:
            if keywords:
                streams.extend((label, kw) for kw in keywords[:2])
            else:
                streams.append((label, None))
        streams.extend((None, kw) for kw in keywords)
        if not streams:
            fallback = (subject.label_id or subject.key).strip()
            if fallback:
                streams.append((None, fallback))
        return streams

    async def discover(
        self, subject: SubjectQuery, *, cursor: str | None = None, limit: int = 20
    ) -> DiscoveryPage:
        limit = max(1, int(limit))
        stream_idx, start = 0, 1
        if cursor:
            match = _CURSOR_RE.match(cursor)
            if not match:
                raise ValueError(f"Invalid PISS-KTB discovery cursor: {cursor!r}")
            stream_idx, start = int(match.group(1)), max(1, int(match.group(2)))

        streams = await self._streams(subject)
        items: list[DiscoveredRef] = []
        seen: set[str] = set()
        while stream_idx < len(streams) and len(items) < limit:
            label, query = streams[stream_idx]
            batch = min(limit - len(items), self.client.settings.MAX_RESULTS_LIMIT)
            if query:
                page = await self.client.search(
                    query, label=label, max_results=batch, start_index=start
                )
            else:
                assert label is not None
                page = await self.client.list_by_label(label, max_results=batch, start_index=start)
            for post in page.posts:
                if post.post_id in seen:
                    continue
                seen.add(post.post_id)
                items.append(
                    DiscoveredRef(
                        connector=self.name,
                        external_id=post.post_id,
                        title=post.title,
                        url=post.url,
                        updated_at=post.updated_at,
                        snippet=_snippet(post),
                    )
                )
            if page.next_start_index and page.posts:
                start = page.next_start_index
                if len(items) >= limit:
                    break
            else:
                stream_idx, start = stream_idx + 1, 1

        next_cursor = f"s{stream_idx}:{start}" if stream_idx < len(streams) else None
        return DiscoveryPage(items=items, next_cursor=next_cursor)

    async def fetch(self, external_id: str) -> AcquiredItem:
        post = await self.client.get_post(external_id)
        return self.to_acquired_item(post)

    def to_acquired_item(self, post: PissPost) -> AcquiredItem:
        cited = tuple(
            KitabCitation(
                kitab_title=ref.kitab_title,
                author=ref.author,
                volume=ref.volume,
                page=ref.page,
                arabic_excerpt=ref.arabic_excerpt,
            )
            for ref in post.kitab_refs
        )
        raw: dict[str, Any] = {
            "site": "piss-ktb.com",
            "blogger_post_id": post.post_id,
            "attribution": dict(ATTRIBUTION),
            "access_method": "blogger_json_feed",
            "usage_policy": "pointer_only",
            "public_display": "title_and_link_only",
            "full_text_public_display_allowed": False,
            # original_text = HTML rendered to text + privacy redaction; Arabic untouched.
            "text_transform": "html_to_text+privacy_redaction",
            "redaction_count": post.redaction_count,
            "has_question_section": post.question is not None,
            "has_answer_section": post.answer is not None,
            "arabic_segment_count": len(post.arabic_segments),
            "kitab_ref_patterns": [ref.pattern for ref in post.kitab_refs],
            "origin_link_removed": post.has_origin_link,
        }
        return AcquiredItem(
            connector=self.name,
            source_type=SourceType.COMMUNITY_QA,
            external_id=post.post_id,
            original_text=post.text,
            license_hint="copyrighted_restricted",
            title=post.title,
            author_name=post.author,
            source_url=post.url,
            published_at=post.published_at,
            updated_at=post.updated_at,
            categories=post.labels,
            madhhab_hint=post.madhhab_hint,
            cited_kitab=cited,
            raw_metadata=raw,
        )
