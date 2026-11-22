
from __future__ import annotations

import argparse
import ast
from collections import deque
from concurrent.futures import Future
from contextlib import nullcontext
import hashlib
import json
from pathlib import Path
import subprocess
import tempfile
from types import SimpleNamespace
from typing import cast
import unittest


HERE = Path(__file__).resolve().parent
PATCH = HERE / "ready-first-token-drain.patch"
MANIFEST = HERE / "build-manifest.json"


class SimulatedClock:
    def __init__(self):
        self.now_ns = 100_000_000
        self.sleeps = []

    def perf_counter_ns(self):
        return self.now_ns

    def sleep(self, duration):
        self.sleeps.append(duration)


def load_engine_class(source, patched):
    tree = ast.parse(source)
    classes = {node.name: node for node in tree.body if isinstance(node, ast.ClassDef)}
    methods = {
        node.name: node
        for name in ("EngineCore", "EngineCoreProc")
        for node in classes[name].body
        if isinstance(node, ast.FunctionDef)
    }
    required = ("step_with_batch_queue", "_process_engine_step", "shutdown")
    if patched:
        required += (
            "_routecache_enable_first_token_drain",
            "_routecache_first_tokens_in_batch",
            "_routecache_record_first_token_probe",
        )
    generated = "from __future__ import annotations\nclass Engine:\n"
    for name in required:
        generated += "    " + ast.get_source_segment(source, methods[name]) + "\n\n"
    clock = SimulatedClock()
    messages = []
    scope = {
        "time": clock,
        "logger": SimpleNamespace(info=lambda fmt, *args: messages.append(fmt % args)),
        "RequestStatus": SimpleNamespace(RUNNING="running"),
        "Future": Future,
        "ModelRunnerOutput": object,
        "cast": cast,
    }
    exec(compile(generated, "<captured EngineCore methods>", "exec"), scope)
    return scope["Engine"], clock, messages


def done_future(value):
    result = Future()
    result.set_result(value)
    return result


def engine_config():
    return SimpleNamespace(
        parallel_config=SimpleNamespace(
            distributed_executor_backend="uni",
            tensor_parallel_size=1,
            pipeline_parallel_size=1,
            data_parallel_size=1,
        ),
        ec_transfer_config=None,
    )


class EngineFixture:
    def __init__(
        self,
        source,
        *,
        mode="off",
        head_ready=True,
        request_fields=None,
        has_requests=True,
        head_structured=False,
        packets=None,
        patched=True,
    ):
        engine_type, self.clock, self.messages = load_engine_class(source, patched)
        self.engine = engine = engine_type()
        self.events = []
        self.sent = []
        self.head = Future()
        self.head_output = SimpleNamespace(
            pending_structured_output_tokens=head_structured,
            num_scheduled_tokens={"first": 48},
        )
        self.next_output = SimpleNamespace(
            pending_structured_output_tokens=False,
            num_scheduled_tokens={"other": 1},
            total_num_scheduled_tokens=1,
        )
        self.real_packets = {0: ["first-token"]} if packets is None else packets
        self.request = SimpleNamespace(
            use_structured_output=False,
            status="running",
            num_output_tokens=0,
            num_output_placeholders=1,
            is_prefill_chunk=False,
            discard_latest_async_tokens=False,
        )
        for key, value in (request_fields or {}).items():
            setattr(self.request, key, value)
        if head_ready:
            self.head.set_result("old batch output")
        engine.batch_queue = deque(
            [(self.head, self.head_output, done_future("old launch result"))], maxlen=2
        )
        engine.batch_queue_size = 2
        engine.async_scheduling = True
        engine.is_ec_consumer = True
        engine.is_pooling_model = False
        engine.use_spec_decode = False
        engine.log_error_detail = lambda _: nullcontext()
        engine.log_iteration_details = lambda _: nullcontext()
        engine._process_aborts_queue = lambda: self.events.append("aborts")
        engine.output_queue = SimpleNamespace(put_nowait=self.sent.append)
        engine.post_step = lambda executed: self.events.append(("post", executed))
        engine.step_fn = engine.step_with_batch_queue
        engine.structured_output_manager = SimpleNamespace(clear_backend=lambda: self.events.append("clear"))
        engine.scheduler = SimpleNamespace(
            requests={"first": self.request},
            has_requests=lambda: has_requests,
            has_unfinished_requests=lambda: True,
            schedule=self.schedule,
            get_grammar_bitmask=lambda _: None,
            update_from_output=self.update,
            shutdown=lambda: self.events.append("scheduler shutdown"),
        )
        engine.model_executor = SimpleNamespace(
            execute_model=self.execute,
            sample_tokens=self.sample,
            shutdown=lambda: self.events.append("worker shutdown"),
        )
        engine._routecache_first_token_drain_mode = mode
        engine._routecache_drained_first_token = False
        if patched and mode != "off":
            engine._routecache_enable_first_token_drain(engine_config(), None)

    def schedule(self):
        self.events.append("schedule")
        return self.next_output

    def execute(self, scheduled, non_block):
        if scheduled is not self.next_output or not non_block:
            raise AssertionError("unexpected host execution")
        self.events.append("execute")
        self.clock.now_ns += 15_000_000
        if not self.head.done():
            self.head.set_result("old batch output")
        return done_future("new launch result")

    def sample(self, mask, non_block):
        if mask is not None or not non_block:
            raise AssertionError("unexpected sampling")
        self.events.append("sample")
        return done_future("next batch output")

    def update(self, scheduled, output):
        if scheduled is not self.head_output or output != "old batch output":
            raise AssertionError("queue order changed")
        self.events.append("update")
        return self.real_packets


class ReadyDrainTests(unittest.TestCase):
    original = ""
    patched = ""

    def test_off_matches_captured_branch(self):
        old = EngineFixture(self.original, patched=False)
        new = EngineFixture(self.patched)
        self.assertEqual(new.engine._process_engine_step(), old.engine._process_engine_step())
        self.assertEqual(new.events, old.events)
        self.assertEqual(new.sent, old.sent)
        self.assertEqual(len(new.engine.batch_queue), 1)
        self.assertEqual(new.messages, [])
        self.assertEqual(new.clock.sleeps, old.clock.sleeps)

    def test_observe_keeps_order_and_quantifies_ready_dwell(self):
        case = EngineFixture(self.patched, mode="observe")
        self.assertTrue(case.engine._process_engine_step())
        self.assertEqual(case.events, ["schedule", "execute", "sample", "aborts", "update", ("post", True)])
        stats = case.engine._routecache_first_token_drain_stats
        self.assertEqual(stats["ready_before_submit"], 1)
        self.assertEqual(stats["ready_before_submit_delay_ns"], 15_000_000)
        self.assertEqual(stats["max_ready_before_submit_delay_ns"], 15_000_000)
        self.assertEqual(stats["drained_batches"], 0)

    def test_ready_first_token_is_delivered_before_new_submission(self):
        case = EngineFixture(self.patched, mode="on")
        self.assertFalse(case.engine._process_engine_step())
        self.assertEqual(case.events, ["aborts", "update", ("post", False)])
        self.assertEqual(case.sent, [(0, ["first-token"])])
        self.assertEqual(case.clock.sleeps, [])
        self.assertEqual(len(case.engine.batch_queue), 0)
        self.assertEqual(case.engine._routecache_first_token_drain_stats["drained_batches"], 1)

    def test_ready_during_next_submission_keeps_original_flow(self):
        case = EngineFixture(self.patched, mode="on", head_ready=False)
        self.assertTrue(case.engine._process_engine_step())
        self.assertEqual(case.events[:3], ["schedule", "execute", "sample"])
        stats = case.engine._routecache_first_token_drain_stats
        self.assertEqual(stats["ready_before_submit"], 0)
        self.assertEqual(stats["ready_during_submit"], 1)
        self.assertEqual(stats["drained_batches"], 0)

    def test_decode_partial_discarded_structured_and_finished_keep_original_flow(self):
        for fields in (
            {"num_output_tokens": 2}, {"is_prefill_chunk": True},
            {"discard_latest_async_tokens": True}, {"use_structured_output": True},
            {"status": "finished"}, {"num_output_placeholders": 0},
        ):
            with self.subTest(fields=fields):
                case = EngineFixture(self.patched, mode="on", request_fields=fields)
                self.assertTrue(case.engine._process_engine_step())
                self.assertEqual(case.events[:3], ["schedule", "execute", "sample"])
                self.assertEqual(case.engine._routecache_first_token_drain_stats["eligible_batches"], 0)
        case = EngineFixture(self.patched, mode="on", head_structured=True)
        self.assertTrue(case.engine._process_engine_step())
        self.assertEqual(case.engine._routecache_first_token_drain_stats["eligible_batches"], 0)

    def test_no_pending_work_retains_existing_idle_yield(self):
        case = EngineFixture(self.patched, mode="on", has_requests=False)
        self.assertFalse(case.engine._process_engine_step())
        self.assertEqual(case.events, ["aborts", "update", ("post", False)])
        self.assertEqual(case.clock.sleeps, [0.001])
        self.assertEqual(case.engine._routecache_first_token_drain_stats["drained_batches"], 0)

    def test_drain_without_durable_output_retains_idle_yield(self):
        case = EngineFixture(self.patched, mode="on", packets={})
        self.assertFalse(case.engine._process_engine_step())
        self.assertEqual(case.clock.sleeps, [0.001])
        self.assertEqual(case.sent, [])

    def test_ready_future_error_stays_an_error(self):
        case = EngineFixture(self.patched, mode="on")
        prior = Future()
        prior.set_exception(RuntimeError("first batch failed"))
        case.engine.batch_queue[0] = (prior, case.head_output, done_future("launch"))
        with self.assertRaisesRegex(RuntimeError, "first batch failed"):
            case.engine._process_engine_step()
        self.assertEqual(case.events, [])
        self.assertEqual(case.sent, [])

    def test_unsupported_engine_and_misspelled_mode_fail_at_startup(self):
        for field, value in (("async_scheduling", False), ("batch_queue_size", 1),
                             ("use_spec_decode", True), ("is_pooling_model", True)):
            with self.subTest(field=field):
                case = EngineFixture(self.patched, mode="on")
                setattr(case.engine, field, value)
                with self.assertRaisesRegex(ValueError, "single-rank Async UniProc"):
                    case.engine._routecache_enable_first_token_drain(engine_config(), None)
        case = EngineFixture(self.patched, mode="on")
        config = engine_config()
        config.parallel_config.tensor_parallel_size = 2
        with self.assertRaisesRegex(ValueError, "single-rank Async UniProc"):
            case.engine._routecache_enable_first_token_drain(config, None)
        with self.assertRaisesRegex(ValueError, "single-rank Async UniProc"):
            case.engine._routecache_enable_first_token_drain(engine_config(), object())
        case.engine._routecache_first_token_drain_mode = "typo"
        with self.assertRaisesRegex(ValueError, "must be off, observe or on"):
            case.engine._routecache_enable_first_token_drain(engine_config(), None)

    def test_shutdown_reports_last_incomplete_sampling_interval(self):
        case = EngineFixture(self.patched, mode="on")
        case.engine._process_engine_step()
        case.engine.shutdown()
        self.assertIn("final stats", case.messages[-1])
        self.assertIn("'drained_batches': 1", case.messages[-1])
        self.assertEqual(case.events[-3:], ["clear", "worker shutdown", "scheduler shutdown"])


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--source-bundle", type=Path, required=True)
    parsed = parser.parse_args()
    manifest = json.loads(MANIFEST.read_bytes())
    bundle = parsed.source_bundle.read_bytes()
    if hashlib.sha256(bundle).hexdigest() != manifest["source_bundle_sha256"]:
        parser.error("captured source bundle SHA-256 mismatch")
    if hashlib.sha256(PATCH.read_bytes()).hexdigest() != manifest["patch_sha256"]:
        parser.error("patch SHA-256 mismatch")
    core = json.loads(bundle)["sources"]["v1/engine/core.py"].encode("utf8")
    if hashlib.sha256(core).hexdigest() != manifest["core_before_sha256"]:
        parser.error("captured core.py SHA-256 mismatch")
    with tempfile.TemporaryDirectory(prefix="routecache-vllm-patch-") as name:
        target = Path(name) / "vllm/v1/engine/core.py"
        target.parent.mkdir(parents=True)
        target.write_bytes(core)
        for flags in (["--check"], []):
            subprocess.run(
                ["git", "-c", "core.autocrlf=false", "-C", name, "apply",
                 "--whitespace=error-all", *flags, str(PATCH)],
                check=True,
            )
        candidate = target.read_bytes()
        if hashlib.sha256(candidate).hexdigest() != manifest["core_candidate_sha256"]:
            parser.error("built candidate SHA-256 mismatch")
    compile(candidate, "vllm/v1/engine/core.py", "exec")
    ReadyDrainTests.original = core.decode("utf8")
    ReadyDrainTests.patched = candidate.decode("utf8")
    suite = unittest.defaultTestLoader.loadTestsFromTestCase(ReadyDrainTests)
    result = unittest.TextTestRunner(verbosity=2).run(suite)
    raise SystemExit(0 if result.wasSuccessful() else 1)


if __name__ == "__main__":
    main()
