"""Helpers for recovering messages left in the processing queue."""

from __future__ import annotations

import logging
import threading
import time
from typing import Final

from redis.exceptions import RedisError

from .health import record_error
from .metrics import DEFAULT_WORKER_METRICS, WorkerMetrics
from .queue import (
    MAX_DEAD_LETTER_LENGTH,
    QueueRedisClient,
    acknowledge_message,
    build_result,
    dead_letter_message,
)


def recover_one_message(
    client: QueueRedisClient,
    processing_queue: str,
    input_queue: str,
    logger: logging.Logger,
) -> bool:
    """Move one interrupted message back to input and report whether it existed."""
    recovered = client.rpoplpush(processing_queue, input_queue)
    if recovered is None:
        return False
    logger.warning("Recovered an unacknowledged message")
    return True


MAX_RETRY_DELAY: Final[int] = 30
MAX_ACK_ATTEMPTS: Final[int] = 5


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
    retry_delay = 1
    pending_message: str | None = None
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
                pending_result = build_result(pending_message)
                acknowledgement_attempts = 0

            acknowledge_message(
                client,
                processing_queue,
                results_queue,
                pending_message,
                pending_result,
                logger,
                worker_metrics,
            )
            pending_message = None
            pending_result = ""
            retry_delay = 1
        except RedisError as error:
            record_error()
            worker_metrics.record_failure()
            if pending_message is not None:
                acknowledgement_attempts += 1
                if acknowledgement_attempts >= MAX_ACK_ATTEMPTS:
                    try:
                        was_dead_lettered = dead_letter_message(
                            client,
                            processing_queue,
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
                    pending_result = ""
                    acknowledgement_attempts = 0
                    retry_delay = 1
                    continue
            worker_metrics.record_retry()
            logger.warning("Redis operation failed; retrying: %s", error)
            if stop_event.is_set():
                time.sleep(retry_delay)
            else:
                stop_event.wait(retry_delay)
            retry_delay = min(retry_delay * 2, MAX_RETRY_DELAY)
