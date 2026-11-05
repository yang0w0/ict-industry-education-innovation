"""Output transport/drain regressions using tiny subprocess fixtures, never Go services."""
import collections
import contextlib
import io
import json
import os
from pathlib import Path
import signal
import sys
import tempfile
import time
import unittest
from unittest.mock import patch

import run_gateway_output_control as control
from analyze_gateway_output_control import identity_diagnosis
import runtime_evidence as evidence


class OutputPaths(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.records = [{"msg": "request", "request_id": "success", "status": 200,
                         "phase_segments": {"prefill_ms": 10}, "response_body": "discard"},
                        {"msg": "request", "request_id": "failed", "status": 503,
                         "error": "queue timeout"}]
        self.payload = ("".join(json.dumps(r)+"\n" for r in self.records)).encode()

    def make(self, kind, payload=None, tail=""):
        payload = self.payload if payload is None else payload
        program = "import sys,time;sys.stdout.buffer.write("+repr(payload)+");sys.stdout.buffer.flush();"+tail
        cls = evidence.CompactProcess if kind == "pipe" else evidence.DirectProcess
        sink = cls([sys.executable, "-c", program], self.root/f"{kind}.log", {}, self.root, "gateway")
        self.addCleanup(lambda: sink.proc.kill() if sink.proc.poll() is None else None)
        return sink

    def test_live_and_post_shutdown_transforms_have_identical_rows(self):
        rows, audits = [], []
        for kind in ("pipe", "direct"):
            sink = self.make(kind)
            sink.proc.wait(timeout=5)
            audits.append(sink.finish())
            rows.append(sink.path.read_bytes())
        self.assertEqual(rows[0], rows[1])
        for audit in audits:
            self.assertEqual(audit["input_bytes"], len(self.payload))
            self.assertEqual(audit["input_lines"], audit["output_lines"])
            self.assertEqual(audit["request_rows"], 2)
            self.assertTrue(audit["drained"])
        self.assertNotIn(b"response_body", rows[0])
        self.assertIn(b"queue timeout", rows[0])

    def test_direct_file_cannot_compact_before_process_exit(self):
        sink = self.make("direct", tail="time.sleep(.3)")
        with self.assertRaisesRegex(RuntimeError, "producer must exit"):
            sink.finish()
        self.assertFalse(sink.handle.closed)
        self.assertFalse(sink.path.with_suffix(".compact-writing").exists())
        sink.proc.wait(timeout=5)
        self.assertTrue(sink.finish()["parent_output_handle_closed"])

    def test_receiver_failure_is_not_silent_success(self):
        with patch.object(evidence, "compact_line", side_effect=OSError("receiver failed")):
            sink = self.make("pipe")
            sink.proc.wait(timeout=5)
            with self.assertRaisesRegex(RuntimeError, "incomplete"):
                sink.finish()

    def test_partial_line_invalidates_both_modes(self):
        for kind in ("pipe", "direct"):
            with self.subTest(kind=kind):
                sink = self.make(kind, self.payload.rstrip(b"\n"))
                sink.proc.wait(timeout=5)
                with self.assertRaises(RuntimeError):
                    sink.finish()

    @unittest.skipUnless(os.name == "nt", "Windows process-group signal fixture")
    def test_targeted_break_allows_graceful_exit_before_file_close(self):
        ready = self.root/"ready"
        program = ("import signal,sys,time,pathlib;"
            "signal.signal(signal.SIGBREAK,lambda *args:sys.exit(0));"
            "pathlib.Path(sys.argv[1]).write_text('ready');"
            "exec('while True:'+'\\n time.sleep(.01)')")
        sink = evidence.DirectProcess([sys.executable, "-c", program, str(ready)],
                                       self.root/"signal.log", {}, self.root)
        try:
            until = time.monotonic()+5
            while not ready.exists() and time.monotonic()<until:
                time.sleep(.01)
            self.assertTrue(ready.exists())
            sink.proc.send_signal(signal.CTRL_BREAK_EVENT)
            self.assertEqual(sink.proc.wait(timeout=5), 0)
            self.assertTrue(sink.finish()["parent_output_handle_closed"])
        finally:
            if sink.proc.poll() is None:
                sink.proc.kill()
                sink.proc.wait(timeout=5)
            if not sink.handle.closed:
                sink.handle.close()


class PairRules(unittest.TestCase):
    def test_both_normal_stops_after_first_pair(self):
        results = [dict(arm="A", anomaly=False), dict(arm="B", anomaly=False)]
        self.assertEqual(control.decision(results[:1]), "continue")
        self.assertEqual(control.decision(results), "stop_both_normal")

    def test_repeated_pattern_and_inconsistency_are_not_selected_posthoc(self):
        first = [dict(arm="A", anomaly=False), dict(arm="B", anomaly=True)]
        second = [dict(arm="B", anomaly=True), dict(arm="A", anomaly=False)]
        self.assertEqual(control.decision(first), "continue")
        self.assertEqual(control.decision(first+second), "stop_repeated_pattern")
        second[0]["anomaly"] = False
        self.assertEqual(control.decision(first+second), "continue")
        self.assertEqual(control.decision(first+second+first), "stop_maximum_pairs")

    def test_missing_transport_response_ids_are_not_fabricated_or_duplicate_ids(self):
        rows = [dict(run_id="run", trace_index="1", request_id="", status_code="0"),
                dict(run_id="run", trace_index="2", request_id="", status_code="0"),
                dict(run_id="run", trace_index="3", request_id="ok", status_code="200")]
        result = identity_diagnosis(rows)
        self.assertEqual(result["unique_run_trace_identities"], 3)
        self.assertEqual(result["missing_request_id_rows"], 2)
        self.assertEqual(result["duplicated_nonempty_request_id_rows"], 0)
        self.assertEqual(result["observed_request_ids"], 1)
        self.assertEqual(rows[0]["request_id"], "")

    def test_oversized_direct_estimate_aborts_before_starting_any_arm(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            prior = root/"prior/repro-r1"
            prior.mkdir(parents=True)
            (prior/"compact-stream-audit.json").write_text(json.dumps(
                {"gateway.log": {"input_bytes": 512 << 20}}), encoding="utf-8")
            argv = ["control", "--out", str(root/"out"), "--binaries", str(root/"bin"),
                    "--trace", str(root/"trace"), "--warm", str(root/"warm"),
                    "--size-reference", str(root/"prior")]
            with patch.object(sys, "argv", argv), patch.object(control.evidence, "trace_contract", return_value={}), \
                 patch.object(control.runner, "run_group") as run, contextlib.redirect_stderr(io.StringIO()):
                with self.assertRaises(SystemExit):
                    control.main()
            run.assert_not_called()
            self.assertFalse((root/"out").exists())


if __name__ == "__main__":
    unittest.main()
