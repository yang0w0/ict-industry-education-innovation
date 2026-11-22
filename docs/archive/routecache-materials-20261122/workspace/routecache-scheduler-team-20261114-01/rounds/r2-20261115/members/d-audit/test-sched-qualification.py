"""Offline regressions: process/network factories are never invoked."""

import ast
import base64
import copy
import io
import json
import sys
import tempfile
import threading
import time
import unittest
from contextlib import redirect_stdout
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

import sched_qualification as sched
from sched_audit import compare, stream_facts, verify_echo_ttft


class SchedTests(unittest.TestCase):
    def test_default_does_not_load_bindings_or_touch_process_network(self):
        with patch.object(sys, "argv", ["sched_qualification.py"]), patch.object(sched, "load_plan") as load, patch.object(sched, "OwnedJob") as job, patch.object(sched.http.client, "HTTPConnection") as http, redirect_stdout(io.StringIO()):
            sched.main()
        load.assert_not_called()
        job.assert_not_called()
        http.assert_not_called()

    def test_original_aiperf_argv_ast_equivalence(self):
        plan = sched.read(sched.HERE / "sched-plan-v1.json")
        tree = ast.parse(Path(plan["files"]["original_run_reference"]["path"]).read_text(encoding="utf-8-sig"))
        expr = next(n.value for n in ast.walk(tree) if isinstance(n, ast.Assign) and isinstance(n.value, ast.List) and n.value.elts and isinstance(n.value.elts[0], ast.BinOp) and isinstance(n.value.elts[0].left, ast.Name) and n.value.elts[0].left.id == "CLIENT")
        folder = sched.HERE / "never-created"
        namespace = {"CLIENT": Path(plan["client_root"]), "R": Path(plan["files"]["inputs"]["path"]).parent, "MODEL": "Qwen3.8-27B", "KEY": "test-value", "port": 19490, "self": SimpleNamespace(folder=folder)}
        original = [str(x) for x in eval(compile(ast.Expression(expr), "original-argv-only", "eval"), {"__builtins__": {}}, namespace)]
        self.assertEqual(sched.aiperf_command(plan, folder, "test-value"), original)

    def test_original_mock_argv_ast_equivalence_all_four(self):
        plan = sched.read(sched.HERE / "sched-plan-v1.json")
        tree = ast.parse(Path(plan["files"]["original_run_reference"]["path"]).read_text(encoding="utf-8-sig"))
        expr = next(n.value for n in ast.walk(tree) if isinstance(n, ast.Assign) and isinstance(n.value, ast.List) and n.value.elts and isinstance(n.value.elts[0], ast.BinOp) and isinstance(n.value.elts[0].right, ast.Constant) and n.value.elts[0].right.value == "bin/mock-backend.exe")
        for i, port in enumerate(sched.PORTS[:4]):
            ns = {"R": Path(plan["files"]["mock"]["path"]).parent.parent, "MODEL": "Qwen3.8-27B", "i": i, "port": port, "fast": i < 2, "str": str}
            original = [str(x) for x in eval(compile(ast.Expression(expr), "original-mock-argv-only", "eval"), {"__builtins__": {}}, ns)]
            self.assertEqual(sched.mock_command(plan, i, port), original)

    def test_redaction_does_not_change_launch_argv(self):
        argv = ["aiperf.exe", "--api-key", "test-value", "--workers-max", "4"]
        redacted = sched.redact(argv)
        self.assertEqual(argv[2], "test-value")
        self.assertEqual(redacted[2], "<redacted>")

    def ticket_case(self):
        now = datetime.now(timezone.utc)
        output = sched.HERE / "sched-runs" / "never-created-offline-ticket"
        path = (sched.ROUND / "tickets" / "not-a-ticket.json").resolve()
        ticket = {"controller_thread": sched.CONTROLLER, "round": "R2-20261115", "status": "ACTIVE", "owner_thread": "owner", "action": sched.ACTION, "max_wall_seconds": 1200, "exclusive_host_window": True, "bindings": {"f": "sha"}, "sequence": list(sched.ORDER), "valid_from": (now - timedelta(seconds=1)).isoformat(), "valid_until": (now + timedelta(seconds=1201)).isoformat(), "output_root": str(output)}
        window = {"controller_thread": sched.CONTROLLER, "executor_thread": "owner", "ticket_sha256": "ticket-sha", "ticket": str(path), "native_started": True, "state": "RUNNING", "all_other_native_executors": "PARKED"}
        return ticket, "owner", output, now, ticket["bindings"], window, path, "ticket-sha"

    def test_ticket_requires_new_owner_hash_full_window_order_and_live_lease(self):
        args = self.ticket_case()
        sched.verify_ticket(*args)
        for target, key, value in ((0, "action", "R2_Q_TIMING_FIXTURE"), (0, "owner_thread", "other"), (0, "sequence", ["a02", "RR1", "a01", "RR2"]), (0, "bindings", {}), (0, "valid_until", args[3].isoformat()), (5, "executor_ended", True), (5, "ticket_sha256", "old"), (5, "all_other_native_executors", "UNKNOWN")):
            case = copy.deepcopy(list(args))
            case[target][key] = value
            with self.assertRaises(ValueError, msg=key):
                sched.verify_ticket(*case)

    def test_cleanup_reserve_prevents_dispatch(self):
        runner = sched.Runner.__new__(sched.Runner)
        runner.stop = threading.Event()
        runner.deadline = time.monotonic() + 29
        with self.assertRaises(RuntimeError):
            runner.check()

    def test_first_failure_stops_later_arms_and_preserves_notrun(self):
        with tempfile.TemporaryDirectory(dir=sched.HERE) as temporary:
            args = SimpleNamespace(output=Path(temporary) / "output", key_env="NOT_A_KEY")
            runner = sched.Runner.__new__(sched.Runner)
            sched.FixtureRunner.__init__(runner, args, {}, {}, [], "dummy")
            runner.deadline = time.monotonic() + 1200
            runner.records = {arm: {"state": "NOT_RUN"} for arm in sched.ORDER}
            def first_fails(arm):
                runner.records[arm] = {"state": "FAILED"}
                runner.fail("synthetic_owned_cleanup_failure")
            runner.arm = Mock(side_effect=first_fails)
            with patch.dict(sys.modules, {"psutil": SimpleNamespace()}), patch.object(sched, "OwnedJob") as job, patch.object(sched.http.client, "HTTPConnection") as http:
                self.assertFalse(runner.run())
            self.assertEqual(runner.arm.call_count, 1)
            self.assertTrue(all(runner.records[a]["state"] == "NOT_RUN" for a in sched.ORDER[1:]))
            job.assert_not_called()
            http.assert_not_called()

    def test_exact_thirty_percent_and_joint_median_gate(self):
        rr = {"p99_ms": 100, "p50_ms": 50, "p99_ns": 100000000, "p50_ns": 50000000}
        candidate = {"p99_ms": 70, "p50_ms": 50, "p99_ns": 70000000, "p50_ns": 50000000}
        self.assertTrue(compare(rr, candidate)["joint_pass"])
        candidate["p99_ns"] += 1
        self.assertFalse(compare(rr, candidate)["joint_pass"])
        self.assertFalse(compare({"p99_ms": 2213.7234, "p50_ms": 634.4482}, {"p99_ms": 1552.2748, "p50_ms": 1041.142})["joint_pass"])
        self.assertFalse(compare({"p99_ms": 100, "p50_ms": 50}, {"p99_ms": 60, "p50_ms": 51})["joint_pass"])

    def test_wire_work_units_differ_from_blocks_and_missing_DONE_fails(self):
        values = [{"choices": [{"delta": {"content": "a"}}]}, {"choices": [{"delta": {"content": "b"}}]}, {"choices": [{"finish_reason": "stop"}]}, {"usage": {"completion_tokens": 128}}, "[DONE]"]
        wire = {"start_perf_ns": 100, "responses": [{"perf_ns": 1000100 + i * 127000000, "packets": [{"value": v if isinstance(v, str) else json.dumps(v)}]} for i, v in enumerate(values)]}
        facts = stream_facts(wire)
        self.assertEqual(facts["tpot_work_unit_ms"], 1)
        self.assertEqual(facts["block_interval_ms"], 127)
        wire["responses"].pop()
        with self.assertRaises(ValueError):
            stream_facts(wire)

    def test_full_frozen_prompt_echo_and_exact_TTFT_boundary(self):
        prompt = "原始问题甲" * 12
        payload = {"messages": [{"content": prompt}]}
        facts = {"content": "[mock:mock-1] 针对「" + prompt[:40] + "」的回答：text", "ttft_ns": 100000000}
        self.assertEqual(verify_echo_ttft(facts, payload, 99.95), .05)
        with self.assertRaises(ValueError):
            verify_echo_ttft(facts, payload, 99.949999)
        with self.assertRaises(ValueError):
            verify_echo_ttft(facts, {"messages": [{"content": "另一个问题"}]}, 100)
        with self.assertRaises(ValueError):
            verify_echo_ttft(facts, payload, float("nan"))


if __name__ == "__main__":
    unittest.main()
