"""Lightweight thread-safe in-process operational metrics registry."""

import threading
from typing import Any


class MetricsRegistry:
    """Tracks request counts, HTTP errors, auth failures, and domain latencies."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self.reset()

    def reset(self) -> None:
        with self._lock:
            self._requests_total = 0
            self._errors_4xx = 0
            self._errors_5xx = 0
            self._auth_failures = 0
            self._rate_limited_total = 0
            self._timeouts_total = 0
            self._domain_counts: dict[str, int] = {
                "retrieval": 0,
                "answers": 0,
                "ingestion": 0,
                "references": 0,
            }
            self._domain_latency_sum_ms: dict[str, float] = {
                "retrieval": 0.0,
                "answers": 0.0,
                "ingestion": 0.0,
                "references": 0.0,
            }
            self._total_latency_sum_ms = 0.0

    def record_request(self, *, path: str, status_code: int, latency_ms: float) -> None:
        with self._lock:
            self._requests_total += 1
            self._total_latency_sum_ms += latency_ms
            if 400 <= status_code < 500:
                self._errors_4xx += 1
            elif status_code >= 500:
                self._errors_5xx += 1

            domain: str | None = None
            if "/retrieval/" in path:
                domain = "retrieval"
            elif "/answers/" in path:
                domain = "answers"
            elif "/admin/ingestion" in path:
                domain = "ingestion"
            elif "/references/" in path:
                domain = "references"

            if domain is not None:
                self._domain_counts[domain] += 1
                self._domain_latency_sum_ms[domain] += latency_ms

    def record_auth_failure(self) -> None:
        with self._lock:
            self._auth_failures += 1

    def record_rate_limited(self) -> None:
        with self._lock:
            self._rate_limited_total += 1

    def record_timeout(self) -> None:
        with self._lock:
            self._timeouts_total += 1

    def snapshot(self) -> dict[str, Any]:
        with self._lock:
            avg_total = (
                round(self._total_latency_sum_ms / self._requests_total, 2)
                if self._requests_total
                else 0.0
            )
            domains: dict[str, dict[str, float | int]] = {}
            for name, count in self._domain_counts.items():
                avg_ms = round(self._domain_latency_sum_ms[name] / count, 2) if count else 0.0
                domains[name] = {"count": count, "avg_latency_ms": avg_ms}

            return {
                "requests_total": self._requests_total,
                "errors_4xx": self._errors_4xx,
                "errors_5xx": self._errors_5xx,
                "auth_failures": self._auth_failures,
                "rate_limited_total": self._rate_limited_total,
                "timeouts_total": self._timeouts_total,
                "avg_latency_ms": avg_total,
                "domains": domains,
            }


metrics_registry = MetricsRegistry()
