"""Pure-file regressions from the real S01 counterexample; no native/HTTP."""

import copy
import unittest
from pathlib import Path
from unittest.mock import patch

import sched_audit_v2 as audit
import sched_qualification_v2 as runner


class SchedV2Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.plan, cls.bindings, _ = runner.load_plan()
        cls.folder = runner.HERE / "sched-runs/S01-20261115-01/RR1"
        cls.inputs = list(audit.rows(cls.plan["files"]["inputs"]["path"]))
        cls.labels = list(audit.rows(cls.plan["files"]["labels"]["path"]))
        cls.primes = runner.read(cls.folder / "primes.json")
        cls.raw = list(audit.rows(cls.folder / "aiperf/profile_export_raw.jsonl"))
        cls.native = list(audit.rows(cls.folder / "aiperf/profile_export.jsonl"))

    def test_real_S01_metadata129_raw128_all1566_rows(self):
        original_result = self.folder.parent / "result.json"
        before = runner.sha(original_result)
        report = audit.audit_arm(self.folder, self.inputs, self.labels, self.primes)
        summary = report["summary"]
        self.assertEqual(summary["status"], "PASS_PROTOCOL_ONLY")
        self.assertEqual(summary["complete_n"], 1566)
        self.assertEqual(summary["raw_IO_interval_rows"], 1566)
        self.assertEqual(summary["actual_peak_C"], 128)
        self.assertEqual(summary["metadata_epoch_concurrency_diagnostic_only"]["peak"], 129)
        self.assertEqual(summary["metadata_epoch_concurrency_diagnostic_only"]["over128_total_ns"], 1147400)
        self.assertEqual(summary["p99_ns"], 2213806700)
        self.assertEqual(summary["p50_ns"], 631197400)
        self.assertEqual(runner.sha(original_result), before)
        self.assertEqual(runner.read(original_result)["status"], "FAILED_OR_INCOMPLETE")

    def modified_audit(self, change):
        changed = list(self.raw)
        changed[0] = copy.deepcopy(changed[0])
        change(changed[0])
        def file_rows(path):
            return iter(changed if Path(path).name == "profile_export_raw.jsonl" else self.native)
        with patch.object(audit, "rows", side_effect=file_rows):
            return audit.audit_arm(self.folder, self.inputs, self.labels, self.primes)["summary"]

    def test_empty_response_is_a_failure_even_if_remaining_peak128(self):
        summary = self.modified_audit(lambda r: r.update(responses=[]))
        self.assertEqual(summary["status"], "FAIL_OR_UNKNOWN")
        self.assertIn("raw_IO_interval_row:0", summary["issues"])
        self.assertEqual(summary["raw_n"], 1566)
        self.assertEqual(summary["complete_n"], 1565)

    def test_error_row_still_contributes_interval_and_hard_fails(self):
        summary = self.modified_audit(lambda r: r.update(error={"message": "synthetic_failure"}))
        self.assertEqual(summary["status"], "FAIL_OR_UNKNOWN")
        self.assertEqual(summary["raw_IO_interval_rows"], 1566)
        self.assertEqual(summary["raw_n"], 1566)
        self.assertEqual(summary["complete_n"], 1565)

    def test_runner_only_changes_four_audit_plan_binding_references(self):
        original = (runner.HERE / "sched_qualification.py").read_text(encoding="utf-8-sig")
        for before, after in (("from sched_audit import", "from sched_audit_v2 import"), ("sched-plan-v1.json", "sched-plan-v2.json"), ("sched-bindings-v1.json", "sched-bindings-v2.json"), ('HERE / "sched_audit.py"', 'HERE / "sched_audit_v2.py"')):
            original = original.replace(before, after)
        self.assertEqual(original, (runner.HERE / "sched_qualification_v2.py").read_text(encoding="utf-8-sig"))
        previous = runner.read(runner.HERE / "sched-plan-v1.json")
        current = copy.deepcopy(self.plan)
        previous.pop("audit")
        current.pop("audit")
        self.assertEqual(previous, current)


if __name__ == "__main__":
    unittest.main()
