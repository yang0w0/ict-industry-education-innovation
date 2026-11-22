"""Mock-only startup and failed HTTP regressions; no native/network operation."""

import ast
import base64
import tempfile
import threading
import time
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

import sched_qualification_v3 as sched


class SchedV3Tests(unittest.TestCase):
    def fake_runner(self, root):
        args = SimpleNamespace(output=root, key_env="UNUSED")
        runner = sched.Runner.__new__(sched.Runner)
        sched.FixtureRunner.__init__(runner, args, {}, {}, [], "sensitive-test-key")
        runner.deadline = time.monotonic() + 1200
        runner.records = {a: {"primes": [], "state": "NOT_RUN"} for a in sched.ORDER}
        runner.http_ordinals = {}
        runner.admin_key = "sensitive-admin-key"
        return runner

    def test_actual_arm_starts_gateway_only_after_all_four_mock_health200(self):
        plan, _, _ = sched.load_plan()
        with tempfile.TemporaryDirectory(dir=sched.HERE) as temporary:
            root = Path(temporary)
            runner = self.fake_runner(root)
            runner.plan = plan
            runner.primes = [{"intent_id": "mock-only", "prompt": "mock-only"}]
            runner.psutil = SimpleNamespace(virtual_memory=lambda: SimpleNamespace(available=4 * 2**30))
            events = []
            def start(name, *args, **kwargs):
                events.append(("start", name))
                return SimpleNamespace(wait=lambda seconds: 0, poll=lambda: 0 if name == "check-config" else None)
            def admin(arm, port, path, *args):
                events.append(("health200", port))
                return {"status": 200}
            runner.start, runner.admin = start, admin
            runner.request = Mock(side_effect=RuntimeError("intentional_mock_stop_after_readiness"))
            runner.clean_job = Mock(return_value={})
            with patch.object(sched, "port_state", return_value={str(p): "FREE_AT_CHECK" for p in sched.PORTS}), patch.object(sched, "OwnedJob") as job, patch.object(sched, "cleanup_failed", return_value=False), patch.object(sched.http.client, "HTTPConnection") as http:
                runner.arm("a02")
            expected = [("start", "check-config")]
            for i, port in enumerate(sched.PORTS[:4]):
                expected += [("start", "mock-" + str(i + 1)), ("health200", port)]
            expected += [("start", "gateway"), ("health200", 19490)]
            self.assertEqual(events, expected)
            runner.request.assert_called_once()
            http.assert_not_called()
            job.assert_called_once()

    def request_case(self, status, body):
        with tempfile.TemporaryDirectory(dir=sched.HERE) as temporary:
            root = Path(temporary)
            (root / "a02").mkdir()
            runner = self.fake_runner(root)
            runner.records["a02"]["primes"] = [{"state": "DISPATCHED_RESPONSE_UNKNOWN"}]
            response = Mock(status=status)
            response.read.return_value = body
            response.getheaders.return_value = [("Content-Type", "application/json"), ("Authorization", "response-credential")]
            conn = Mock()
            conn.getresponse.return_value = response
            with patch.object(sched.http.client, "HTTPConnection", return_value=conn):
                with self.assertRaises(RuntimeError):
                    runner.request("a02", 19490, "/v1/chat/completions", {"model": "mock-only"})
            conn.request.assert_called_once()
            self.assertEqual(conn.request.call_args.args[:2], ("POST", "/v1/chat/completions"))
            conn.close.assert_called_once()
            captured = sched.read(root / "a02/http-failure-000001.json")
            self.assertNotIn("sensitive-test-key", str(captured))
            self.assertNotIn("response-credential", str(captured))
            self.assertEqual(captured["ordinal"], 1)
            self.assertEqual(captured["prime_ordinal"], 1)
            self.assertEqual(captured["path"], "/v1/chat/completions")
            self.assertEqual(base64.b64decode(captured["body_base64"]), body)
            return captured

    def test_502_saved_before_throw_and_business_called_once(self):
        result = self.request_case(502, b'{"error":"all4 nodes unhealthy"}')
        self.assertEqual(result["status"], 502)
        self.assertTrue(result["body_capture_complete"])
        self.assertEqual(result["reason"], "HTTP_NON200")

    def test_overbound_body_is_captured_as_failure_not_truncated_success(self):
        result = self.request_case(200, b"x" * (2 * 1048576 + 1))
        self.assertEqual(result["status"], 200)
        self.assertFalse(result["body_capture_complete"])
        self.assertEqual(result["reason"], "BODY_BOUND_EXCEEDED")

    def test_other_methods_and_argv_and_v2_auditor_unchanged(self):
        old = (sched.HERE / "sched_qualification_v2.py").read_text(encoding="utf-8-sig").replace("sched-plan-v2.json", "sched-plan-v3.json").replace("sched-bindings-v2.json", "sched-bindings-v3.json")
        new = (sched.HERE / "sched_qualification_v3.py").read_text(encoding="utf-8-sig")
        trees = [ast.parse(source) for source in (old, new)]
        for tree in trees:
            cls = next(n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == "Runner")
            cls.body = [n for n in cls.body if not isinstance(n, ast.FunctionDef) or n.name not in ("__init__", "request", "arm", "ready")]
        self.assertEqual(ast.dump(trees[0]), ast.dump(trees[1]))
        _, bindings, _ = sched.load_plan()
        self.assertEqual(bindings["audit"]["sha256"], "c6f75511a6c0ae14eee39d033f329414ceb2030f21abd9593951e4ee4fa19fde")


if __name__ == "__main__":
    unittest.main()
