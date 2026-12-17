#!/usr/bin/env python3
"""Configure and run the supervised Redis queue worker."""

from __future__ import annotations

import logging
import os
import signal
import threading
from types import FrameType

import redis

from redis_queue_worker.queue import DEFAULT_DEAD_LETTER_QUEUE, validate_queue_names
from redis_queue_worker.recovery import run_worker


def main() -> None:
    """Validate configuration, register signal handlers, and start the worker."""
    input_queue = os.getenv("REDIS_INPUT_QUEUE", "worker:jobs")
    processing_queue = os.getenv("REDIS_PROCESSING_QUEUE", "worker:processing")
    results_queue = os.getenv("REDIS_RESULTS_QUEUE", "worker:results")
    validate_queue_names(
        input_queue, processing_queue, results_queue, DEFAULT_DEAD_LETTER_QUEUE
    )

    client = redis.Redis.from_url(
        os.getenv("REDIS_URL", "redis://127.0.0.1:6379/0"),
        decode_responses=True,
        socket_connect_timeout=5,
        socket_timeout=10,
    )
    stop_event = threading.Event()
    logger = logging.getLogger("redis_queue_worker")

    def request_stop(signum: int, _frame: FrameType | None) -> None:
        """Request a graceful stop after SIGTERM or SIGINT."""
        logger.info("Received signal %s; stopping gracefully", signum)
        stop_event.set()

    signal.signal(signal.SIGTERM, request_stop)
    signal.signal(signal.SIGINT, request_stop)
    logging.basicConfig(
        level=os.getenv("LOG_LEVEL", "INFO").upper(),
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )

    run_worker(
        client,
        input_queue,
        processing_queue,
        results_queue,
        stop_event,
        logger,
    )


if __name__ == "__main__":
    main()
