"""Redis queue message handling and acknowledgement."""

from __future__ import annotations

import json
import logging
import time
import uuid
from typing import Final, Protocol

from .metrics import DEFAULT_WORKER_METRICS, WorkerMetrics


ACK_SCRIPT: Final[str] = """
if redis.call('LREM', KEYS[1], 1, ARGV[1]) == 1 then
    redis.call('ZREM', KEYS[4], ARGV[1])
    redis.call('RPUSH', KEYS[2], ARGV[2])
    redis.call('INCR', KEYS[3])
    return 1
end
return 0
"""

DEAD_LETTER_SCRIPT: Final[str] = """
if redis.call('LREM', KEYS[1], 1, ARGV[1]) == 1 then
    redis.call('ZREM', KEYS[4], ARGV[1])
    redis.call('RPUSH', KEYS[2], ARGV[2])
    redis.call('LTRIM', KEYS[2], -tonumber(ARGV[3]), -1)
    redis.call('INCR', KEYS[3])
    return 1
end
return 0
"""

MARK_PROCESSING_SCRIPT: Final[str] = """
local current = redis.call('LINDEX', KEYS[1], 0)
if current == ARGV[1] then
    redis.call('LSET', KEYS[1], 0, ARGV[2])
    redis.call('ZADD', KEYS[2], ARGV[3], ARGV[2])
    return 1
end
if current == ARGV[2] and redis.call('ZSCORE', KEYS[2], ARGV[2]) then
    return 1
end
return 0
"""

RECOVER_SCRIPT: Final[str] = """
local entry = redis.call('RPOP', KEYS[1])
if not entry then
    return false
end
local message = entry
if redis.call('ZSCORE', KEYS[3], entry) then
    local decoded = cjson.decode(entry)
    message = decoded['message']
    redis.call('ZREM', KEYS[3], entry)
end
redis.call('LPUSH', KEYS[2], message)
return message
"""

DEFAULT_DEAD_LETTER_QUEUE: Final[str] = "worker:dead-letter"
PROCESSED_COUNT_KEY: Final[str] = "worker:processed_count"
PROCESSING_TIMESTAMPS_KEY: Final[str] = "worker:processing:started"
MAX_DEAD_LETTER_LENGTH: Final[int] = 1000


class QueueRedisClient(Protocol):
    """Redis operations required by the queue worker."""

    def rpoplpush(self, source: str, destination: str) -> str | None:
        """Move and return one item, or return ``None`` for an empty source."""

    def brpoplpush(
        self, source: str, destination: str, timeout: int | float
    ) -> str | None:
        """Wait for and move one item, or return ``None`` on timeout."""

    def eval(
        self, script: str, numkeys: int, *keys_and_args: str
    ) -> int | str | None:
        """Run an atomic Redis script and return its scalar result."""


def build_result(raw_message: str) -> str:
    """Encode an acknowledgement or a JSON parse rejection for a message."""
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


def validate_queue_names(
    input_queue: str,
    processing_queue: str,
    results_queue: str,
    dead_letter_queue: str = DEFAULT_DEAD_LETTER_QUEUE,
) -> None:
    """Reject queue names that could mix input, processing, results, or failures."""
    queue_keys = (
        input_queue,
        processing_queue,
        results_queue,
        dead_letter_queue,
        PROCESSED_COUNT_KEY,
        PROCESSING_TIMESTAMPS_KEY,
    )
    if len(set(queue_keys)) != len(queue_keys):
        raise ValueError(
            "Redis queue, counter, and processing timestamp keys must be distinct"
        )


def build_dead_letter_result(raw_message: str, attempts: int) -> str:
    """Encode a message that exhausted its acknowledgement attempts."""
    return json.dumps(
        {
            "status": "dead_lettered",
            "raw": raw_message,
            "reason": "retry_limit_exceeded",
            "attempts": attempts,
        },
        ensure_ascii=False,
    )


def build_processing_entry(message: str) -> str:
    """Create a unique processing-list envelope for stale-message tracking."""
    return json.dumps(
        {"id": uuid.uuid4().hex, "message": message},
        ensure_ascii=False,
        separators=(",", ":"),
    )


def mark_processing_message(
    client: QueueRedisClient,
    processing_queue: str,
    message: str,
    processing_entry: str,
) -> bool:
    """Atomically wrap a moved message and register its processing timestamp."""
    return bool(
        client.eval(
            MARK_PROCESSING_SCRIPT,
            2,
            processing_queue,
            PROCESSING_TIMESTAMPS_KEY,
            message,
            processing_entry,
            str(time.time()),
        )
    )


def acknowledge_message(
    client: QueueRedisClient,
    processing_queue: str,
    results_queue: str,
    processing_entry: str,
    result: str,
    logger: logging.Logger,
    metrics: WorkerMetrics | None = None,
) -> bool:
    """Atomically remove a message from processing and append its result."""
    worker_metrics = (
        metrics if metrics is not None else DEFAULT_WORKER_METRICS
    )
    started_at = time.perf_counter()
    acknowledged = client.eval(
        ACK_SCRIPT,
        4,
        processing_queue,
        results_queue,
        PROCESSED_COUNT_KEY,
        PROCESSING_TIMESTAMPS_KEY,
        processing_entry,
        result,
    )
    latency_ms = (time.perf_counter() - started_at) * 1000
    if acknowledged:
        worker_metrics.record_ack(latency_ms)
        logger.info("Message acknowledged")
    else:
        worker_metrics.record_failure()
        logger.warning("Message was no longer in the processing queue")
    return bool(acknowledged)


def dead_letter_message(
    client: QueueRedisClient,
    processing_queue: str,
    processing_entry: str,
    message: str,
    attempts: int,
    metrics: WorkerMetrics | None = None,
) -> bool:
    """Move a failed message to the bounded dead-letter list atomically."""
    worker_metrics = (
        metrics if metrics is not None else DEFAULT_WORKER_METRICS
    )
    was_dead_lettered = bool(
        client.eval(
            DEAD_LETTER_SCRIPT,
            4,
            processing_queue,
            DEFAULT_DEAD_LETTER_QUEUE,
            PROCESSED_COUNT_KEY,
            PROCESSING_TIMESTAMPS_KEY,
            processing_entry,
            build_dead_letter_result(message, attempts),
            str(MAX_DEAD_LETTER_LENGTH),
        )
    )
    if was_dead_lettered:
        worker_metrics.record_dead_letter()
    return was_dead_lettered
