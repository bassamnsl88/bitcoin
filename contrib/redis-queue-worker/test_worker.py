import json
import logging
import threading
import unittest

from worker import ACK_SCRIPT, build_result, run_worker


class FakeRedis:
    def __init__(self, message, stop_event):
        self.message = message
        self.stop_event = stop_event
        self.acknowledgements = []

    def rpoplpush(self, _source, _destination):
        return None

    def brpoplpush(self, _source, _destination, timeout):
        self.asserted_timeout = timeout
        self.stop_event.set()
        return self.message

    def eval(self, script, key_count, processing_queue, results_queue, message, result):
        self.acknowledgements.append(
            (script, key_count, processing_queue, results_queue, message, result)
        )
        return 1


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


if __name__ == "__main__":
    unittest.main()
