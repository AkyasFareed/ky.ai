"""robots.txt fetching, caching and enforcement."""

import time
from collections.abc import Callable
from dataclasses import dataclass
from urllib.robotparser import RobotFileParser


@dataclass
class RobotsPolicy:
    """A parsed robots.txt snapshot."""

    parser: RobotFileParser | None
    fetched_at: float
    # "parsed" (2xx), "allow_all" (4xx: no robots file), "disallow_all" (5xx/network)
    mode: str

    def allows(self, user_agent: str, url: str) -> bool:
        if self.mode == "allow_all":
            return True
        if self.mode == "disallow_all" or self.parser is None:
            return False
        return self.parser.can_fetch(user_agent, url)


def parse_robots(text: str, *, fetched_at: float) -> RobotsPolicy:
    parser = RobotFileParser()
    parser.parse(text.splitlines())
    return RobotsPolicy(parser=parser, fetched_at=fetched_at, mode="parsed")


def policy_for_status(status_code: int, text: str, *, fetched_at: float) -> RobotsPolicy:
    """Map a robots.txt HTTP response to a policy (RFC 9309 semantics)."""
    if 200 <= status_code < 300:
        return parse_robots(text, fetched_at=fetched_at)
    if 400 <= status_code < 500:
        return RobotsPolicy(parser=None, fetched_at=fetched_at, mode="allow_all")
    return RobotsPolicy(parser=None, fetched_at=fetched_at, mode="disallow_all")


class RobotsCache:
    """Holds one policy with a TTL; a ``disallow_all`` result is retried sooner."""

    def __init__(self, ttl_sec: float, *, clock: Callable[[], float] = time.monotonic) -> None:
        self.ttl_sec = ttl_sec
        self._clock = clock
        self._policy: RobotsPolicy | None = None

    def get(self) -> RobotsPolicy | None:
        if self._policy is None:
            return None
        ttl = self.ttl_sec if self._policy.mode != "disallow_all" else min(self.ttl_sec, 300.0)
        if self._clock() - self._policy.fetched_at > ttl:
            return None
        return self._policy

    def set(self, policy: RobotsPolicy) -> None:
        self._policy = policy

    def now(self) -> float:
        return self._clock()
