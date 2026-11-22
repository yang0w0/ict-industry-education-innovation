"""Small mocked a03 orchestration regressions; no native, HTTP or report replay."""

import io
import sys
import tempfile
import time
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

import q05_functional as a03
import mechanism_controller_v2 as fixture


class A03Tests(unittest.TestCase):
    def runner(self, root):
        args = SimpleNamespace(output=root, gateway="gateway.exe", key_env="UNUSED")
        prefix = [{"sequence": i, "session_id": "mock-" + str(i)} for i in range(136)]
        plan = {"files": {"mock": {"path": "mock.exe"}, "config": {"path": "mock-config.json"}}, "candidate": "q04-mock-only", "expected_runtime_defaults": {"TTL_ms": 60000, "amplification_slope": .08, "tie_epsilon": .02}}
        return a03.Runner(args, {}, plan, {}, prefix, "dummy", "admin-dummy")

    def test_default_does_not_load_plan_or_call_native_HTTP(self):
        with patch.object(sys, "argv", ["a03_functional.py"]), patch.object(a03, "load_plan") as load, patch.object(a03, "OwnedJob") as job, patch.object(a03.SchedRunner, "request") as request, redirect_stdout(io.StringIO()):
            a03.main()
        load.assert_not_called()
        job.assert_not_called()
        request.assert_not_called()

    def test_exact128_midpoint_barrier_C128_then8_136_unique_no_extra_generation(self):
        with tempfile.TemporaryDirectory(dir=a03.HERE) as temporary:
            runner = self.runner(Path(temporary))
            events, snapshots, counts = [], [], [0, 0]
            def fake_fixture(arm, folder, item):
                with runner.lock:
                    counts[0] += 1
                    counts[1] = max(counts[1], counts[0])
                    events.append(("dispatch", item["sequence"]))
                time.sleep(.002)
                with runner.lock:
                    runner.records[arm][item["sequence"]]["state"] = "COMPLETE"
                    counts[0] -= 1
            def snapshot(folder, when):
                complete = sum(r["state"] == "COMPLETE" for r in runner.records[a03.ARM])
                snapshots.append((when, complete, counts[0]))
                events.append(("snapshot", when))
            runner.fixture, runner.snapshots = fake_fixture, snapshot
            runner.business_phases(Path(temporary))
            self.assertEqual(snapshots, [("before0", 0, 0), ("after128fullydrained", 128, 0), ("after136fullydrained", 136, 0)])
            self.assertLessEqual(counts[1], 128)
            dispatch = [i for kind, i in events if kind == "dispatch"]
            self.assertEqual(sorted(dispatch), list(range(136)))
            mid = events.index(("snapshot", "after128fullydrained"))
            self.assertEqual(sorted(i for kind, i in events[:mid] if kind == "dispatch"), list(range(128)))

    def test_failure_never_starts_post128_wave_or_retries_ID(self):
        with tempfile.TemporaryDirectory(dir=a03.HERE) as temporary:
            runner = self.runner(Path(temporary))
            dispatched = []
            runner.snapshots = Mock()
            def fail_one(arm, folder, item):
                dispatched.append(item["sequence"])
                runner.fail("synthetic_wire_failure")
            runner.fixture = fail_one
            with self.assertRaises(RuntimeError):
                runner.business_phases(Path(temporary))
            self.assertEqual(dispatched, [0])
            self.assertTrue(all(r["state"] == "NOT_DISPATCHED" for r in runner.records[a03.ARM][128:]))
            self.assertEqual(runner.snapshots.call_count, 1)

    def test_actual_start_sequence_and_both_flags_ON_no_extra_business(self):
        with tempfile.TemporaryDirectory(dir=a03.HERE) as temporary:
            runner = self.runner(Path(temporary) / "output")
            events = []
            def start(name, argv, *args, **kwargs):
                events.append(("start", name))
                if name.startswith("mock-"):
                    self.assertEqual(argv[-2:], ["-diagnostic-timings", "-stage-timing-header"])
                return SimpleNamespace(wait=lambda seconds: 0, poll=lambda: 0 if name == "check-config" else None)
            def admin(arm, port, path, *args):
                events.append(("health200", port))
                return {"status": 200}
            def business(folder):
                events.append(("business136", 136))
                log = []
                for row in runner.records[a03.ARM]:
                    row["state"] = "COMPLETE"
                    index = row["sequence"]
                    rid = "mock-rid-" + str(index)
                    row["headers"] = {"x-request-id": rid}
                    row["start_perf_ns"] = 1 + index if index < 128 else 2000 + index
                    row["end_perf_ns"] = 1000 + index if index < 128 else 3000 + index
                    log.append(a03.json.dumps({"msg": "request", "request_id": rid, "queue_pressure_at_decision": 1.0}))
                (folder / "gateway.log").write_text("\n".join(log) + "\n", encoding="utf-8")
            runner.start, runner.admin, runner.business_phases = start, admin, business
            runner.clean_job = Mock(return_value={})
            with patch.object(fixture, "port_state", return_value={str(p): "FREE_AT_CHECK" for p in a03.PORTS}), patch.object(a03, "OwnedJob"), patch.object(a03, "cleanup_failed", return_value=False), patch.object(a03, "audit_lineage", return_value={"issues": []}), patch.object(a03.SchedRunner, "request") as request:
                self.assertTrue(runner.run())
            expected = [("start", "check-config")]
            for i, port in enumerate(a03.PORTS[:4]):
                expected += [("start", "mock-" + str(i + 1)), ("health200", port)]
            expected += [("start", "gateway"), ("health200", 19490), ("business136", 136)]
            self.assertEqual(events, expected)
            self.assertTrue((runner.root / a03.ARM / "raw").is_dir())
            request.assert_not_called()
            self.assertIs(a03.Runner.fixture, fixture.Runner.fixture)
            self.assertIs(a03.Runner.clean_job, fixture.Runner.clean_job)

    def test_frozen_endpoint_and_full_original136_prefix(self):
        plan, _, _ = a03.load_plan()
        prefix = a03.prefix136(Path(plan["files"]["inputs"]["path"]), Path(plan["files"]["labels"]["path"]))
        self.assertEqual([x["sequence"] for x in prefix], list(range(136)))
        self.assertEqual(len({x["session_id"] for x in prefix}), 136)
        self.assertTrue(all(x["payload"]["max_tokens"] == 128 for x in prefix))
        self.assertEqual(plan["admin"]["explain"]["path"], "/debug/instances?explain=Qwen3.8-27B")
        self.assertEqual(plan["admin"]["explain"]["auth"], "business")
        self.assertEqual(plan["waves"], [128, 8])

    def test_reused_HTTP_failure_capture_with_fixture_arm_and_no_business(self):
        with tempfile.TemporaryDirectory(dir=a03.HERE) as temporary:
            runner = self.runner(Path(temporary))
            runner.plan["admin"] = {"max_calls": 64}
            (runner.root / a03.ARM).mkdir()
            response = Mock(status=502)
            response.read.return_value = b'{"error":"mock_admin_failure"}'
            response.getheaders.return_value = [("Content-Type", "application/json")]
            conn = Mock()
            conn.getresponse.return_value = response
            with patch("sched_qualification_v3.http.client.HTTPConnection", return_value=conn):
                with self.assertRaises(RuntimeError):
                    runner.admin(a03.ARM, 19490, "/debug/instances")
            conn.request.assert_called_once()
            self.assertEqual(conn.request.call_args.args[0], "GET")
            saved = a03.read(runner.root / a03.ARM / "http-failure-000001.json")
            self.assertEqual(saved["status"], 502)
            self.assertIsNone(saved["prime_ordinal"])


if __name__ == "__main__":
    unittest.main()
