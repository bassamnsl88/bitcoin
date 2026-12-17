# Redis worker module layout

The Redis worker targets Python 3.12 and keeps `contrib/redis-queue-worker/worker.py`
as its systemd entry point. `worker.py` reads environment configuration, validates
the queue names, creates the Redis client, installs signal handlers, and hands
control to the worker loop.

The implementation lives in the `redis_queue_worker` package:

- `queue.py` owns JSON result construction, queue-name validation, the atomic
  acknowledgement script, dead-letter writes, and processed-count metrics.
- `recovery.py` owns startup recovery of messages left in the processing queue
  and the worker loop that retries Redis errors with bounded acknowledgement
  attempts.
- `health.py` exposes `health_check(redis_client)` with Redis availability,
  processed count, dead-letter depth, and the last process-local Redis error time.

Recovery still moves one pending message at a time back to the input queue before
blocking for new work. A message remains in flight while acknowledgement retries
run; SIGTERM and SIGINT still allow that message to finish. After five failed
acknowledgements, a Lua script atomically moves the message to
`worker:dead-letter`, trims that list to the newest 1,000 entries, and increments
the processed counter. If this Redis operation fails, the message remains in the
processing queue for recovery on the next start. Only Redis errors are retried,
while invalid JSON is returned as a rejected result and configuration errors
remain explicit.

Run the worker tests and compile its Python modules from the worker directory:

```sh
python3 -m unittest -v
python3 -m py_compile worker.py test_worker.py redis_queue_worker/*.py
```
