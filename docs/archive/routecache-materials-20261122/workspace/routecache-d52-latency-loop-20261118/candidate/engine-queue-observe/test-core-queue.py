"""CPU-only checks using methods extracted from the exact patched native core."""

from __future__ import annotations

import ast
from concurrent.futures import CancelledError, Future
from hashlib import sha256
import json
import logging
from pathlib import Path
import queue
import subprocess
import sys
from tempfile import TemporaryDirectory
from threading import Event, Thread
from types import SimpleNamespace
from typing import cast
import unittest
from unittest.mock import Mock, patch


HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parents[1] / "runner"), str(HERE.parent / "first-token-drain")]

import routecache_core_queue as trace
import test_first_token_drain as fixtures


TOKEN = "c" * 32


def load_methods(source):
    original = source.read_bytes()
    if sha256(original).hexdigest() != fixtures.BASE_SHA256:
        raise ValueError("Unexpected source for the native core queue fixture")
    with TemporaryDirectory() as tmp:
        core = Path(tmp) / "vllm/v1/engine/core.py"
        core.parent.mkdir(parents=True)
        core.write_bytes(original)
        subprocess.run(["git", "-c", "core.autocrlf=false", "apply", str(HERE / "core-observe.patch")], cwd=tmp, check=True)
        program = ast.parse(core.read_bytes())
    methods = [
        member for cls in program.body if isinstance(cls, ast.ClassDef) and cls.name in ("EngineCore", "EngineCoreProc")
        for member in cls.body if isinstance(member, ast.FunctionDef)
        and member.name in ("step_with_batch_queue", "_process_input_queue", "process_input_sockets")
    ]
    env = dict(_rc_queue=trace, Future=Future, cast=cast, ModelRunnerOutput=object,
               RequestStatus=SimpleNamespace(RUNNING=fixtures.RUNNING), EngineCoreRequestType=SimpleNamespace(ADD="add"),
               queue=queue, DEBUG=logging.DEBUG, logger=logging.getLogger(__name__))
    exec(compile(ast.Module(body=methods, type_ignores=[]), str(source), "exec"), env)
    return env


class CoreQueueFixture(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.candidate = load_methods(CORE_SOURCE)
        cls.candidate["_routecache_has_pending_first_token"] = lambda *_: False

    def setUp(self):
        tmp = self.enterContext(TemporaryDirectory())
        self.root = Path(tmp)
        self.phase = self.root / "phase.json"
        self.now = 0
        self.enterContext(patch.object(trace, "stamp", side_effect=self.stamp))
        self.enterContext(patch.object(trace, "clock", return_value={
            "boot": "test-boot", "time_ns_id": "test-clock", "aiperf_mono_confirmed": True, "perf_bracket_ns": 0}))
        observer = trace.Observer(self.phase, self.root, 19011, "22" * 32)
        self.enterContext(patch.object(trace, "_observer", observer))

    def stamp(self):
        self.now += trace.POLL_NS + 1
        return self.now

    def arm(self, mode="observe"):
        self.phase.write_text(json.dumps(dict(role="G", until=self.now + 10**10,
                                             core_queue=dict(token=TOKEN, mode=mode))), encoding="utf-8")

    def rows(self):
        return [json.loads(line) for log in self.root.glob("*.jsonl") for line in log.read_bytes().splitlines()]

    def core(self, copy_event, *, cancel=False, abort=False, request=None):
        request = fixtures.request() if request is None else request
        core, events = fixtures.FirstTokenDrainTest.core(self, request, abort=abort)
        core.async_scheduling = True
        core.vllm_config = SimpleNamespace(
            parallel_config=SimpleNamespace(distributed_executor_backend="uni", data_parallel_size=1),
            ec_transfer_config=None)
        core.scheduler.get_kv_connector = lambda: None
        head = core.batch_queue[-1][0]
        head.done = lambda: False
        head.async_output = SimpleNamespace(async_copy_ready_event=copy_event)
        if cancel:
            def result():
                events.append(("result", "head"))
                raise CancelledError()
            head.result = result
        return core, events

    def test_disabled_lease_leaves_native_overlap_and_emits_nothing(self):
        self.arm("off")
        event = SimpleNamespace(query=Mock(return_value=True))
        core, events = self.core(event)
        self.assertEqual(self.candidate["step_with_batch_queue"](core), ({0: "head"}, True))
        self.assertEqual(events[:2], [("execute", "newer"), ("result", "head")])
        self.assertIsNone(trace.recv_boundary())
        event.query.assert_not_called()
        self.assertEqual(self.rows(), [])

    def test_ready_probe_and_actual_result_share_the_exact_head(self):
        self.arm()
        event = SimpleNamespace(query=Mock(return_value=True))
        core, events = self.core(event)
        self.assertEqual(self.candidate["step_with_batch_queue"](core), ({0: "head"}, True))
        _, submit, result = self.rows()
        self.assertEqual((submit["event"], result["event"]), ("head_submit", "head_result"))
        self.assertEqual(submit["head"], result["head"])
        self.assertLess(submit["probe_at"], submit["at"])
        self.assertLess(submit["at"], result["begin_at"])
        self.assertIs(submit["copy_ready"], True)
        self.assertIs(submit["future_done"], False)
        self.assertIs(submit["pending_first"], True)
        self.assertEqual(events[:2], [("execute", "newer"), ("result", "head")])
        event.query.assert_called_once_with()

    def test_pending_and_unknown_readiness_preserve_native_order_and_abort(self):
        self.arm()
        for event in (None, SimpleNamespace(query=lambda: False),
                      SimpleNamespace(query=Mock(side_effect=RuntimeError("probe failed")))):
            with self.subTest(event=event):
                core, events = self.core(event, abort=True)
                self.assertEqual(self.candidate["step_with_batch_queue"](core), ({}, True))
                self.assertEqual(events, [("execute", "newer"), ("result", "head"), ("aborts", None),
                                          ("consume", "head")])
        self.assertEqual([row["copy_ready"] for row in self.rows() if row["event"] == "head_submit"],
                         [None, False, None])

    def test_future_cancel_propagates_and_does_not_look_consumed(self):
        self.arm()
        core, events = self.core(None, cancel=True)
        with self.assertRaises(CancelledError):
            self.candidate["step_with_batch_queue"](core)
        self.assertEqual(events, [("execute", "newer"), ("result", "head")])
        self.assertIs(self.rows()[-1]["returned"], False)

    def test_decode_head_skips_the_copy_query(self):
        self.arm()
        event = SimpleNamespace(query=Mock(return_value=True))
        core, _ = self.core(event, request=fixtures.request(num_output_tokens=1))
        self.assertEqual(self.candidate["step_with_batch_queue"](core), ({0: "head"}, True))
        event.query.assert_not_called()
        self.assertIs(self.rows()[1]["pending_first"], False)
        self.assertIsNone(self.rows()[1]["copy_ready"])

    def test_concurrent_get_can_precede_the_producer_return(self):
        self.arm()
        published, handled = Event(), Event()
        request = (SimpleNamespace(request_id="private-text-17"), 0)
        failures = []

        class PausedProducer(queue.Queue):
            def put_nowait(self, item):
                super().put_nowait(item)
                published.set()
                if not handled.wait(timeout=5):
                    raise TimeoutError("Fixture consumer did not run")

        input_queue = PausedProducer()

        def producer():
            try:
                trace.put_boundary(trace.recv_boundary(), "add", request, input_queue)
            except BaseException as error:
                failures.append(error)

        def handle(kind, actual):
            self.assertEqual(kind, "add")
            self.assertIs(actual, request)
            handled.set()

        worker = Thread(target=producer)
        worker.start()
        try:
            self.assertTrue(published.wait(timeout=5))
            core = SimpleNamespace(input_queue=input_queue, has_work=handled.is_set, is_running=lambda: True,
                                   _notify_idle_state_callbacks=lambda: None, process_input_queue_block=True,
                                   _handle_client_request=handle)
            self.candidate["_process_input_queue"](core)
        finally:
            handled.set()
            worker.join(timeout=5)
        self.assertFalse(worker.is_alive())
        self.assertEqual(failures, [])
        _, got, put = self.rows()
        self.assertEqual((got["event"], put["event"]), ("intake_get", "intake_put"))
        self.assertEqual(got["internal"], put["internal"])
        self.assertNotIn("private-text-17", json.dumps(self.rows()))
        self.assertLess(put["put_begin_at"], got["at"])
        self.assertLess(got["at"], put["at"])

    def test_expired_or_replaced_lease_cannot_publish_stale_intake(self):
        self.arm()
        sample = trace.recv_boundary()
        self.arm("off")
        trace.put_boundary(sample, "add", (SimpleNamespace(request_id="private"), 0), queue.Queue())
        self.assertEqual(self.rows(), [])


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit(f"Usage: {Path(__file__).name} /path/to/unmodified/vllm/v1/engine/core.py")
    CORE_SOURCE = Path(sys.argv[1]).resolve(strict=True)
    unittest.main(argv=sys.argv[:1], verbosity=2)
