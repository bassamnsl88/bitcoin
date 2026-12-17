#!/usr/bin/env python3
"""A supervised Redis list worker that acknowledges JSON messages."""

import json
import logging
import os
import signal
import threading
import time

import redis
from redis.exceptions import RedisError


ACK_SCRIPT = """
if redis.call('LREM', KEYS[1], 1, ARGV[1]) == 1 then
    redis.call('RPUSH', KEYS[2], ARGV[2])
    return 1
end
return 0
"""

MAX_RETRY_DELAY = 30


def build_result(raw_message):
    try:
        message = json.loads(raw_message)
    except json.JSONDecodeError:
        return json.dumps(
            {"status": "rejected", "raw": raw_message, "reason": "invalid_json"},
            ensure_ascii=False,
        )
    return json.dumps(
        {"status": "acknowledged", "message": message},
        ensure_ascii=False,
    )


def run_worker(client, input_queue, processing_queue, results_queue, stop_event, logger):
    retry_delay = 1
    pending_message = None
    pending_result = None
    recover_pending = True

    while not stop_event.is_set() or pending_message is not None:
        try:
            if pending_message is None:
                if stop_event.is_set():
                    break
                if recover_pending:
                    recovered = client.rpoplpush(processing_queue, input_queue)
                    if recovered is not None:
                        logger.warning("Recovered an unacknowledged message")
                        continue
                    recover_pending = False

                pending_message = client.brpoplpush(
                    input_queue, processing_queue, timeout=5
                )
                if pending_message is None:
                    continue
                pending_result = build_result(pending_message)

            acknowledged = client.eval(
                ACK_SCRIPT,
                2,
                processing_queue,
                results_queue,
                pending_message,
                pending_result,
            )
            if acknowledged:
                logger.info("Message acknowledged")
            else:
                logger.warning("Message was no longer in the processing queue")
            pending_message = None
            pending_result = None
            retry_delay = 1
        except RedisError as error:
            logger.warning("Redis operation failed; retrying: %s", error)
            if stop_event.is_set():
                time.sleep(retry_delay)
            else:
                stop_event.wait(retry_delay)
            retry_delay = min(retry_delay * 2, MAX_RETRY_DELAY)


def main():
    input_queue = os.getenv("REDIS_INPUT_QUEUE", "worker:jobs")
    processing_queue = os.getenv("REDIS_PROCESSING_QUEUE", "worker:processing")
    results_queue = os.getenv("REDIS_RESULTS_QUEUE", "worker:results")
    if len({input_queue, processing_queue, results_queue}) != 3:
        raise ValueError("Redis input, processing, and results queues must be distinct")

    client = redis.Redis.from_url(
        os.getenv("REDIS_URL", "redis://127.0.0.1:6379/0"),
        decode_responses=True,
        socket_connect_timeout=5,
        socket_timeout=10,
    )
    stop_event = threading.Event()
    logger = logging.getLogger("redis_queue_worker")

    def request_stop(signum, _frame):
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
