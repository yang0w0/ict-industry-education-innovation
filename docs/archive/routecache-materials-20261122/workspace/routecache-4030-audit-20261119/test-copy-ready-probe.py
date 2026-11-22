"""Exercise the Linux observer around hash-pinned vLLM code with fake CUDA events."""

import ast
from collections import deque
from concurrent.futures import Future
from contextlib import nullcontext
from hashlib import sha256
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory, gettempdir
from threading import Lock
from types import ModuleType, SimpleNamespace
from typing import cast
import unittest
from urllib.error import URLError
from urllib.request import urlopen

from build_copy_probe import stage
from copy_ready_probe import CopyReadyProbe, EVENT
from copy_ready_report import classify, load


NAMES = ("vllm.v1.engine.core", "vllm.v1.executor.uniproc_executor", "vllm.v1.worker.gpu_model_runner")


def member(source, class_name, member_name=None):
    tree = ast.parse(source.read_bytes())
    cls = next(n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == class_name)
    return next(n for n in cls.body if isinstance(n, ast.FunctionDef) and n.name == member_name) if member_name else cls


class CopyReadyTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        temp = TemporaryDirectory(prefix="routecache-copy-observer-")
        cls.addClassCleanup(temp.cleanup)
        cls.directory = Path(temp.name)
        cls.staged = cls.directory / "overlay"
        stage(cls.staged)
        receipt = json.loads((cls.staged / "receipt.json").read_bytes())
        cls.pins = receipt["engine_source_pins"]
        cls.sources = {}
        for name in NAMES:
            relative = name.replace(".", "/") + ".py"
            expected = cls.pins[relative]
            cached = Path(gettempdir()) / f"routecache-vllm-v023-{expected}.py"
            if cached.is_file():
                data = cached.read_bytes()
            else:
                url = "https://raw.githubusercontent.com/vllm-project/vllm/v0.23.0/" + relative
                for attempt in range(3):
                    try:
                        with urlopen(url, timeout=10) as fd:
                            data = fd.read()
                        break
                    except (URLError, TimeoutError):
                        if attempt == 2:
                            raise
            if sha256(data).hexdigest() != expected:
                raise ValueError(f"Unexpected source identity: {name}")
            if not cached.is_file():
                cached.write_bytes(data)
            source = cls.directory / Path(relative).name
            source.write_bytes(data)
            cls.sources[name] = source

    def setup_engine(self, transition, *, enabled=True, budget=8, invalid_pin=False):
        core_module = ModuleType(NAMES[0])
        executor_module = ModuleType(NAMES[1])
        core_module.__file__ = str(self.sources[NAMES[0]])
        executor_module.__file__ = str(self.sources[NAMES[1]])
        step = member(self.sources[NAMES[0]], "EngineCore", "step_with_batch_queue")
        future = member(self.sources[NAMES[1]], "AsyncOutputFuture")
        native = dict(Future=Future, cast=cast, ModelRunnerOutput=object, EngineCoreOutputs=object, AsyncModelRunnerOutput=object)
        exec(compile(ast.Module(body=[step, future], type_ignores=[]), "native_vllm", "exec"), native)
        core_module.EngineCore = type("EngineCore", (), {step.name: native[step.name]})
        executor_module.AsyncOutputFuture = native[future.name]
        core_module.RequestStatus = SimpleNamespace(RUNNING="running")
        operations, records = [], []
        state = SimpleNamespace(ready=transition == "entry", now=0)

        class ReadyEvent:
            def query(self):
                if transition == "unknown":
                    raise RuntimeError("Test CUDA query failure")
                return state.ready

            def synchronize(self):
                raise AssertionError("Observer synchronized CUDA")

        def get_output():
            operations.append("result")
            state.ready = True
            if transition == "error":
                raise ValueError("Original future failed")
            return "first"

        class Executor:
            def execute_model(self, output, *, non_block=True):
                operations.append("execute")
                if transition == "execute":
                    state.ready = True
                return Future()

            def sample_tokens(self, grammar, *, non_block=True):
                operations.append("sample")
                if transition == "sample":
                    state.ready = True
                return executor_module.AsyncOutputFuture(SimpleNamespace(), True)

        executor_module.UniProcExecutor = Executor
        scheduler = SimpleNamespace(requests={"first": SimpleNamespace(status="running", num_output_tokens=0,
                                     num_output_placeholders=1, is_prefill_chunk=not enabled, async_tokens_to_discard=0)},
                                    get_kv_connector=lambda: None, has_requests=lambda: True,
                                    schedule=lambda: SimpleNamespace(total_num_scheduled_tokens=1, pending_structured_output_tokens=False),
                                    get_grammar_bitmask=lambda _: None,
                                    update_from_output=lambda _, result: {0: result})
        output = SimpleNamespace(has_structured_output_requests=False)
        old = executor_module.AsyncOutputFuture(SimpleNamespace(async_copy_ready_event=ReadyEvent(), get_output=get_output), True)
        core = core_module.EngineCore()
        core.batch_queue = deque([(old, output, None)], maxlen=2)
        core.model_executor = Executor()
        core.scheduler = scheduler
        core.vllm_config = SimpleNamespace(parallel_config=SimpleNamespace(distributed_executor_backend="uni",
                                             data_parallel_size=1), ec_transfer_config=None)
        core.batch_queue_size, core.is_pooling_model, core.is_ec_consumer, core.async_scheduling = 2, False, True, True
        core.log_error_detail = core.log_iteration_details = lambda _: nullcontext()
        core._process_aborts_queue = lambda: operations.append("aborts")

        def stamp():
            state.now += 10_000
            return state.now

        trace = SimpleNamespace(emit=SimpleNamespace(role="G", until=999_999_999), stamp=stamp,
                                lock=Lock(), active=lambda: True,
                                submitted={id(output): SimpleNamespace(owner=scheduler, output=output, number=1, tracked={"first"})},
                                record=lambda event, **fields: records.append(dict(event=event, **fields)))
        pins = {} if invalid_pin else self.pins
        probe = CopyReadyProbe(trace, budget, pins)
        probe.install_executor(executor_module)
        probe.install_core(core_module)
        return core, operations, records

    def test_core_order_and_copy_transition_categories(self):
        for transition, expected in (
            ("entry", "ready_before_scheduler_refill"), ("execute", "became_ready_during_new_execute"),
            ("sample", "became_ready_during_new_sampling"), ("result", "copy_pending_at_result_call"),
            ("unknown", "unknown_readiness"),
        ):
            with self.subTest(transition=transition):
                core, operations, records = self.setup_engine(transition)
                self.assertEqual(core.step_with_batch_queue(), ({0: "first"}, True))
                self.assertEqual(operations, ["execute", "sample", "result", "aborts"])
                self.assertEqual(len(core.batch_queue), 1)
                self.assertEqual(len(records), 1)
                label, values = classify(records[0])
                self.assertEqual(label, expected)
                self.assertEqual(values["native_result_wall_ms"], .01)

    def test_partial_prefill_and_zero_budget_do_not_probe(self):
        for flags in (dict(enabled=False), dict(budget=0)):
            core, _, records = self.setup_engine("entry", **flags)
            self.assertEqual(core.step_with_batch_queue(), ({0: "first"}, True))
            self.assertEqual(records, [])

    def test_observer_does_not_absorb_native_future_error(self):
        core, operations, records = self.setup_engine("error")
        with self.assertRaisesRegex(ValueError, "Original future failed"):
            core.step_with_batch_queue()
        self.assertEqual(operations, ["execute", "sample", "result"])
        self.assertEqual(classify(records[0])[0], "result_unobserved_or_failed")

    def test_runtime_source_pin_rejects_incompatible_module(self):
        with self.assertRaisesRegex(ValueError, "source pin mismatch"):
            self.setup_engine("entry", invalid_pin=True)

    def test_native_step_join_counts_requests_and_detects_clock_errors(self):
        core, _, records = self.setup_engine("execute")
        core.step_with_batch_queue()
        record = records[0] | dict(port=19011, pid=9)
        self.assertEqual(record["event"], EVENT)
        mixed = dict(record, entry_ready=1, execute_in_ready=0)
        self.assertEqual(classify(mixed)[0], "invalid_clock_or_state")
        with TemporaryDirectory() as work:
            path = Path(work) / "G-engine-19011-9.jsonl"
            payload = [dict(event="anchor", port=19011, pid=9), record]
            for step, key in ((1, "a"), (1, "b"), (2, "c")):
                payload.append(dict(event="step_first_accept", step=step, internal=key, port=19011, pid=9))
            path.write_text("\n".join(json.dumps(r) for r in payload), encoding="utf-8")
            result = load(path)
        self.assertEqual(result["all_native_first_accepts"], 3)
        self.assertEqual(result["joined_requests_by_class"], {"became_ready_during_new_execute": 2})

    def test_staged_bootstrap_enables_private_event_only_when_requested(self):
        program = '''
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import cpu_chain, cpu_chain_hooks
from copy_ready_probe import EVENT, NUMERIC
with TemporaryDirectory() as t:
    root = Path(t)
    (root / "secret").write_text("00" * 32)
    os.environ["ROUTECACHE_CPU_CHAIN_ENGINE"] = t
    os.environ["ROUTECACHE_CPU_CHAIN_PORT"] = "19011"
    os.environ["ROUTECACHE_CPU_CHAIN_STEPS"] = "1"
    seen = []
    cpu_chain.clock = lambda: {}
    cpu_chain_hooks.install = lambda emit, stamp, extras: seen.append((emit, extras))
    for limit in ("0", "50"):
        os.environ["ROUTECACHE_CPU_CHAIN_COPY_READY_MAX"] = limit
        cpu_chain.bootstrap()
    disabled, enabled = seen
    assert EVENT not in disabled[0].events and "vllm.v1.engine.core" not in disabled[1]
    assert EVENT in enabled[0].events and NUMERIC.issubset(enabled[0].numeric)
    assert "vllm.v1.engine.core" in enabled[1] and "vllm.v1.worker.gpu_model_runner" in enabled[1]
'''
        env = {k: v for k, v in os.environ.items() if not k.startswith("ROUTECACHE_CPU_CHAIN_")}
        result = subprocess.run([sys.executable, "-B", "-c", program], cwd=self.staged, env=env,
                                text=True, capture_output=True, check=False)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)


if __name__ == "__main__":
    unittest.main()
