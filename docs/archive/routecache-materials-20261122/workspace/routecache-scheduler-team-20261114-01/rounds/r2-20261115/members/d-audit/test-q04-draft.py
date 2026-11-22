"""Tiny default-description and no-execution checks while new binary is pending."""

import io
import sys
import unittest
from contextlib import redirect_stdout
from unittest.mock import patch

import q04_functional as q04


class Q04DraftTests(unittest.TestCase):
    expected = {"TTL_ms": 60000, "amplification_slope": .08, "tie_epsilon": .02}

    def snapshot(self, description):
        return {"explain": {"service_curve": {"description": description}}}

    def test_expected_defaults_are_parsed_from_existing_description(self):
        evidence = q04.default_evidence(self.snapshot("on(window=64, ttl=60000ms, min_samples=8, slope=0.080, tie_epsilon=0.02, tie_saving=gated)"), self.expected)
        self.assertEqual(evidence["status"], "PROVEN_RUNTIME_DESCRIPTION")
        self.assertTrue(all(evidence["checks"].values()))
        self.assertEqual(evidence["runtime_expiry_behavior"], "NOT_TESTED_BY_THIS_PROBE")

    def test_old_zero_defaults_and_missing_source_remain_HOLD(self):
        evidence = q04.default_evidence(self.snapshot("on(ttl=0ms, slope=0.000, tie_epsilon=0)"), self.expected)
        self.assertTrue(all(v is False for v in evidence["checks"].values()))
        self.assertEqual(evidence["status"], "HOLD_DEFAULT_INHERITANCE_NOT_PROVEN")
        self.assertEqual(q04.default_evidence({}, self.expected)["status"], "HOLD_DEFAULT_INHERITANCE_NOT_PROVEN")

    def test_default_mode_never_reads_pending_binary_or_runs_native(self):
        with patch.object(sys, "argv", ["q04_functional.py"]), patch.object(q04, "load_plan") as load, patch.object(q04, "OwnedJob") as job, patch.object(q04.SchedRunner, "request") as http, redirect_stdout(io.StringIO()):
            q04.main()
        load.assert_not_called()
        job.assert_not_called()
        http.assert_not_called()


if __name__ == "__main__":
    unittest.main()
