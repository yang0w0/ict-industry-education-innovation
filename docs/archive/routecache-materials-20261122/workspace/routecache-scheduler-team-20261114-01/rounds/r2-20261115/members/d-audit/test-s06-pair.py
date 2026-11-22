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
import s06_pair as pair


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
        new_runner = ast.parse((pair.HERE / "s06_pair.py").read_text(encoding="utf-8-sig"))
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
