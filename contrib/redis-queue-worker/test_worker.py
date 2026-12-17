import json
import logging
import os
from pathlib import Path
import threading
import unittest
from unittest.mock import patch

from redis.exceptions import RedisError

from worker import ACK_SCRIPT, build_result, main, run_worker


class FakeRedis:
    def __init__(self, message, stop_event):
        self.message = message
        self.stop_event = stop_event
        self.acknowledgements = []
        self.recovered_messages = []
        self.recovery_calls = []
        self.operations = []

    def rpoplpush(self, source, destination):
        self.operations.append(("recover", source, destination))
        self.recovery_calls.append((source, destination))
        if self.recovered_messages:
            return self.recovered_messages.pop(0)
        return None

    def brpoplpush(self, _source, _destination, timeout):
        self.operations.append(("dequeue", _source, _destination))
        self.asserted_timeout = timeout
        self.stop_event.set()
        return self.message

    def eval(self, script, key_count, processing_queue, results_queue, message, result):
        self.acknowledgements.append(
            (script, key_count, processing_queue, results_queue, message, result)
        )
        return 1


class RetryOnceRedis(FakeRedis):
    def __init__(self, message, stop_event):
        super().__init__(message, stop_event)
        self.attempted_acknowledgements = []

    def eval(self, script, key_count, processing_queue, results_queue, message, result):
        args = (script, key_count, processing_queue, results_queue, message, result)
        self.attempted_acknowledgements.append(args)
        if len(self.attempted_acknowledgements) == 1:
            raise RedisError("temporary failure")
        return super().eval(*args)


class WorkerTests(unittest.TestCase):
    def test_build_result_acknowledges_json_message(self):
        result = json.loads(build_result('{"id":7}'))

        self.assertEqual(result, {"status": "acknowledged", "message": {"id": 7}})

    def test_build_result_rejects_invalid_json(self):
        result = json.loads(build_result("not-json"))

        self.assertEqual(
            result,
            {"status": "rejected", "raw": "not-json", "reason": "invalid_json"},
        )

    def test_worker_atomically_moves_message_to_results(self):
        stop_event = threading.Event()
        client = FakeRedis('{"id":7}', stop_event)

        run_worker(
            client,
            "jobs",
            "processing",
            "results",
            stop_event,
            logging.getLogger("test"),
        )

        self.assertEqual(len(client.acknowledgements), 1)
        script, key_count, processing, results, message, result = client.acknowledgements[0]
        self.assertEqual(script, ACK_SCRIPT)
        self.assertEqual(key_count, 2)
        self.assertEqual((processing, results, message), ("processing", "results", '{"id":7}'))
        self.assertEqual(json.loads(result)["status"], "acknowledged")

    def test_worker_recovers_processing_message_before_reading_new_work(self):
        stop_event = threading.Event()
        client = FakeRedis("stale-message", stop_event)
        client.recovered_messages = ["stale-message"]

        run_worker(
            client,
            "jobs",
            "processing",
            "results",
            stop_event,
            logging.getLogger("test"),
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
        self.assertEqual(client.acknowledgements[0][4], "stale-message")

    def test_worker_retries_acknowledgement_without_requeueing_message(self):
        stop_event = threading.Event()
        client = RetryOnceRedis('{"id":7}', stop_event)

        with patch("worker.time.sleep") as sleep:
            run_worker(
                client,
                "jobs",
                "processing",
                "results",
                stop_event,
                logging.getLogger("test"),
            )

        self.assertEqual(
            client.attempted_acknowledgements[0],
            client.attempted_acknowledgements[1],
        )
        self.assertEqual(len(client.acknowledgements), 1)
        sleep.assert_called_once_with(1)

    def test_main_rejects_duplicate_queue_names_before_connecting(self):
        queues = {
            "REDIS_INPUT_QUEUE": "same",
            "REDIS_PROCESSING_QUEUE": "same",
            "REDIS_RESULTS_QUEUE": "results",
        }

        with patch.dict(os.environ, queues):
            with self.assertRaisesRegex(ValueError, "must be distinct"):
                main()

    def test_service_uses_restricted_user_and_hardening(self):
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

    def test_readme_installs_redis_credentials_as_private(self):
        readme = Path(__file__).with_name("README.md").read_text()

        self.assertIn(
            "sudo install -m 0640 -o root -g redis-worker /dev/null "
            "/etc/redis-queue-worker.env",
            readme,
        )


if __name__ == "__main__":
    unittest.main()
