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
    MAX_DEAD_LETTER_LENGTH,
    PROCESSED_COUNT_KEY,
    build_result,
)
from redis_queue_worker.recovery import (
    MAX_ACK_ATTEMPTS,
    recover_one_message,
    run_worker,
)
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
    ) -> int:
        """Record an acknowledgement attempt and return its configured result."""
        call = (script, key_count, *keys_and_args)
        if script == DEAD_LETTER_SCRIPT:
            self.dead_letter_attempts.append(call)
        else:
            self.acknowledgements.append(call)
        return self.acknowledgement_result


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
    ) -> int:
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
        (
            script,
            key_count,
            processing,
            results,
            processed_count_key,
            message,
            result,
        ) = client.acknowledgements[0]
        self.assertEqual(script, ACK_SCRIPT)
        self.assertEqual(key_count, 3)
        self.assertEqual(
            (processing, results, processed_count_key, message),
            ("processing", "results", PROCESSED_COUNT_KEY, '{"id":7}'),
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

        with patch("redis_queue_worker.recovery.time.sleep") as sleep:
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
        script, key_count, processing, dead_letters, processed_count, raw, result, limit = (
            client.dead_letter_attempts[0]
        )
        self.assertEqual(script, DEAD_LETTER_SCRIPT)
        self.assertEqual(key_count, 3)
        self.assertEqual(
            (processing, dead_letters, processed_count, raw, limit),
            (
                "processing",
                DEFAULT_DEAD_LETTER_QUEUE,
                PROCESSED_COUNT_KEY,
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
        self.assertEqual(client.acknowledgements[0][5], "stale-message")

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

        with patch("redis_queue_worker.recovery.time.sleep") as sleep:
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
        sleep.assert_called_once_with(1)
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
