"""Health and progress metrics for the Redis queue worker."""

from __future__ import annotations

import time
from typing import Protocol, TypedDict

from redis.exceptions import RedisError

from .metrics import DEFAULT_WORKER_METRICS, WorkerMetrics, snapshot
from .queue import DEFAULT_DEAD_LETTER_QUEUE, PROCESSED_COUNT_KEY

_last_error_ts: float | None = None


class HealthRedisClient(Protocol):
    """Redis operations required by the health probe."""

    def ping(self) -> bool:
        """Check that Redis can answer a request."""

    def get(self, name: str) -> str | None:
        """Read a string value or return ``None`` when the key is absent."""

    def llen(self, name: str) -> int:
        """Return the length of a Redis list."""


class HealthStatus(TypedDict):
    """Stable shape returned by :func:`health_check`."""

    ok: bool
    processed_count: int | None
    dead_letter_depth: int | None
    last_error_ts: float | None
    processed: int
    failed: int
    dead_lettered: int
    retried: int
    last_latency_ms: float | None
    uptime_seconds: float


def record_error() -> float:
    """Record and return the current Unix timestamp for the latest Redis error."""
    global _last_error_ts
    _last_error_ts = time.time()
    return _last_error_ts


def health_check(
    client: HealthRedisClient, metrics: WorkerMetrics | None = None
) -> HealthStatus:
    """Return Redis reachability, completion metrics, and the last error time."""
    worker_metrics = (
        metrics if metrics is not None else DEFAULT_WORKER_METRICS
    )
    try:
        is_healthy = client.ping()
        processed_count = int(client.get(PROCESSED_COUNT_KEY) or "0")
        dead_letter_depth = client.llen(DEFAULT_DEAD_LETTER_QUEUE)
    except RedisError:
        return {
            "ok": False,
            "processed_count": None,
            "dead_letter_depth": None,
            "last_error_ts": record_error(),
            **snapshot(worker_metrics),
        }

    return {
        "ok": is_healthy,
        "processed_count": processed_count,
        "dead_letter_depth": dead_letter_depth,
        "last_error_ts": _last_error_ts,
        **snapshot(worker_metrics),
    }
