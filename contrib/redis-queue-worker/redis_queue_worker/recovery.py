"""Helpers for recovering messages left in the processing queue."""

from __future__ import annotations

import logging
import math
import random
import threading
import time
from typing import Final

from redis.exceptions import RedisError

from .health import record_error
from .metrics import DEFAULT_WORKER_METRICS, WorkerMetrics
from .queue import (
    MAX_DEAD_LETTER_LENGTH,
    PROCESSING_TIMESTAMPS_KEY,
    RECOVER_SCRIPT,
    QueueRedisClient,
    acknowledge_message,
    build_processing_entry,
    build_result,
    dead_letter_message,
    mark_processing_message,
)


def recover_one_message(
    client: QueueRedisClient,
    processing_queue: str,
    input_queue: str,
    logger: logging.Logger,
) -> bool:
    """Move one interrupted message back to input and report whether it existed."""
    recovered = client.eval(
        RECOVER_SCRIPT,
        3,
        processing_queue,
        input_queue,
        PROCESSING_TIMESTAMPS_KEY,
    )
    if recovered is None:
        return False
    logger.warning("Recovered an unacknowledged message")
    return True


REAP_STALE_SCRIPT: Final[str] = """
local stale_entries = redis.call('ZRANGEBYSCORE', KEYS[3], '-inf', ARGV[1])
local reaped = 0
for _, entry in ipairs(stale_entries) do
    local decoded = cjson.decode(entry)
    if redis.call('LREM', KEYS[1], 1, entry) == 1 then
        redis.call('LPUSH', KEYS[2], decoded['message'])
        reaped = reaped + 1
    end
    redis.call('ZREM', KEYS[3], entry)
end
return reaped
"""


def reap_stale(
    client: QueueRedisClient,
    processing_queue: str,
    input_queue: str,
    max_age_seconds: float,
    logger: logging.Logger | None = None,
) -> int:
    """Requeue processing entries older than the given age and return the count."""
    if not math.isfinite(max_age_seconds) or max_age_seconds < 0:
        raise ValueError("max_age_seconds must be finite and non-negative")
    cutoff = time.time() - max_age_seconds
    reaped = int(
        client.eval(
            REAP_STALE_SCRIPT,
            3,
            processing_queue,
            input_queue,
            PROCESSING_TIMESTAMPS_KEY,
            str(cutoff),
        )
        or 0
    )
    if reaped:
        (logger or logging.getLogger(__name__)).warning(
            "Requeued %s stale processing message(s)", reaped
        )
    return reaped


MAX_RETRY_DELAY: Final[int] = 30
MAX_ACK_ATTEMPTS: Final[int] = 5


def next_retry_delay(
    attempt: int, base: float = 0.5, cap: float = 30
) -> float:
    """Return full-jitter exponential backoff bounded by ``cap`` seconds."""
    if not isinstance(attempt, int) or isinstance(attempt, bool) or attempt < 1:
        raise ValueError("attempt must be a positive integer")
    if not math.isfinite(base) or base <= 0:
        raise ValueError("base must be finite and greater than zero")
    if not math.isfinite(cap) or cap <= 0:
        raise ValueError("cap must be finite and greater than zero")

    upper_bound = min(base, cap)
    for _ in range(attempt - 1):
        if upper_bound >= cap / 2:
            upper_bound = cap
            break
        upper_bound *= 2
    return random.uniform(0.0, upper_bound)


def run_worker(
    client: QueueRedisClient,
    input_queue: str,
    processing_queue: str,
    results_queue: str,
    stop_event: threading.Event,
    logger: logging.Logger,
    metrics: WorkerMetrics | None = None,
) -> None:
    """Run the queue loop, recovering interrupted messages and retrying Redis errors."""
    worker_metrics = (
        metrics if metrics is not None else DEFAULT_WORKER_METRICS
    )
    retry_attempt = 0
    pending_message: str | None = None
    pending_entry: str | None = None
    processing_registered = False
    pending_result = ""
    recover_pending = True
    acknowledgement_attempts = 0

    while not stop_event.is_set() or pending_message is not None:
        try:
            if pending_message is None:
                if stop_event.is_set():
                    break
                if recover_pending:
                    if recover_one_message(
                        client, processing_queue, input_queue, logger
                    ):
                        continue
                    recover_pending = False

                pending_message = client.brpoplpush(
                    input_queue, processing_queue, timeout=5
                )
                if pending_message is None:
                    continue
                pending_entry = build_processing_entry(pending_message)
                pending_result = build_result(pending_message)
                acknowledgement_attempts = 0

            if pending_entry is None:
                raise RuntimeError("processing entry was not initialized")
            if not processing_registered:
                processing_registered = mark_processing_message(
                    client,
                    processing_queue,
                    pending_message,
                    pending_entry,
                )
                if not processing_registered:
                    logger.warning(
                        "Message was no longer at the head of the processing queue"
                    )
                    pending_message = None
                    pending_entry = None
                    pending_result = ""
                    continue

            acknowledge_message(
                client,
                processing_queue,
                results_queue,
                pending_entry,
                pending_result,
                logger,
                worker_metrics,
            )
            pending_message = None
            pending_entry = None
            processing_registered = False
            pending_result = ""
            retry_attempt = 0
        except RedisError as error:
            record_error()
            worker_metrics.record_failure()
            if pending_message is not None and processing_registered:
                acknowledgement_attempts += 1
                if acknowledgement_attempts >= MAX_ACK_ATTEMPTS:
                    assert pending_entry is not None
                    try:
                        was_dead_lettered = dead_letter_message(
                            client,
                            processing_queue,
                            pending_entry,
                            pending_message,
                            acknowledgement_attempts,
                            worker_metrics,
                        )
                    except RedisError:
                        worker_metrics.record_failure()
                        raise
                    if was_dead_lettered:
                        logger.error(
                            "Message moved to dead-letter after %s attempts "
                            "(list limit: %s)",
                            acknowledgement_attempts,
                            MAX_DEAD_LETTER_LENGTH,
                        )
                    else:
                        logger.warning(
                            "Message was no longer in the processing queue"
                        )
                    pending_message = None
                    pending_entry = None
                    processing_registered = False
                    pending_result = ""
                    acknowledgement_attempts = 0
                    retry_attempt = 0
                    continue
            elif pending_message is None:
                processing_registered = False
                pending_entry = None
            worker_metrics.record_retry()
            logger.warning("Redis operation failed; retrying: %s", error)
            retry_attempt += 1
            retry_delay = next_retry_delay(retry_attempt, cap=MAX_RETRY_DELAY)
            if stop_event.is_set():
                time.sleep(retry_delay)
            else:
                stop_event.wait(retry_delay)
