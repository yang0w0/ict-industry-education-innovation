"""Small pure/mock checks for a fresh two-arm C128 timing-ON pair."""

import ast
import base64
import copy
import json
import sys
import tempfile
import time
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

import s04_audit_v2 as audit
import s06_pair_v2 as pair


def on_events():
    diagnostic = {"contract": "mock_decode_v1", "generation_complete": True, "output_work_unit": "mock_output_work_unit", "output_work_units": 128, "decode_wall_ms": 1024}
    return [{"choices": [{"delta": {"content": "mock"}}]}, {"choices": [{"delta": {"content": "body"}}]}, {"choices": [{"finish_reason": "stop"}]}, {"usage": {"completion_tokens": 128}, "mock_diagnostic": diagnostic}, "[DONE]"]


class S04Tests(unittest.TestCase):
    def test_ON_wire_target_required_and_units_kept_separate(self):
        values = on_events()
        def raw(events):
            return {"start_perf_ns": 0, "responses": [{"perf_ns": 1000000 + i * 127000000, "packets": [{"value": e if isinstance(e, str) else json.dumps(e)}]} for i, e in enumerate(events)]}
        facts = audit.stream_facts(raw(values))
        self.assertEqual(facts["wire_target"]["DMS"], 8)
        self.assertEqual(facts["tpot_work_unit_ms"], 1)
        self.assertEqual(facts["block_interval_ms"], 127)
        missing = copy.deepcopy(values)
        missing[3].pop("mock_diagnostic")
        with self.assertRaises(ValueError):
            audit.stream_facts(raw(missing))
        bad = copy.deepcopy(values)
        bad[3]["mock_diagnostic"]["output_work_units"] = 64
        with self.assertRaises(ValueError):
            audit.stream_facts(raw(bad))

    def test_actual_arm_original_start_order_four_ON_primes_and_no_extra_calls(self):
        plan, _, _ = pair.load_plan()
        with tempfile.TemporaryDirectory(dir=pair.HERE) as temporary:
            args = SimpleNamespace(output=Path(temporary), key_env="UNUSED")
            runner = pair.Runner.__new__(pair.Runner)
            pair.FixtureRunner.__init__(runner, args, {}, {}, [], "dummy")
            runner.deadline = time.monotonic() + 1200
            runner.plan, runner.http_ordinals = plan, {}
            runner.primes = [{"intent_id": str(i), "prompt": "mock-only"} for i in range(4)]
            runner.psutil = SimpleNamespace(virtual_memory=lambda: SimpleNamespace(available=4 * 2**30), cpu_percent=lambda: 0)
            runner.records = {a: {"state": "NOT_RUN"} for a in pair.ORDER}
            runner.inputs, runner.labels = [], []
            events = []
            def start(name, argv, folder, **kwargs):
                events.append(("start", name))
                if name.startswith("mock-"):
                    self.assertEqual(argv[-2:], ["-diagnostic-timings", "-stage-timing-header"])
                if name == "aiperf":
                    (folder / "aiperf").mkdir()
                    pair.save(folder / "aiperf/profile_export_aiperf.json", {"is_complete": True})
                return SimpleNamespace(name=name, wait=lambda seconds: 0, poll=lambda: 0 if name in ("check-config", "aiperf") else None)
            runner.start = start
            runner.admin = lambda arm, port, path, *args: events.append(("health200", port))
            data = "".join("data: " + (e if isinstance(e, str) else json.dumps(e)) + "\n\n" for e in on_events()).encode()
            runner.request = Mock(return_value={"status": 200, "headers": {"x-mock-stage-timing": "mock-only"}, "body_base64": base64.b64encode(data).decode()})
            runner.snapshots = Mock(return_value={"nodes": [{"completed": 40}] * 4})
            runner.post_run_model_state = Mock(return_value={"status": "UNKNOWN"})
            runner.clean_job = Mock(return_value={})
            with patch.object(pair, "port_state", return_value={str(p): "FREE_AT_CHECK" for p in pair.PORTS}), patch.object(pair, "OwnedJob"), patch.object(pair, "cleanup_failed", return_value=False), patch.object(pair, "audit_arm", return_value={"summary": {"issues": [], "p99_ms": 1, "p50_ms": 1}}), patch.object(pair.time, "sleep"):
                runner.arm("RR")
            expected = [("start", "check-config")]
            for i, port in enumerate(pair.PORTS[:4]):
                expected += [("start", "mock-" + str(i + 1)), ("health200", port)]
            expected += [("start", "gateway"), ("health200", 19490), ("start", "aiperf")]
            self.assertEqual(events, expected)
            self.assertEqual(runner.request.call_count, 4)
            self.assertEqual(pair.ORDER, ("RR", "service_curve"))

    def test_original_argv_environment_and_exact_gates_unchanged(self):
        old_runner = ast.parse((pair.HERE / "sched_qualification_v3.py").read_text(encoding="utf-8-sig"))
        new_runner = ast.parse((pair.HERE / "s06_pair_v2.py").read_text(encoding="utf-8-sig"))
        old_audit = ast.parse((pair.HERE / "sched_audit_v2.py").read_text(encoding="utf-8-sig"))
        new_audit = ast.parse((pair.HERE / "s04_audit_v2.py").read_text(encoding="utf-8-sig"))
        def node(tree, name):
            return next(n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef) and n.name == name)
        for name in ("aiperf_command", "environment", "ready", "request"):
            self.assertEqual(ast.dump(node(old_runner, name)), ast.dump(node(new_runner, name)))
        for name in ("nearest", "compare", "verify_echo_ttft", "interval_diagnostic"):
            self.assertEqual(ast.dump(node(old_audit, name)), ast.dump(node(new_audit, name)))
        plan, _, _ = pair.load_plan()
        self.assertEqual(plan["files"]["gateway"]["sha256"], "3b63c5d394a1419b39032f096acab58ccffae1bc558dc3db43cf5fe625636621")
        self.assertEqual(plan["max_arms"], 2)
        cfg=pair.read(plan["files"]["service_curve_config"]["path"])
        self.assertEqual(cfg["routing"]["service_curve"]["ttft_queue_mode"], "observed")
        self.assertEqual(cfg["logging"], {"level":"warn","access_log":False})

    def test_post_run_diagnostic_only_after_exit_export_drain_before_cleanup(self):
        plan, _, _ = pair.load_plan()
        for arm, condition in (("RR", "ok"), ("service_curve", "ok"), ("service_curve", "diagnostic_error"),
                               ("RR", "exit1"), ("RR", "incomplete"), ("service_curve", "not_drained")):
            with self.subTest(arm=arm, condition=condition), tempfile.TemporaryDirectory(dir=pair.HERE) as temporary:
                args = SimpleNamespace(output=Path(temporary), key_env="UNUSED")
                runner = pair.Runner.__new__(pair.Runner)
                pair.FixtureRunner.__init__(runner, args, {}, {}, [], "dummy")
                runner.deadline = time.monotonic() + 1200
                runner.plan, runner.http_ordinals, runner.primes = plan, {}, []
                runner.psutil = SimpleNamespace(virtual_memory=lambda: SimpleNamespace(available=4 * 2**30), cpu_percent=lambda: 0)
                runner.records = {a: {"state": "NOT_RUN"} for a in pair.ORDER}
                runner.inputs, runner.labels = [], []
                events, calls = [], []
                response = {"service_curve": {"cells": {"mock-1": {"samples": 64}}, "description": {"window_size": 64}},
                            "candidate_cost_default_output_tokens": 256, "untouched": [1, 2, 3]}
                def start(name, argv, folder, **kwargs):
                    if name == "aiperf":
                        events.append("aiperf_start")
                        (folder / "aiperf").mkdir()
                        pair.save(folder / "aiperf/profile_export_aiperf.json", {"is_complete": condition != "incomplete"})
                    def poll():
                        if name == "aiperf":
                            events.append("client_exit" + ("1" if condition == "exit1" else "0"))
                            return 1 if condition == "exit1" else 0
                        return 0 if name == "check-config" else None
                    return SimpleNamespace(name=name, wait=lambda seconds: 0, poll=poll)
                def snapshot(a, folder, when):
                    if when == "after" and condition == "not_drained":
                        events.append("origin_not_drained")
                        raise RuntimeError("Mock origin not drained")
                    events.append(when + "_origin_drained")
                    return {"nodes": [{"completed": 40}] * 4}
                def admin(a, port, path, admin=False):
                    if path.startswith("/debug/instances?explain="):
                        events.append("post_run_GET")
                        calls.append((a, port, path, admin))
                        if condition == "diagnostic_error":
                            raise OSError("mock diagnostic unavailable")
                        return response
                original_read = pair.read
                def read(path):
                    value = original_read(path)
                    if Path(path).name == "profile_export_aiperf.json":
                        events.append("complete_export" if value["is_complete"] else "incomplete_export")
                    return value
                def cleanup(*args):
                    events.append("cleanup")
                    return {}
                def audit_arm(*args):
                    events.append("audit")
                    return {"summary": {"issues": [], "p99_ms": 1, "p50_ms": 1}}
                runner.start, runner.snapshots, runner.admin, runner.clean_job = start, snapshot, admin, cleanup
                with patch.object(pair, "port_state", return_value={str(p): "FREE_AT_CHECK" for p in pair.PORTS}), patch.object(pair, "OwnedJob"), patch.object(pair, "cleanup_failed", return_value=False), patch.object(pair, "audit_arm", side_effect=audit_arm), patch.object(pair, "read", side_effect=read), patch.object(pair.time, "sleep"):
                    runner.arm(arm)
                self.assertIn("cleanup", events)
                if condition in ("ok", "diagnostic_error"):
                    self.assertEqual(calls, [(arm, 19490, "/debug/instances?explain=Qwen3.8-27B", False)])
                    order = ["aiperf_start", "client_exit0", "complete_export", "after_origin_drained", "post_run_GET", "cleanup", "audit"]
                    self.assertEqual([events.index(x) for x in order], sorted(events.index(x) for x in order))
                    self.assertEqual(runner.records[arm]["state"], "COMPLETE_PROTOCOL_AWAITING_ROOT_REVIEW")
                    self.assertEqual(runner.errors, [])
                    captured = original_read(Path(temporary) / arm / "post-run-model-state.json")
                    if condition == "ok":
                        self.assertEqual(captured["response"], response)
                        self.assertEqual(captured["status"], "CAPTURED_API_RESPONSE")
                    else:
                        self.assertEqual(captured["status"], "UNKNOWN")
                        self.assertEqual(captured["error_type"], "OSError")
                else:
                    self.assertEqual(calls, [])
                    self.assertEqual(runner.records[arm]["state"], "FAILED")

    def test_first_failure_leaves_second_arm_NOT_RUN(self):
        with tempfile.TemporaryDirectory(dir=pair.HERE) as temporary:
            runner = pair.Runner.__new__(pair.Runner)
            args = SimpleNamespace(output=Path(temporary) / "output", key_env="UNUSED")
            pair.FixtureRunner.__init__(runner, args, {}, {}, [], "dummy")
            runner.deadline = time.monotonic() + 1200
            runner.records = {arm: {"state": "NOT_RUN"} for arm in pair.ORDER}
            def fail_first(arm):
                runner.records[arm] = {"state": "FAILED"}
                runner.fail("synthetic_owned_cleanup_failure")
            runner.arm = Mock(side_effect=fail_first)
            with patch.dict(sys.modules, {"psutil": SimpleNamespace()}), patch.object(pair, "OwnedJob") as native:
                self.assertFalse(runner.run())
            runner.arm.assert_called_once_with("RR")
            self.assertEqual(runner.records["service_curve"]["state"], "NOT_RUN")
            native.assert_not_called()


if __name__ == "__main__":
    unittest.main()
