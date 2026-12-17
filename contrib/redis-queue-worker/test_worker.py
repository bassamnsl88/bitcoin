import json
import logging
import os
from pathlib import Path
import threading
import unittest
from unittest.mock import patch

from redis.exceptions import RedisError

from redis_queue_worker.health import health_check
from redis_queue_worker.metrics import WorkerMetrics, snapshot
from redis_queue_worker.queue import (
    ACK_SCRIPT,
    DEAD_LETTER_SCRIPT,
    DEFAULT_DEAD_LETTER_QUEUE,
    MARK_PROCESSING_SCRIPT,
    MAX_DEAD_LETTER_LENGTH,
    PROCESSED_COUNT_KEY,
    PROCESSING_TIMESTAMPS_KEY,
    RECOVER_SCRIPT,
    build_result,
)
from redis_queue_worker.recovery import (
    MAX_ACK_ATTEMPTS,
    REAP_STALE_SCRIPT,
    MAX_RETRY_DELAY,
    next_retry_delay,
    reap_stale,
    recover_one_message,
    run_worker,
)
from redis_queue_worker.watchdog import WATCHDOG_INTERVAL_SECONDS, run_watchdog
from worker import main


class FakeRedis:
    """A small in-memory stand-in for the Redis list operations used in tests."""

    def __init__(self, message: str, stop_event: threading.Event) -> None:
        self.message = message
        self.stop_event = stop_event
        self.acknowledgements: list[tuple[object, ...]] = []
        self.dead_letter_attempts: list[tuple[object, ...]] = []
        self.recovered_messages: list[str] = []
        self.recovery_calls: list[tuple[str, str]] = []
        self.operations: list[tuple[str, str, str]] = []
        self.acknowledgement_result = 1
        self.stale_reaped_count = 0
        self.processing_entries: list[tuple[object, ...]] = []
        self.reap_calls: list[tuple[object, ...]] = []

    def rpoplpush(self, source: str, destination: str) -> str | None:
        """Return the next pending item, if one was configured."""
        self.operations.append(("recover", source, destination))
        self.recovery_calls.append((source, destination))
        if self.recovered_messages:
            return self.recovered_messages.pop(0)
        return None

    def brpoplpush(
        self, _source: str, _destination: str, timeout: int | float
    ) -> str | None:
        """Return the configured work item and signal the worker to stop."""
        self.operations.append(("dequeue", _source, _destination))
        self.asserted_timeout = timeout
        self.stop_event.set()
        return self.message

    def eval(
        self,
        script: str,
        key_count: int,
        *keys_and_args: str,
    ) -> int | str | None:
        """Record an acknowledgement attempt and return its configured result."""
        call = (script, key_count, *keys_and_args)
        if script == DEAD_LETTER_SCRIPT:
            self.dead_letter_attempts.append(call)
            return self.acknowledgement_result
        if script == ACK_SCRIPT:
            self.acknowledgements.append(call)
            return self.acknowledgement_result
        if script == MARK_PROCESSING_SCRIPT:
            self.processing_entries.append(call)
            return 1
        if script == RECOVER_SCRIPT:
            self.operations.append(("recover", keys_and_args[0], keys_and_args[1]))
            self.recovery_calls.append((keys_and_args[0], keys_and_args[1]))
            if self.recovered_messages:
                return self.recovered_messages.pop(0)
            return None
        if script == REAP_STALE_SCRIPT:
            self.reap_calls.append(call)
            return self.stale_reaped_count
        raise AssertionError(f"Unexpected Redis script: {script}")


class RetryOnceRedis(FakeRedis):
    """Redis fake that fails its first acknowledgement attempt."""

    def __init__(
        self, message: str, stop_event: threading.Event, failures: int = 1
    ) -> None:
        super().__init__(message, stop_event)
        self.failures = failures
        self.attempted_acknowledgements: list[tuple[object, ...]] = []

    def eval(
        self,
        script: str,
        key_count: int,
        *keys_and_args: str,
    ) -> int | str | None:
        """Raise for configured acknowledgement attempts, then use the fake result."""
        args = (script, key_count, *keys_and_args)
        if script == ACK_SCRIPT:
            self.attempted_acknowledgements.append(args)
            if len(self.attempted_acknowledgements) <= self.failures:
                raise RedisError("temporary failure")
        return super().eval(script, key_count, *keys_and_args)


class FakeHealthRedis:
    """Provide deterministic Redis health metrics for health-check tests."""

    def __init__(self, processed_count: str = "0", dead_letter_depth: int = 0) -> None:
        self.processed_count = processed_count
        self.dead_letter_depth = dead_letter_depth

    def ping(self) -> bool:
        """Report a healthy Redis connection."""
        return True

    def get(self, name: str) -> str | None:
        """Return the configured processed count for its Redis key."""
        if name == PROCESSED_COUNT_KEY:
            return self.processed_count
        return None

    def llen(self, name: str) -> int:
        """Return the configured dead-letter depth for its Redis list."""
        if name == DEFAULT_DEAD_LETTER_QUEUE:
            return self.dead_letter_depth
        return 0


class UnavailableHealthRedis(FakeHealthRedis):
    """A health client that raises a Redis error for all requests."""

    def ping(self) -> bool:
        """Raise the simulated connection error."""
        raise RedisError("connection unavailable")


class WorkerTests(unittest.TestCase):
    """Exercise JSON handling, queue processing, recovery, and deployment settings."""

    def test_build_result_acknowledges_json_message(self) -> None:
        """A valid JSON message is returned inside an acknowledgement result."""
        result = json.loads(build_result('{"id":7}'))

        self.assertEqual(result, {"status": "acknowledged", "message": {"id": 7}})

    def test_build_result_rejects_invalid_json(self) -> None:
        """Malformed JSON is rejected without raising or losing the source text."""
        result = json.loads(build_result("not-json"))

        self.assertEqual(
            result,
            {"status": "rejected", "raw": "not-json", "reason": "invalid_json"},
        )

    def test_metrics_snapshot_is_json_serializable(self) -> None:
        """Metrics counters and uptime are returned as a serializable snapshot."""
        metrics = WorkerMetrics()
        metrics.record_ack(8.5)
        metrics.record_failure()
        metrics.record_retry()
        metrics.record_dead_letter()

        result = snapshot(metrics)
        json.dumps(result)

        self.assertEqual(
            result,
            {
                "processed": 1,
                "failed": 1,
                "dead_lettered": 1,
                "retried": 1,
                "last_latency_ms": 8.5,
                "uptime_seconds": result["uptime_seconds"],
            },
        )
        self.assertGreaterEqual(result["uptime_seconds"], 0.0)

    def test_next_retry_delay_uses_full_jitter_with_exponential_bound(self) -> None:
        """The retry delay is sampled from zero to the attempt's exponential bound."""
        with patch(
            "redis_queue_worker.recovery.random.uniform", return_value=0.75
        ) as uniform:
            delay = next_retry_delay(3, base=0.5, cap=10.0)

        self.assertEqual(delay, 0.75)
        uniform.assert_called_once_with(0.0, 2.0)

    def test_next_retry_delay_caps_the_exponential_bound(self) -> None:
        """Large retry attempts never produce a delay above the configured cap."""
        with patch(
            "redis_queue_worker.recovery.random.uniform", return_value=4.0
        ) as uniform:
            delay = next_retry_delay(1000, base=0.5, cap=4.0)

        self.assertLessEqual(delay, 4.0)
        self.assertEqual(delay, 4.0)
        uniform.assert_called_once_with(0.0, 4.0)

    def test_next_retry_delay_rejects_invalid_attempts(self) -> None:
        """Attempt numbering starts at one and must use integer values."""
        for attempt in (0, -1, 1.5, True):
            with self.subTest(attempt=attempt):
                with self.assertRaisesRegex(ValueError, "positive integer"):
                    next_retry_delay(attempt)  # type: ignore[arg-type]

    def test_worker_atomically_moves_message_to_results(self) -> None:
        """The worker acknowledges an input message with one atomic Redis script."""
        stop_event = threading.Event()
        client = FakeRedis('{"id":7}', stop_event)
        metrics = WorkerMetrics()

        run_worker(
            client,
            "jobs",
            "processing",
            "results",
            stop_event,
            logging.getLogger("test"),
            metrics,
        )

        self.assertEqual(len(client.acknowledgements), 1)
        self.assertEqual(len(client.processing_entries), 1)
        (
            mark_script,
            mark_key_count,
            mark_processing,
            mark_timestamps,
            raw,
            entry,
            _,
        ) = client.processing_entries[0]
        self.assertEqual(mark_script, MARK_PROCESSING_SCRIPT)
        self.assertEqual(mark_key_count, 2)
        self.assertEqual(
            (mark_processing, mark_timestamps, raw),
            ("processing", PROCESSING_TIMESTAMPS_KEY, '{"id":7}'),
        )
        self.assertEqual(json.loads(entry)["message"], '{"id":7}')
        (
            script,
            key_count,
            processing,
            results,
            processed_count_key,
            timestamp_key,
            processing_entry,
            result,
        ) = client.acknowledgements[0]
        self.assertEqual(script, ACK_SCRIPT)
        self.assertEqual(key_count, 4)
        self.assertEqual(
            (
                processing,
                results,
                processed_count_key,
                timestamp_key,
                json.loads(processing_entry)["message"],
            ),
            (
                "processing",
                "results",
                PROCESSED_COUNT_KEY,
                PROCESSING_TIMESTAMPS_KEY,
                '{"id":7}',
            ),
        )
        self.assertEqual(json.loads(result)["status"], "acknowledged")
        self.assertEqual(metrics.processed, 1)
        self.assertIsNotNone(metrics.last_latency_ms)

    def test_worker_does_not_retry_message_missing_from_processing_queue(self) -> None:
        """A missing in-flight item is logged and cleared instead of retried."""
        stop_event = threading.Event()
        client = FakeRedis('{"id":7}', stop_event)
        client.acknowledgement_result = 0
        metrics = WorkerMetrics()

        with self.assertLogs("test", level="WARNING") as logs:
            run_worker(
                client,
                "jobs",
                "processing",
                "results",
                stop_event,
                logging.getLogger("test"),
                metrics,
            )

        self.assertEqual(len(client.acknowledgements), 1)
        self.assertIn("Message was no longer in the processing queue", logs.output[0])
        self.assertEqual(metrics.failed, 1)

    def test_worker_dead_letters_after_acknowledgement_retries_are_exhausted(
        self,
    ) -> None:
        """The worker bounds retries and moves the message into a capped list."""
        stop_event = threading.Event()
        client = RetryOnceRedis(
            '{"id":7}', stop_event, failures=MAX_ACK_ATTEMPTS
        )
        metrics = WorkerMetrics()

        with (
            patch("redis_queue_worker.recovery.time.sleep") as sleep,
            patch("redis_queue_worker.recovery.next_retry_delay", return_value=0.1),
        ):
            run_worker(
                client,
                "jobs",
                "processing",
                "results",
                stop_event,
                logging.getLogger("test"),
                metrics,
            )

        self.assertEqual(len(client.attempted_acknowledgements), MAX_ACK_ATTEMPTS)
        self.assertEqual(len(client.dead_letter_attempts), 1)
        (
            script,
            key_count,
            processing,
            dead_letters,
            processed_count,
            timestamp_key,
            processing_entry,
            result,
            limit,
        ) = client.dead_letter_attempts[0]
        self.assertEqual(script, DEAD_LETTER_SCRIPT)
        self.assertEqual(key_count, 4)
        self.assertEqual(
            (
                processing,
                dead_letters,
                processed_count,
                timestamp_key,
                json.loads(processing_entry)["message"],
                limit,
            ),
            (
                "processing",
                DEFAULT_DEAD_LETTER_QUEUE,
                PROCESSED_COUNT_KEY,
                PROCESSING_TIMESTAMPS_KEY,
                '{"id":7}',
                str(MAX_DEAD_LETTER_LENGTH),
            ),
        )
        self.assertEqual(
            json.loads(result),
            {
                "status": "dead_lettered",
                "raw": '{"id":7}',
                "reason": "retry_limit_exceeded",
                "attempts": MAX_ACK_ATTEMPTS,
            },
        )
        self.assertEqual(sleep.call_count, MAX_ACK_ATTEMPTS - 1)
        self.assertEqual(metrics.failed, MAX_ACK_ATTEMPTS)
        self.assertEqual(metrics.retried, MAX_ACK_ATTEMPTS - 1)
        self.assertEqual(metrics.dead_lettered, 1)

    def test_reap_stale_uses_timestamp_zset_and_reports_reaped_count(self) -> None:
        """Stale messages are requeued atomically using the timestamp sorted set."""
        client = FakeRedis("unused", threading.Event())
        client.stale_reaped_count = 3

        with patch("redis_queue_worker.recovery.time.time", return_value=1000.0):
            reaped = reap_stale(client, "processing", "jobs", 120.0)

        self.assertEqual(reaped, 3)
        self.assertEqual(
            client.reap_calls,
            [
                (
                    REAP_STALE_SCRIPT,
                    3,
                    "processing",
                    "jobs",
                    PROCESSING_TIMESTAMPS_KEY,
                    "880.0",
                )
            ],
        )

    def test_reap_stale_rejects_negative_age(self) -> None:
        """A negative threshold cannot reap new messages unexpectedly."""
        client = FakeRedis("unused", threading.Event())

        with self.assertRaisesRegex(ValueError, "non-negative"):
            reap_stale(client, "processing", "jobs", -1.0)

    def test_watchdog_wait_is_cancel_safe_and_runs_on_interval(self) -> None:
        """The watchdog uses interruptible waits and reaps on its configured cadence."""
        class StopAfterOneWait:
            def __init__(self) -> None:
                self.waits: list[float | None] = []

            def wait(self, timeout: float | None = None) -> bool:
                self.waits.append(timeout)
                return len(self.waits) > 1

        event = StopAfterOneWait()
        client = FakeRedis("unused", threading.Event())
        logger = logging.getLogger("test")

        with patch("redis_queue_worker.watchdog.reap_stale") as reaper:
            run_watchdog(
                client,
                "processing",
                "jobs",
                event,
                logger,
                300.0,
            )

        self.assertEqual(event.waits, [WATCHDOG_INTERVAL_SECONDS] * 2)
        reaper.assert_called_once_with(
            client, "processing", "jobs", 300.0, logger
        )

    def test_health_check_reports_processed_and_dead_letter_metrics(self) -> None:
        """The health probe reports the count, dead-letter depth, and last error."""
        client = FakeHealthRedis(processed_count="23", dead_letter_depth=4)
        metrics = WorkerMetrics(processed=2, failed=1, retried=1)

        with patch("redis_queue_worker.health._last_error_ts", 123.5):
            status = health_check(client, metrics)

        self.assertEqual(
            status,
            {
                "ok": True,
                "processed_count": 23,
                "dead_letter_depth": 4,
                "last_error_ts": 123.5,
                "processed": 2,
                "failed": 1,
                "dead_lettered": 0,
                "retried": 1,
                "last_latency_ms": None,
                "uptime_seconds": status["uptime_seconds"],
            },
        )
        self.assertGreaterEqual(status["uptime_seconds"], 0.0)

    def test_health_check_reports_redis_unavailable(self) -> None:
        """Redis errors make the probe unhealthy and set its error timestamp."""
        with (
            patch("redis_queue_worker.health._last_error_ts", None),
            patch("redis_queue_worker.health.time.time", return_value=123.5),
        ):
            status = health_check(UnavailableHealthRedis(), WorkerMetrics())

        self.assertEqual(
            status,
            {
                "ok": False,
                "processed_count": None,
                "dead_letter_depth": None,
                "last_error_ts": 123.5,
                "processed": 0,
                "failed": 0,
                "dead_lettered": 0,
                "retried": 0,
                "last_latency_ms": None,
                "uptime_seconds": status["uptime_seconds"],
            },
        )

    def test_worker_recovers_processing_message_before_reading_new_work(self) -> None:
        """Startup recovery runs before the worker blocks for newly queued work."""
        stop_event = threading.Event()
        client = FakeRedis("stale-message", stop_event)
        client.recovered_messages = ["stale-message"]
        metrics = WorkerMetrics()

        run_worker(
            client,
            "jobs",
            "processing",
            "results",
            stop_event,
            logging.getLogger("test"),
            metrics,
        )

        self.assertEqual(
            client.recovery_calls,
            [("processing", "jobs"), ("processing", "jobs")],
        )
        self.assertEqual(
            client.operations,
            [
                ("recover", "processing", "jobs"),
                ("recover", "processing", "jobs"),
                ("dequeue", "jobs", "processing"),
            ],
        )
        self.assertEqual(
            json.loads(client.acknowledgements[0][6])["message"],
            "stale-message",
        )

    def test_recovery_reports_whether_a_message_was_present(self) -> None:
        """Recovery returns false for an empty queue and true after moving a message."""
        client = FakeRedis("unused", threading.Event())
        client.recovered_messages = ["stale-message"]
        logger = logging.getLogger("test")

        self.assertTrue(recover_one_message(client, "processing", "jobs", logger))
        self.assertFalse(recover_one_message(client, "processing", "jobs", logger))

    def test_worker_retries_acknowledgement_without_requeueing_message(self) -> None:
        """A Redis failure retries the same in-flight message and result."""
        stop_event = threading.Event()
        client = RetryOnceRedis('{"id":7}', stop_event)
        metrics = WorkerMetrics()

        with (
            patch("redis_queue_worker.recovery.time.sleep") as sleep,
            patch(
                "redis_queue_worker.recovery.next_retry_delay",
                return_value=0.25,
            ) as delay,
        ):
            run_worker(
                client,
                "jobs",
                "processing",
                "results",
                stop_event,
                logging.getLogger("test"),
                metrics,
            )

        self.assertEqual(
            client.attempted_acknowledgements[0],
            client.attempted_acknowledgements[1],
        )
        self.assertEqual(len(client.acknowledgements), 1)
        sleep.assert_called_once_with(0.25)
        delay.assert_called_once_with(1, cap=MAX_RETRY_DELAY)
        self.assertEqual(metrics.processed, 1)
        self.assertEqual(metrics.failed, 1)
        self.assertEqual(metrics.retried, 1)

    def test_main_rejects_duplicate_queue_names_before_connecting(self) -> None:
        """Invalid queue configuration fails before constructing a Redis client."""
        queues = {
            "REDIS_INPUT_QUEUE": "same",
            "REDIS_PROCESSING_QUEUE": "same",
            "REDIS_RESULTS_QUEUE": "results",
        }

        with patch.dict(os.environ, queues):
            with self.assertRaisesRegex(ValueError, "must be distinct"):
                main()

    def test_main_rejects_queue_name_used_by_processed_counter(self) -> None:
        """A queue cannot reuse the Redis key reserved for health metrics."""
        queues = {
            "REDIS_INPUT_QUEUE": "jobs",
            "REDIS_PROCESSING_QUEUE": "processing",
            "REDIS_RESULTS_QUEUE": PROCESSED_COUNT_KEY,
        }

        with patch.dict(os.environ, queues):
            with self.assertRaisesRegex(ValueError, "must be distinct"):
                main()

    def test_main_rejects_queue_name_used_by_processing_timestamp_set(self) -> None:
        """A queue cannot reuse the Redis key reserved for processing timestamps."""
        queues = {
            "REDIS_INPUT_QUEUE": "jobs",
            "REDIS_PROCESSING_QUEUE": "processing",
            "REDIS_RESULTS_QUEUE": PROCESSING_TIMESTAMPS_KEY,
        }

        with patch.dict(os.environ, queues):
            with self.assertRaisesRegex(ValueError, "must be distinct"):
                main()

    def test_service_uses_restricted_user_and_hardening(self) -> None:
        """The systemd unit retains its unprivileged user and hardening settings."""
        service = Path(__file__).with_name("redis-queue-worker.service").read_text()

        for setting in (
            "User=redis-worker",
            "Group=redis-worker",
            "NoNewPrivileges=yes",
            "PrivateTmp=yes",
            "ProtectSystem=strict",
            "ProtectHome=yes",
            "RestrictSUIDSGID=yes",
        ):
            with self.subTest(setting=setting):
                self.assertIn(f"\n{setting}\n", service)

    def test_readme_installs_redis_credentials_as_private(self) -> None:
        """The deployment guide keeps Redis credentials unreadable by other users."""
        readme = Path(__file__).with_name("README.md").read_text()

        self.assertIn(
            "sudo install -m 0640 -o root -g redis-worker /dev/null "
            "/etc/redis-queue-worker.env",
            readme,
        )


if __name__ == "__main__":
    unittest.main()
