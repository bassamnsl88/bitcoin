"""In-process counters and latency metrics for the queue worker."""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field
import threading
import time
from typing import Final


@dataclass(slots=True)
class WorkerMetrics:
    """Track worker totals and the most recent acknowledgement latency."""

    processed: int = 0
    failed: int = 0
    dead_lettered: int = 0
    retried: int = 0
    last_latency_ms: float | None = None
    uptime_seconds: float = 0.0
    _started_at: float = field(default_factory=time.monotonic, repr=False)
    _counters: Counter[str] = field(default_factory=Counter, repr=False)
    _lock: threading.Lock = field(default_factory=threading.Lock, repr=False)

    def __post_init__(self) -> None:
        """Seed the counter store from any values supplied at construction."""
        for name in ("processed", "failed", "dead_lettered", "retried"):
            if getattr(self, name):
                self._counters[name] = getattr(self, name)

    def _increment(self, name: str) -> None:
        self._counters[name] += 1
        setattr(self, name, self._counters[name])

    def record_ack(self, latency_ms: float) -> None:
        """Record one successful acknowledgement and its elapsed time."""
        with self._lock:
            self._increment("processed")
            self.last_latency_ms = max(0.0, latency_ms)

    def record_failure(self) -> None:
        """Record one failed Redis operation or acknowledgement."""
        with self._lock:
            self._increment("failed")

    def record_retry(self) -> None:
        """Record one retry scheduled after a failed Redis operation."""
        with self._lock:
            self._increment("retried")

    def record_dead_letter(self) -> None:
        """Record one message successfully moved to the dead-letter list."""
        with self._lock:
            self._increment("dead_lettered")


def snapshot(metrics: WorkerMetrics) -> dict[str, int | float | None]:
    """Return a JSON-serializable view of the current worker metrics."""
    with metrics._lock:
        metrics.uptime_seconds = max(
            0.0, time.monotonic() - metrics._started_at
        )
        return {
            "processed": metrics.processed,
            "failed": metrics.failed,
            "dead_lettered": metrics.dead_lettered,
            "retried": metrics.retried,
            "last_latency_ms": metrics.last_latency_ms,
            "uptime_seconds": metrics.uptime_seconds,
        }


DEFAULT_WORKER_METRICS: Final[WorkerMetrics] = WorkerMetrics()
