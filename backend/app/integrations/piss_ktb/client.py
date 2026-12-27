"""Polite async client for the official PISS-KTB Blogger JSON feed.

Access policy:
- Only ``/feeds/...`` paths (the official Blogger feed API) and ``/robots.txt``
  are ever requested. HTML pages and ``/search`` are never fetched.
- robots.txt is fetched, cached (default 24h) and enforced for every request.
- At most one request per ``MIN_REQUEST_INTERVAL_SEC`` per process and host.
- Bounded retries with exponential backoff; 429/503 honour ``Retry-After``
  (capped). Conditional requests (ETag / If-Modified-Since) are used for
  repeated URLs, and ``updated-min`` for incremental listings.
"""

import asyncio
import logging
import re
import time
from collections import OrderedDict
from collections.abc import Awaitable, Callable
from datetime import datetime
from email.utils import parsedate_to_datetime
from typing import Any
from urllib.parse import quote, urlsplit

import httpx

from .config import PissKtbSettings, get_piss_ktb_settings
from .exceptions import (
    PissKtbDisabledError,
    PissKtbError,
    PissKtbNotFoundError,
    PissKtbRateLimitError,
    PissKtbRobotsDisallowedError,
    PissKtbUnavailableError,
)
from .models import FeedPage, PissPost
from .parser import parse_entry
from .ratelimit import MinIntervalRateLimiter, shared_limiter
from .robots import RobotsCache, RobotsPolicy, policy_for_status

logger = logging.getLogger(__name__)

_ROBOTS_AGENT = "KyAI-Bot"
_FEED_PREFIX = "/feeds/"
_CACHE_MAX = 256
_LABEL_TTL_SEC = 6 * 3600.0


def _blogger_ts(value: datetime | str) -> str:
    if isinstance(value, datetime):
        return value.isoformat(timespec="seconds")
    datetime.fromisoformat(value)  # validate, raises ValueError
    return value


class PissKtbClient:
    """Read-only client. Safe to reuse across ``asyncio.run`` calls."""

    def __init__(
        self,
        settings: PissKtbSettings | None = None,
        *,
        transport: httpx.AsyncBaseTransport | None = None,
        limiter: MinIntervalRateLimiter | None = None,
        clock: Callable[[], float] = time.monotonic,
        sleep: Callable[[float], Awaitable[None]] = asyncio.sleep,
    ) -> None:
        self.settings = settings or get_piss_ktb_settings()
        self._base = self.settings.base_url
        self._host = urlsplit(self._base).netloc.lower()
        self._transport = transport
        self._limiter = limiter or shared_limiter(
            self._host, self.settings.MIN_REQUEST_INTERVAL_SEC
        )
        self._clock = clock
        self._sleep = sleep
        self._robots = RobotsCache(self.settings.ROBOTS_CACHE_TTL_SEC, clock=clock)
        self._conditional: OrderedDict[str, tuple[str | None, str | None, Any]] = OrderedDict()
        self._labels: tuple[float, tuple[str, ...], int | None] | None = None
        self.request_count = 0

    # ------------------------------------------------------------------ HTTP

    def _http(self) -> httpx.AsyncClient:
        timeout = httpx.Timeout(
            self.settings.REQUEST_TIMEOUT_SEC, connect=self.settings.CONNECT_TIMEOUT_SEC
        )
        return httpx.AsyncClient(
            transport=self._transport,
            timeout=timeout,
            follow_redirects=False,
            headers={"User-Agent": self.settings.USER_AGENT, "Accept": "application/json"},
        )

    async def _send(self, url: str, headers: dict[str, str] | None = None) -> httpx.Response:
        await self._limiter.acquire()
        self.request_count += 1
        async with self._http() as http:
            return await http.get(url, headers=headers or {})

    async def _robots_policy(self) -> RobotsPolicy:
        cached = self._robots.get()
        if cached is not None:
            return cached
        url = f"{self._base}/robots.txt"
        try:
            response = await self._send(url)
            policy = policy_for_status(
                response.status_code, response.text, fetched_at=self._robots.now()
            )
        except httpx.HTTPError as exc:
            logger.warning("PISS-KTB robots.txt fetch failed: %s", exc)
            policy = RobotsPolicy(parser=None, fetched_at=self._robots.now(), mode="disallow_all")
        self._robots.set(policy)
        return policy

    async def check_allowed(self, url: str) -> None:
        """Raise unless ``url`` is a feed URL on the configured host allowed by robots."""
        parts = urlsplit(url)
        if parts.netloc.lower() != self._host:
            raise PissKtbRobotsDisallowedError(f"Refusing off-site URL: {parts.netloc}")
        if not parts.path.startswith(_FEED_PREFIX):
            raise PissKtbRobotsDisallowedError(
                f"Refusing non-feed path {parts.path!r}: only the official /feeds/ API is used."
            )
        policy = await self._robots_policy()
        if not policy.allows(_ROBOTS_AGENT, url) or not policy.allows(
            self.settings.USER_AGENT, url
        ):
            raise PissKtbRobotsDisallowedError(f"robots.txt disallows {parts.path!r}")

    def _retry_delay(self, attempt: int, response: httpx.Response | None) -> float:
        delay = self.settings.RETRY_BACKOFF_SEC * (2 ** (attempt - 1))
        if response is not None:
            retry_after = response.headers.get("Retry-After")
            if retry_after:
                parsed: float | None = None
                if retry_after.strip().isdigit():
                    parsed = float(retry_after.strip())
                else:
                    try:
                        when = parsedate_to_datetime(retry_after)
                        parsed = max(0.0, when.timestamp() - time.time())
                    except (TypeError, ValueError):
                        parsed = None
                if parsed is not None:
                    delay = max(delay, parsed)
        return min(delay, self.settings.MAX_RETRY_AFTER_SEC)

    async def get_json(self, path: str, params: dict[str, Any] | None = None) -> dict[str, Any]:
        """GET a feed path as JSON with robots, rate limit, retries and conditional cache."""
        if not self.settings.ENABLED:
            raise PissKtbDisabledError("PISS-KTB integration is disabled (PISS_KTB_ENABLED).")
        query = {"alt": "json", **(params or {})}
        url = str(httpx.URL(f"{self._base}{path}", params=query))
        await self.check_allowed(url)

        cached = self._conditional.get(url)
        headers: dict[str, str] = {}
        if cached:
            etag, last_modified, _ = cached
            if etag:
                headers["If-None-Match"] = etag
            if last_modified:
                headers["If-Modified-Since"] = last_modified

        attempts = self.settings.MAX_RETRIES + 1
        last_error: PissKtbError | None = None
        for attempt in range(1, attempts + 1):
            response: httpx.Response | None = None
            try:
                response = await self._send(url, headers)
            except httpx.TimeoutException as exc:
                last_error = PissKtbUnavailableError(f"Timeout fetching PISS-KTB feed: {exc}")
            except httpx.HTTPError as exc:
                last_error = PissKtbUnavailableError(f"Network error fetching PISS-KTB feed: {exc}")
            else:
                status = response.status_code
                if status == 304 and cached:
                    self._conditional.move_to_end(url)
                    return cached[2]
                if 200 <= status < 300:
                    try:
                        payload = response.json()
                    except ValueError as exc:
                        raise PissKtbError("PISS-KTB feed returned invalid JSON") from exc
                    self._remember(url, response, payload)
                    return payload
                if status == 404:
                    raise PissKtbNotFoundError(f"Not found in PISS-KTB feed: {path}")
                if status in (429, 503):
                    last_error = PissKtbRateLimitError(f"PISS-KTB feed answered HTTP {status}")
                elif status >= 500:
                    last_error = PissKtbUnavailableError(f"PISS-KTB feed answered HTTP {status}")
                elif 300 <= status < 400:
                    raise PissKtbError(
                        f"Unexpected redirect to {response.headers.get('Location')!r}; not followed."
                    )
                else:
                    raise PissKtbError(f"PISS-KTB feed answered HTTP {status}")
            if attempt < attempts:
                delay = self._retry_delay(attempt, response)
                logger.warning(
                    "PISS-KTB request failed (%s); retry %s/%s in %.1fs",
                    last_error,
                    attempt,
                    attempts - 1,
                    delay,
                )
                await self._sleep(delay)
        assert last_error is not None
        raise last_error

    def _remember(self, url: str, response: httpx.Response, payload: Any) -> None:
        etag = response.headers.get("ETag")
        last_modified = response.headers.get("Last-Modified")
        if not etag and not last_modified:
            return
        self._conditional[url] = (etag, last_modified, payload)
        self._conditional.move_to_end(url)
        while len(self._conditional) > _CACHE_MAX:
            self._conditional.popitem(last=False)

    # ------------------------------------------------------------- Helpers

    def _clamp(self, max_results: int) -> int:
        return max(1, min(int(max_results), self.settings.MAX_RESULTS_LIMIT))

    def _page(self, data: dict[str, Any], start_index: int) -> FeedPage:
        feed = data.get("feed") or {}
        entries = feed.get("entry") or []
        posts: list[PissPost] = []
        for entry in entries:
            try:
                posts.append(parse_entry(entry, admin_names=self.settings.ADMIN_AUTHOR_NAMES))
            except ValueError:
                logger.warning("Skipping PISS-KTB feed entry without post id")
        total_raw = (feed.get("openSearch$totalResults") or {}).get("$t")
        total = int(total_raw) if total_raw and str(total_raw).isdigit() else None
        per_page_raw = (feed.get("openSearch$itemsPerPage") or {}).get("$t")
        per_page = int(per_page_raw) if per_page_raw and str(per_page_raw).isdigit() else len(posts)
        has_next = any(link.get("rel") == "next" for link in feed.get("link") or [])
        next_index = start_index + len(entries) if has_next and entries else None
        return FeedPage(
            posts=tuple(posts),
            total_results=total,
            start_index=start_index,
            items_per_page=per_page,
            next_start_index=next_index,
        )

    @staticmethod
    def _label_path(label: str | None, kind: str = "default") -> str:
        base = f"/feeds/posts/{kind}"
        if label:
            return f"{base}/-/{quote(label.strip(), safe='')}"
        return base

    # ------------------------------------------------------------------ API

    async def feed_info(self) -> tuple[tuple[str, ...], int | None]:
        """(labels from the feed's category list, total post count). Cached 6h."""
        if self._labels and self._clock() - self._labels[0] < _LABEL_TTL_SEC:
            return self._labels[1], self._labels[2]
        data = await self.get_json("/feeds/posts/summary", {"max-results": 1})
        feed = data.get("feed") or {}
        labels = tuple(
            str(c["term"])
            for c in feed.get("category") or []
            if isinstance(c, dict) and c.get("term")
        )
        total_raw = (feed.get("openSearch$totalResults") or {}).get("$t")
        total = int(total_raw) if total_raw and str(total_raw).isdigit() else None
        self._labels = (self._clock(), labels, total)
        return labels, total

    async def list_labels(self) -> tuple[str, ...]:
        labels, _ = await self.feed_info()
        return labels

    async def list_by_label(
        self, label: str, *, max_results: int = 10, start_index: int = 1
    ) -> FeedPage:
        if not label or not label.strip():
            raise ValueError("label is required")
        start = max(1, int(start_index))
        data = await self.get_json(
            self._label_path(label),
            {"max-results": self._clamp(max_results), "start-index": start},
        )
        return self._page(data, start)

    async def search(
        self,
        query: str,
        *,
        label: str | None = None,
        max_results: int = 10,
        start_index: int = 1,
    ) -> FeedPage:
        query = (query or "").strip()
        if not query:
            raise ValueError("query is required")
        if len(query) > 200:
            raise ValueError("query too long (max 200 characters)")
        start = max(1, int(start_index))
        data = await self.get_json(
            self._label_path(label),
            {"q": query, "max-results": self._clamp(max_results), "start-index": start},
        )
        return self._page(data, start)

    async def recent(
        self,
        *,
        updated_min: datetime | str | None = None,
        max_results: int = 10,
        start_index: int = 1,
    ) -> FeedPage:
        """Most recently updated posts; ``updated_min`` enables incremental sync."""
        start = max(1, int(start_index))
        params: dict[str, Any] = {
            "orderby": "updated",
            "max-results": self._clamp(max_results),
            "start-index": start,
        }
        if updated_min is not None:
            params["updated-min"] = _blogger_ts(updated_min)
        data = await self.get_json("/feeds/posts/default", params)
        return self._page(data, start)

    def resolve_post_ref(self, post_id_or_url: str) -> tuple[str, str]:
        """Classify a reference as ('id', '<digits>') or ('path', '/yyyy/mm/x.html')."""
        ref = (post_id_or_url or "").strip()
        match = re.fullmatch(r"(?:tag:blogger\.com,1999:blog-\d+\.post-)?(\d{5,25})", ref)
        if match:
            return "id", match.group(1)
        parts = urlsplit(ref if "://" in ref else f"https://{ref}")
        host = parts.netloc.lower()
        allowed_hosts = {self._host, self._host.removeprefix("www."), f"www.{self._host}"}
        if host not in allowed_hosts:
            raise ValueError("Not a PISS-KTB post URL or Blogger post id")
        if not re.fullmatch(r"/\d{4}/\d{2}/[A-Za-z0-9_\-.%]+\.html", parts.path):
            raise PissKtbRobotsDisallowedError(
                f"Refusing {parts.path!r}: only post permalinks (/yyyy/mm/*.html) are resolvable."
            )
        return "path", parts.path

    async def get_post(self, post_id_or_url: str) -> PissPost:
        """Fetch one post via the feed (by Blogger id, or by permalink via ``path=``)."""
        kind, value = self.resolve_post_ref(post_id_or_url)
        if kind == "id":
            data = await self.get_json(f"/feeds/posts/default/{value}")
            entry = data.get("entry")
            if not entry:
                raise PissKtbNotFoundError(f"PISS-KTB post {value} not found")
        else:
            data = await self.get_json("/feeds/posts/default", {"path": value})
            entries = (data.get("feed") or {}).get("entry") or []
            if not entries:
                raise PissKtbNotFoundError(f"PISS-KTB post {value} not found")
            entry = entries[0]
        return parse_entry(entry, admin_names=self.settings.ADMIN_AUTHOR_NAMES)
