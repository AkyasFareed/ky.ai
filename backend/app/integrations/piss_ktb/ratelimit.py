"""Process-wide minimum-interval rate limiter (loop-agnostic)."""

import asyncio
import threading
import time
from collections.abc import Awaitable, Callable


class MinIntervalRateLimiter:
    """Guarantees at least ``min_interval`` seconds between acquisitions.

    Slots are reserved under a ``threading.Lock`` so the limiter is safe to share
    across event loops (e.g. repeated ``asyncio.run`` calls) and threads; the
    actual wait happens outside the lock with the injected async ``sleep``.
    """

    def __init__(
        self,
        min_interval: float,
        *,
        clock: Callable[[], float] = time.monotonic,
        sleep: Callable[[float], Awaitable[None]] = asyncio.sleep,
    ) -> None:
        self.min_interval = max(0.0, float(min_interval))
        self._clock = clock
        self._sleep = sleep
        self._lock = threading.Lock()
        self._next_slot: float | None = None

    def _reserve(self) -> float:
        with self._lock:
            now = self._clock()
            slot = now if self._next_slot is None else max(now, self._next_slot)
            self._next_slot = slot + self.min_interval
            return slot - now

    async def acquire(self) -> float:
        """Wait for the next slot; returns the seconds waited."""
        delay = self._reserve()
        if delay > 0:
            await self._sleep(delay)
        return delay


_SHARED: dict[tuple[str, float], MinIntervalRateLimiter] = {}
_SHARED_LOCK = threading.Lock()


def shared_limiter(host: str, min_interval: float) -> MinIntervalRateLimiter:
    """One limiter per (host, interval) per process."""
    key = (host.lower(), float(min_interval))
    with _SHARED_LOCK:
        limiter = _SHARED.get(key)
        if limiter is None:
            limiter = MinIntervalRateLimiter(min_interval)
            _SHARED[key] = limiter
        return limiter
