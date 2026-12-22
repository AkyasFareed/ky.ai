"""Production hardening HTTP middleware: rate limiting, timeouts, security headers, metrics."""

import asyncio
import math
import threading
import time
from collections import deque

from fastapi import FastAPI, Request, Response
from fastapi.responses import JSONResponse

from app.core.config import Settings
from app.core.logging import request_id_ctx
from app.core.metrics import metrics_registry

_WRITE_METHODS = frozenset({"POST", "PUT", "PATCH", "DELETE"})
_RATE_LIMIT_EXEMPT_PATHS = frozenset({"/health", "/health/db", "/api/v1/health", "/api/v1/health/db"})

SECURITY_HEADERS: dict[str, str] = {
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Referrer-Policy": "strict-origin-when-cross-origin",
    "Permissions-Policy": "camera=(), microphone=(), geolocation=()",
}


class SlidingWindowRateLimiter:
    """Thread-safe in-memory 60-second sliding-window rate limiter per client IP & bucket."""

    def __init__(self, *, read_rpm: int, write_rpm: int, window_sec: float = 60.0) -> None:
        self._read_rpm = read_rpm
        self._write_rpm = write_rpm
        self._window_sec = window_sec
        self._lock = threading.Lock()
        self._buckets: dict[tuple[str, str], deque[float]] = {}

    def check(self, client_id: str, method: str) -> tuple[bool, int]:
        """Return (allowed, retry_after_seconds)."""
        is_write = method.upper() in _WRITE_METHODS
        bucket_type = "write" if is_write else "read"
        limit = self._write_rpm if is_write else self._read_rpm
        now = time.monotonic()
        cutoff = now - self._window_sec
        key = (client_id, bucket_type)

        with self._lock:
            timestamps = self._buckets.setdefault(key, deque())
            while timestamps and timestamps[0] <= cutoff:
                timestamps.popleft()

            if len(timestamps) >= limit:
                oldest = timestamps[0]
                retry_after = max(1, math.ceil((oldest + self._window_sec) - now))
                return False, retry_after

            timestamps.append(now)
            return True, 0


def _client_identifier(request: Request) -> str:
    forwarded = request.headers.get("X-Forwarded-For")
    if forwarded:
        first_ip = forwarded.split(",", 1)[0].strip()
        if first_ip:
            return first_ip
    if request.client and request.client.host:
        return request.client.host
    return "unknown"


def register_production_middleware(application: FastAPI, settings: Settings) -> None:
    """Register security headers, rate limiting, request timeout, and metrics recording."""
    limiter = SlidingWindowRateLimiter(
        read_rpm=settings.RATE_LIMIT_REQUESTS_PER_MINUTE,
        write_rpm=settings.RATE_LIMIT_WRITE_PER_MINUTE,
    )

    @application.middleware("http")
    async def production_hardening_middleware(request: Request, call_next) -> Response:
        start = time.perf_counter()
        path = request.url.path

        # 1. Sliding-window rate limiting (exempts health probes and disabled by default in test)
        if settings.rate_limit_active and path not in _RATE_LIMIT_EXEMPT_PATHS:
            allowed, retry_after = limiter.check(_client_identifier(request), request.method)
            if not allowed:
                metrics_registry.record_rate_limited()
                latency_ms = round((time.perf_counter() - start) * 1000, 2)
                metrics_registry.record_request(path=path, status_code=429, latency_ms=latency_ms)
                resp = JSONResponse(
                    status_code=429,
                    content={
                        "error": {
                            "code": "rate_limit_exceeded",
                            "message": "Too many requests. Please retry after the cooldown period.",
                            "request_id": request_id_ctx.get(),
                        }
                    },
                    headers={"Retry-After": str(retry_after), **SECURITY_HEADERS},
                )
                return resp

        # 2. Request timeout guard
        try:
            response = await asyncio.wait_for(
                call_next(request),
                timeout=settings.REQUEST_TIMEOUT_SECONDS,
            )
        except TimeoutError:
            metrics_registry.record_timeout()
            latency_ms = round((time.perf_counter() - start) * 1000, 2)
            metrics_registry.record_request(path=path, status_code=504, latency_ms=latency_ms)
            return JSONResponse(
                status_code=504,
                content={
                    "error": {
                        "code": "gateway_timeout",
                        "message": "The request exceeded the server timeout limit.",
                        "request_id": request_id_ctx.get(),
                    }
                },
                headers=dict(SECURITY_HEADERS),
            )

        # 3. Security headers & metrics recording
        for header_name, header_val in SECURITY_HEADERS.items():
            response.headers.setdefault(header_name, header_val)

        latency_ms = round((time.perf_counter() - start) * 1000, 2)
        metrics_registry.record_request(
            path=path,
            status_code=response.status_code,
            latency_ms=latency_ms,
        )
        return response
