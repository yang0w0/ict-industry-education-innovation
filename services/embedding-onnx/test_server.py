import concurrent.futures
import http.client
import http.server
import socket
import threading
import time
import unittest
from unittest.mock import patch

import numpy as np

from server import Batcher, EmbeddingHTTP, MAX_QUEUE


class BlockingEmbedder:
    def __init__(self):
        self.started = threading.Event()
        self.release = threading.Event()
        self.calls = []

    def encode(self, texts):
        self.calls.append(texts)
        if texts == ["running background"]:
            self.started.set()
            if not self.release.wait(2):
                raise RuntimeError("test did not release ONNX")
        return np.zeros((len(texts), 2))


class BatcherPriorityTests(unittest.TestCase):
    def test_worker_reports_expiry_as_timeout(self):
        embedder = BlockingEmbedder()
        batcher = Batcher(embedder)
        result = concurrent.futures.Future()
        with batcher.pending:
            batcher.online.append((["expired"], result, time.monotonic() - 1))
            batcher.pending.notify()
        with self.assertRaises(concurrent.futures.TimeoutError):
            result.result(1)
        self.assertTrue(result.done())
        self.assertIsInstance(result.exception(), concurrent.futures.TimeoutError)
        self.assertEqual(embedder.calls, [])

    def test_queued_lookup_first_and_expired_work_discarded(self):
        embedder = BlockingEmbedder()
        batcher = Batcher(embedder)
        with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
            running = pool.submit(batcher.submit, ["running background"], True)
            try:
                self.assertTrue(embedder.started.wait(1))
                profile = pool.submit(batcher.submit, ["queued background"], True)
                expired = pool.submit(batcher.submit, ["expired lookup"], False, 10)
                with self.assertRaises(concurrent.futures.TimeoutError):
                    expired.result(1)
                lookup = pool.submit(batcher.submit, ["lookup"], False)
                with batcher.pending:
                    queued = batcher.pending.wait_for(lambda: len(batcher.online) == 2 and batcher.background, timeout=1)
                self.assertTrue(queued)
            finally:
                embedder.release.set()
            for future in (running, lookup, profile):
                future.result(1)
        self.assertEqual(embedder.calls, [["running background"], ["lookup"], ["queued background"]])


    def test_idle_background_coalesces_up_to_four_texts(self):
        embedder = BlockingEmbedder()
        batcher = Batcher(embedder)
        jobs = [(["one", "two"], concurrent.futures.Future()), (["three"], concurrent.futures.Future()),
                (["four"], concurrent.futures.Future()), (["five", "six"], concurrent.futures.Future())]
        with batcher.pending:
            for texts, future in jobs:
                batcher.background.append((texts, future, time.monotonic() + 1))
            batcher.pending.notify_all()
        for texts, future in jobs:
            self.assertEqual(len(future.result(1)), len(texts))
        self.assertEqual(embedder.calls, [["one", "two", "three", "four"], ["five", "six"]])

    def test_lookup_arriving_during_idle_grace_runs_first(self):
        embedder = BlockingEmbedder()
        batcher = Batcher(embedder)
        waiting = threading.Event()
        wait_for = batcher.pending.wait_for

        def observe_wait(predicate, timeout=None):
            if timeout == 0.2:
                waiting.set()
            return wait_for(predicate, timeout)

        with (
            patch("server.BACKGROUND_IDLE_SECONDS", 0.2),
            patch.object(batcher.pending, "wait_for", side_effect=observe_wait),
            concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool,
        ):
            background = pool.submit(batcher.submit, ["profile"], True)
            self.assertTrue(waiting.wait(1))
            lookup = pool.submit(batcher.submit, ["lookup"])
            lookup.result(1)
            background.result(1)
        self.assertEqual(embedder.calls, [["lookup"], ["profile"]])


class EmbeddingHTTPTests(unittest.TestCase):
    def test_thread_start_failure_closes_socket_and_releases_slot(self):
        with EmbeddingHTTP(("127.0.0.1", 0), None) as server:
            server.slots = threading.BoundedSemaphore(1)
            request, peer = socket.socketpair()
            with request, peer:
                with patch.object(http.server.ThreadingHTTPServer, "process_request", side_effect=RuntimeError), \
                        patch.object(server, "handle_error") as log:
                    server.process_request(request, ("127.0.0.1", 1))
                    log.assert_called_once()
                self.assertEqual(request.fileno(), -1)
                self.assertTrue(server.slots.acquire(blocking=False))

    def test_keepalive_capacity_is_independent_of_inference_queue(self):
        with EmbeddingHTTP(("127.0.0.1", 0), None) as server:
            for _ in range(MAX_QUEUE):
                self.assertTrue(server.slots.acquire(blocking=False))
            worker = threading.Thread(target=server.serve_forever, kwargs={"poll_interval": 0.01})
            worker.start()
            client = http.client.HTTPConnection(*server.server_address, timeout=1)
            try:
                for _ in range(2):
                    client.request("GET", "/health")
                    response = client.getresponse()
                    self.assertEqual(response.status, 200)
                    self.assertFalse(response.will_close)
                    response.read()
            finally:
                client.close()
                server.shutdown()
                worker.join()


if __name__ == "__main__":
    unittest.main()
