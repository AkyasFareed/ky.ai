"""Islamic AI backend application package."""

import time as _time
from contextvars import ContextVar

# Stamped when the package is first imported, before any heavy module loads.
PROCESS_STARTED_AT = _time.monotonic()

# Seconds the platform spent starting this process before the current request arrived.
# Non-zero only for the first request a process serves (the one that paid the cold start).
cold_start_sec_ctx: ContextVar[float] = ContextVar("cold_start_sec", default=0.0)
_cold_start_claimed = False


def claim_cold_start() -> float:
    """Return the start-up seconds for the first request of this process, else 0."""
    global _cold_start_claimed
    if _cold_start_claimed:
        return 0.0
    _cold_start_claimed = True
    return _time.monotonic() - PROCESS_STARTED_AT
