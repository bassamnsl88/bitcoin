"""Periodic reaping of processing messages that exceed their age limit."""

from __future__ import annotations

import logging
from typing import Final, Protocol

from redis.exceptions import RedisError

from .health import record_error
from .metrics import DEFAULT_WORKER_METRICS, WorkerMetrics
from .queue import QueueRedisClient
from .recovery import reap_stale

WATCHDOG_INTERVAL_SECONDS: Final[int] = 30


class StopSignal(Protocol):
    """Cancellation signal used by the watchdog's interruptible wait."""

    def wait(self, timeout: float | None = None) -> bool:
        """Wait for cancellation, returning whether it was requested."""


def run_watchdog(
    client: QueueRedisClient,
    processing_queue: str,
    input_queue: str,
    stop_event: StopSignal,
    logger: logging.Logger,
    max_age_seconds: float,
    interval_seconds: int = WATCHDOG_INTERVAL_SECONDS,
    metrics: WorkerMetrics | None = None,
) -> None:
    """Reap stale messages periodically until cancellation is requested."""
    if interval_seconds <= 0:
        raise ValueError("interval_seconds must be greater than zero")
    worker_metrics = (
        metrics if metrics is not None else DEFAULT_WORKER_METRICS
    )

    while not stop_event.wait(interval_seconds):
        try:
            reap_stale(
                client,
                processing_queue,
                input_queue,
                max_age_seconds,
                logger,
            )
        except RedisError as error:
            record_error()
            worker_metrics.record_failure()
            logger.warning("Stale-message watchdog failed: %s", error)
