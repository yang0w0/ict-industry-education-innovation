"""Offline first-request admission regressions; no process/affinity API call."""
import copy
import hashlib
import json
from pathlib import Path
import tempfile
import unittest

import prepare_cpu_affinity_v3 as wrapper


def binding():
    return {"schema": wrapper.affinity.SCHEMA, "role": "aiperf", "status": "SUCCESS", "dry_run": False,
            "root": {"pid": 123, "created_filetime_100ns": 456}, "binding_complete_wall_ns": 1000,
            "startup_attempt_count": 2, "startup_elapsed_seconds": .08}


class FirstRequestTests(unittest.TestCase):
    def guard(self, rows, bindings=None, processes=None):
        return wrapper.first_request_guard(rows, bindings if bindings is not None else [binding()],
                                           processes if processes is not None else [{"name": "aiperf", "pid": 123}])

    def test_first_request_equal_or_after_binding_passes(self):
        for start in (1000, 1001):
            self.assertEqual(self.guard([{"start_ns": start}, {"start_ns": 2000}])["status"], "PASS")

    def test_any_earlier_request_rejects_even_if_other_requests_are_later(self):
        guard = self.guard([{"start_ns": 2000}, {"start_ns": 999}])
        self.assertEqual(guard["status"], "FAIL")
        self.assertFalse(guard["measurement_admitted"])
        self.assertEqual(guard["first_request_start_ns"], 999)

    def test_missing_noninteger_or_zero_request_timestamps_reject(self):
        for rows in ([], [{}], [{"start_ns": 0}], [{"start_ns": 1001.0}], [{"start_ns": True}]):
            self.assertEqual(self.guard(rows)["status"], "FAIL")

    def test_missing_bad_or_late_startup_proof_rejects(self):
        for key, value in (("dry_run", True), ("root", None), ("binding_complete_wall_ns", None),
                           ("startup_attempt_count", 6), ("startup_attempt_count", True),
                           ("startup_elapsed_seconds", 2.01), ("startup_elapsed_seconds", True)):
            changed = binding()
            changed[key] = value
            self.assertEqual(self.guard([{"start_ns": 2000}], [changed])["status"], "FAIL")
        self.assertEqual(self.guard([{"start_ns": 2000}], [binding(), binding()])["status"], "FAIL")
        self.assertEqual(self.guard([{"start_ns": 2000}], [binding(), {"role": "aiperf", "status": "FAIL_CLOSED"}])["status"], "FAIL")

    def check_post(self, valid, missing_bindings=False):
        parent = Path(__file__).resolve().parent
        with tempfile.TemporaryDirectory(prefix="startup-gate-test-", dir=parent) as name:
            root = Path(name).resolve()
            self.assertTrue(root.is_relative_to(parent))
            arm = {"name": "synthetic-window"}
            folder = root / "runs" / arm["name"]
            folder.mkdir(parents=True)
            original = {"status": "PASS", "requests": 1, "errors": 0, "audit": {}}
            source_analysis = json.dumps(original).encode()
            source_receipt = b'{"state":"complete"}'
            (folder / "analysis.json").write_bytes(source_analysis)
            (folder / "receipt.json").write_bytes(source_receipt)
            (folder / "processes.json").write_text('[{"name":"aiperf","pid":123}]', encoding="utf-8")
            if not missing_bindings:
                (folder / "affinity-receipts.jsonl").write_text(json.dumps(binding()) + "\n", encoding="utf-8")
            rows = [{"start_ns": 1000 if valid else 999}]
            if valid:
                result, _ = wrapper.post_analysis_guard(root, arm, copy.deepcopy(original), rows)
                self.assertEqual(result["status"], "PASS")
            else:
                with self.assertRaises(RuntimeError):
                    wrapper.post_analysis_guard(root, arm, copy.deepcopy(original), rows)
            analysis = json.loads((folder / "analysis.json").read_text())
            receipt = json.loads((folder / "receipt.json").read_text())
            guard = json.loads((folder / "startup-affinity-guard.json").read_text())
            self.assertEqual((folder / "analysis-before-startup-guard.json").read_bytes(), source_analysis)
            self.assertEqual((folder / "receipt-before-startup-guard.json").read_bytes(), source_receipt)
            self.assertEqual(guard["originals"]["analysis.json"]["sha256"], hashlib.sha256(source_analysis).hexdigest())
            self.assertEqual(analysis["errors"], 0)
            self.assertEqual(analysis["status"], "PASS" if valid else "FAIL")
            self.assertEqual(receipt["state"], "complete" if valid else "failed")
            self.assertEqual(receipt["measurement_admitted"], valid)

    def test_failed_post_analysis_gate_preserves_raw_disposition_and_refuses_window(self):
        self.check_post(False)

    def test_missing_binding_file_marks_window_failed(self):
        self.check_post(False, missing_bindings=True)

    def test_passed_post_analysis_gate_adds_proof_without_changing_metrics(self):
        self.check_post(True)


if __name__ == "__main__":
    unittest.main(verbosity=2)
