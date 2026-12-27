"""PISS-KTB client tests: robots.txt, feed-only policy, rate limiting, retries (no network)."""

import asyncio

import httpx
import pytest

from app.integrations.piss_ktb import (
    PissKtbClient,
    PissKtbDisabledError,
    PissKtbNotFoundError,
    PissKtbRateLimitError,
    PissKtbRobotsDisallowedError,
    PissKtbSettings,
)
from app.integrations.piss_ktb.ratelimit import MinIntervalRateLimiter
from tests.test_piss_ktb_support import FakeSite, json_response, make_entry, make_feed


class FakeTime:
    def __init__(self) -> None:
        self.now = 1000.0
        self.sleeps: list[float] = []

    def clock(self) -> float:
        return self.now

    async def sleep(self, seconds: float) -> None:
        self.sleeps.append(seconds)
        self.now += seconds


def make_client(site: FakeSite, **overrides) -> tuple[PissKtbClient, FakeTime]:
    fake = FakeTime()
    settings = PissKtbSettings(**{"MIN_REQUEST_INTERVAL_SEC": 2.0, **overrides})
    limiter = MinIntervalRateLimiter(
        settings.MIN_REQUEST_INTERVAL_SEC, clock=fake.clock, sleep=fake.sleep
    )
    client = PissKtbClient(
        settings, transport=site.transport(), limiter=limiter, clock=fake.clock, sleep=fake.sleep
    )
    return client, fake


def test_search_path_refused_without_any_request() -> None:
    site = FakeSite()
    client, _ = make_client(site)
    with pytest.raises(PissKtbRobotsDisallowedError):
        asyncio.run(client.get_json("/search", {"q": "wudhu"}))
    with pytest.raises(PissKtbRobotsDisallowedError):
        asyncio.run(client.get_json("/search/label/Fiqih%20Shalat"))
    with pytest.raises(PissKtbRobotsDisallowedError):
        asyncio.run(client.get_post("https://www.piss-ktb.com/search?q=niat"))
    with pytest.raises(PissKtbRobotsDisallowedError):
        asyncio.run(client.check_allowed("https://evil.example/feeds/posts/default"))
    assert all(r.url.path != "/search" for r in site.requests)


def test_robots_enforced_and_cached() -> None:
    site = FakeSite()
    client, _ = make_client(site)
    asyncio.run(client.list_labels())
    asyncio.run(client.search("niat"))
    robots_fetches = [r for r in site.requests if r.url.path == "/robots.txt"]
    assert len(robots_fetches) == 1
    assert all(r.headers["User-Agent"].startswith("KyAI-Bot/0.1") for r in site.requests)

    blocked = FakeSite(robots="User-agent: *\nDisallow: /feeds/\n")
    blocked_client, _ = make_client(blocked)
    with pytest.raises(PissKtbRobotsDisallowedError):
        asyncio.run(blocked_client.list_labels())
    assert [r.url.path for r in blocked.requests] == ["/robots.txt"]


def test_robots_ttl_expiry_and_status_semantics() -> None:
    site = FakeSite()
    client, fake = make_client(site, ROBOTS_CACHE_TTL_SEC=100.0)
    asyncio.run(client.search("niat"))
    fake.now += 101
    asyncio.run(client.search("niat"))
    assert sum(r.url.path == "/robots.txt" for r in site.requests) == 2

    missing = FakeSite(robots="", robots_status=404)
    asyncio.run(make_client(missing)[0].search("niat"))  # 404 robots -> allowed
    broken = FakeSite(robots="", robots_status=500)
    with pytest.raises(PissKtbRobotsDisallowedError):  # 5xx robots -> disallow all
        asyncio.run(make_client(broken)[0].search("niat"))


def test_rate_limiter_spacing() -> None:
    fake = FakeTime()
    limiter = MinIntervalRateLimiter(2.0, clock=fake.clock, sleep=fake.sleep)

    async def run() -> list[float]:
        return [await limiter.acquire() for _ in range(4)]

    waits = asyncio.run(run())
    assert waits == [0.0, 2.0, 2.0, 2.0]
    fake.now += 10
    assert asyncio.run(limiter.acquire()) == 0.0


def test_client_requests_are_rate_limited() -> None:
    site = FakeSite()
    client, fake = make_client(site)
    asyncio.run(client.search("niat"))
    asyncio.run(client.list_by_label("Fiqih Shalat"))
    # robots + 2 feed requests => two enforced 2s gaps
    assert fake.sleeps == [2.0, 2.0]
    assert client.request_count == 3


def test_retry_on_429_honours_retry_after_then_gives_up() -> None:
    site = FakeSite()
    client, fake = make_client(
        site, MAX_RETRIES=2, RETRY_BACKOFF_SEC=1.0, MIN_REQUEST_INTERVAL_SEC=0
    )
    site.queue = [
        httpx.Response(429, headers={"Retry-After": "7"}),
        httpx.Response(503),
        json_response(make_feed([make_entry()], total=1)),
    ]
    page = asyncio.run(client.search("niat"))
    assert len(page.posts) == 1
    assert fake.sleeps == [7.0, 2.0]

    site.queue = [httpx.Response(429)] * 3
    with pytest.raises(PissKtbRateLimitError):
        asyncio.run(client.search("lain"))


def test_retry_after_is_capped() -> None:
    site = FakeSite()
    client, fake = make_client(
        site, MAX_RETRIES=1, MAX_RETRY_AFTER_SEC=30, MIN_REQUEST_INTERVAL_SEC=0
    )
    site.queue = [
        httpx.Response(429, headers={"Retry-After": "3600"}),
        json_response(make_feed([], total=0)),
    ]
    asyncio.run(client.search("niat"))
    assert fake.sleeps == [30.0]


def test_conditional_get_uses_etag_and_returns_cached_on_304() -> None:
    site = FakeSite()
    client, _ = make_client(site, MIN_REQUEST_INTERVAL_SEC=0)
    site.queue = [json_response(make_feed([make_entry()], total=1), ETag='"v1"')]
    first = asyncio.run(client.search("niat"))
    site.queue = [httpx.Response(304)]
    second = asyncio.run(client.search("niat"))
    assert site.requests[-1].headers["If-None-Match"] == '"v1"'
    assert first.posts[0].post_id == second.posts[0].post_id


def test_get_post_by_id_url_and_missing() -> None:
    site = FakeSite()
    client, _ = make_client(site, MIN_REQUEST_INTERVAL_SEC=0)
    by_id = asyncio.run(client.get_post("2222222222222222222"))
    assert by_id.title == "9002. SHALAT JAMAK"
    by_url = asyncio.run(client.get_post("https://www.piss-ktb.com/2026/01/9001.html"))
    assert by_url.post_id == "1111111111111111111"
    assert site.requests[-1].url.params["path"] == "/2026/01/9001.html"
    with pytest.raises(PissKtbNotFoundError):
        asyncio.run(client.get_post("3333333333333333333"))
    with pytest.raises(ValueError):
        client.resolve_post_ref("https://example.com/2026/01/x.html")


def test_label_listing_recent_and_clamping() -> None:
    site = FakeSite()
    client, _ = make_client(site, MIN_REQUEST_INTERVAL_SEC=0)
    labels, total = asyncio.run(client.feed_info())
    assert "Fiqih Thoharoh" in labels and total == 2
    page = asyncio.run(client.list_by_label("Fiqih Shalat", max_results=500))
    assert [p.post_id for p in page.posts] == ["2222222222222222222"]
    request = site.requests[-1]
    assert request.url.raw_path.startswith(b"/feeds/posts/default/-/Fiqih%20Shalat")
    assert request.url.params["max-results"] == "25"
    asyncio.run(client.recent(updated_min="2026-01-01T00:00:00+07:00", max_results=5))
    params = site.requests[-1].url.params
    assert params["orderby"] == "updated" and params["updated-min"] == "2026-01-01T00:00:00+07:00"


def test_disabled_client_makes_no_requests() -> None:
    site = FakeSite()
    client, _ = make_client(site, ENABLED=False)
    with pytest.raises(PissKtbDisabledError):
        asyncio.run(client.list_labels())
    assert site.requests == []
