"""Count and evidence regressions; no gateway or Mock services are started."""
import contextlib
import csv
import io
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

import run_gateway_diagnosis as runner
import runtime_evidence as evidence


class CountContract(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.trace = self.root / "trace.jsonl"
        self.trace.write_text(' {"i":1,"at_ms":0,"max_tokens":512}\n\n'
                              '{"i":2,"at_ms":500,"max_tokens":512}\n', encoding="utf-8")

    def args(self, *extra):
        return ["runner", "--out", str(self.root / "out"), "--binaries", str(self.root),
                "--trace", str(self.trace), "--warm", str(self.trace), "--rate", "2", *extra]

    def test_mismatch_rejected_before_services_or_output_directory(self):
        with patch.object(sys, "argv", self.args("--count", "1")), \
             patch.object(runner.base, "spawn") as spawn, contextlib.redirect_stderr(io.StringIO()):
            with self.assertRaises(SystemExit) as error:
                runner.main()
        self.assertEqual(error.exception.code, 2)
        spawn.assert_not_called()
        self.assertFalse((self.root / "out").exists())

    def test_correct_count_reaches_run_with_frozen_plan(self):
        for name in ("gateway", "mock", "loadgen"):
            (self.root / f"{name}.exe").write_bytes(b"test fixture, not executable")
        with patch.object(sys, "argv", self.args("--count", "2")), \
             patch.object(runner, "binary_info", return_value={"test": True}), \
             patch.object(runner, "git_state", return_value={"test": True}), \
             patch.object(evidence, "read_command", return_value={"test": True}), \
             patch.object(runner, "run_group", return_value={"audit": {"actual_dispatched": 2}}) as run, \
             contextlib.redirect_stdout(io.StringIO()):
            runner.main()
        self.assertEqual(run.call_count, 1)
        protocol = json.loads((self.root / "out/protocol.json").read_text(encoding="utf-8"))
        self.assertEqual(protocol["planned_requests"], 2)
        self.assertEqual(protocol["trace_contract"]["valid_records"], 2)
        self.assertEqual(len(protocol["plans"]), 1)
        self.assertNotIn(runner.base.KEY, json.dumps(protocol))

    def test_invalid_parameters_rejected_without_services(self):
        for extra in (("--count", "0"), ("--rate", "nan"), ("--rate", "inf"),
                      ("--rate", "0"), ("--rounds", "4"), ("--concurrency", "0")):
            with self.subTest(extra=extra), patch.object(sys, "argv", self.args("--count", "2", *extra)), \
                 patch.object(runner.base, "spawn") as spawn, contextlib.redirect_stderr(io.StringIO()):
                with self.assertRaises(SystemExit):
                    runner.main()
                spawn.assert_not_called()

    def test_wrong_schedule_and_duplicate_identity_rejected(self):
        with self.assertRaisesRegex(ValueError, "schedule"):
            evidence.trace_contract(self.trace, 2, 120)
        self.trace.write_text('{"i":1,"at_ms":0}\n{"i":1,"at_ms":500}\n', encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "duplicate"):
            evidence.trace_contract(self.trace, 2, 2)


class RequestLedger(unittest.TestCase):
    def audit(self, rows, expected=(1, 2)):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "requests.csv"
            fields = ["run_id", "trace_index", "request_id", "client_attempts", "status_code", "request_state",
                      "response_complete", "warmup", "in_flight"]
            with path.open("w", encoding="utf-8", newline="") as handle:
                writer = csv.DictWriter(handle, fieldnames=fields)
                writer.writeheader()
                writer.writerows(rows)
            return evidence.request_audit(path, list(expected))

    def row(self, index, **changes):
        return dict(run_id="fixture", trace_index=str(index), request_id=f"request-{index}", client_attempts="1",
                    status_code="200", request_state="completed", response_complete="true",
                    warmup="false", in_flight="false", **changes)

    def test_short_dispatch_is_not_complete(self):
        audit = self.audit([self.row(1)])
        self.assertFalse(audit["identity_complete"])
        self.assertFalse(audit["all_successful"])
        self.assertEqual(audit["planned_requests"], 2)
        self.assertEqual(audit["actual_dispatched"], 1)
        self.assertEqual(audit["missing_trace_indices"], [2])

    def test_all_rows_and_terminal_errors_are_preserved(self):
        failed = self.row(2)
        failed.update(status_code="503", request_state="failed", response_complete="false")
        audit = self.audit([self.row(1), failed])
        self.assertTrue(audit["identity_complete"])
        self.assertFalse(audit["all_successful"])
        self.assertEqual(audit["terminal_requests"], 2)

    def test_duplicate_id_and_unfinished_request_fail_identity_audit(self):
        other = self.row(2)
        other.update(request_id="request-1", request_state="in_flight", in_flight="true")
        self.assertFalse(self.audit([self.row(1), other])["identity_complete"])

    def test_complete_success_is_explicit(self):
        self.assertTrue(self.audit([self.row(1), self.row(2)])["all_successful"])


class CompactSink(unittest.TestCase):
    def test_success_and_failure_rows_survive_without_response_bodies(self):
        records = [{"msg": "request", "request_id": "ok", "status": 200,
                    "phase_segments": {"upstream_headers": 42}, "response_body": "discard"},
                   {"msg": "request", "request_id": "bad", "status": 503,
                    "error": "wait_timeout", "queue_wait_ms": 2000}]
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "gateway.log"
            program = "import sys;sys.stdout.write(" + repr("".join(json.dumps(r)+"\n" for r in records)) + ")"
            sink = evidence.CompactProcess([sys.executable, "-c", program], path, {},
                                           Path(directory), "gateway")
            sink.proc.wait(timeout=10)
            audit = sink.finish()
            rows = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]
        self.assertEqual(audit["request_rows"], 2)
        self.assertEqual([r["status"] for r in rows], [200, 503])
        self.assertEqual(rows[1]["error"], "wait_timeout")
        self.assertEqual(rows[0]["phase_segments"]["upstream_headers"], 42)
        self.assertNotIn("response_body", rows[0])


if __name__ == "__main__":
    unittest.main()
