"""Plain data structures produced by the PISS-KTB parser and client."""

from dataclasses import dataclass, field
from datetime import datetime
from typing import Any


@dataclass(frozen=True)
class KitabRef:
    """A heuristically extracted kitab reference (mirrors acquisition KitabCitation)."""

    kitab_title: str
    author: str | None = None
    volume: str | None = None
    page: str | None = None
    arabic_excerpt: str | None = None
    # Which heuristic matched (for auditing extraction quality).
    pattern: str = ""

    def as_dict(self) -> dict[str, Any]:
        return {
            "kitab_title": self.kitab_title,
            "author": self.author,
            "volume": self.volume,
            "page": self.page,
            "arabic_excerpt": self.arabic_excerpt,
            "pattern": self.pattern,
        }


@dataclass(frozen=True)
class PissPost:
    """One parsed PISS-KTB Q&A post. Missing feed fields stay ``None``."""

    post_id: str
    title: str | None
    url: str | None
    published_at: datetime | None
    updated_at: datetime | None
    labels: tuple[str, ...]
    author: str | None
    question: str | None
    answer: str | None
    text: str
    arabic_segments: tuple[str, ...] = ()
    kitab_refs: tuple[KitabRef, ...] = ()
    madhhab_hint: str | None = None
    redaction_count: int = 0
    has_origin_link: bool = False
    metadata: dict[str, Any] = field(default_factory=dict)

    def as_dict(self, *, include_text: bool = True) -> dict[str, Any]:
        data: dict[str, Any] = {
            "post_id": self.post_id,
            "title": self.title,
            "url": self.url,
            "published_at": self.published_at.isoformat() if self.published_at else None,
            "updated_at": self.updated_at.isoformat() if self.updated_at else None,
            "labels": list(self.labels),
            "author": self.author,
            "madhhab_hint": self.madhhab_hint,
            "kitab_refs": [ref.as_dict() for ref in self.kitab_refs],
        }
        if include_text:
            data["question"] = self.question
            data["answer"] = self.answer
            data["arabic_segments"] = list(self.arabic_segments)
        return data


@dataclass(frozen=True)
class FeedPage:
    """A page of feed results."""

    posts: tuple[PissPost, ...]
    total_results: int | None
    start_index: int
    items_per_page: int
    next_start_index: int | None
