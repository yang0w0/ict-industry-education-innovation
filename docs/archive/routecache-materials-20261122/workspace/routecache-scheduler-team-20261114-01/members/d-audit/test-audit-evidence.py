"""Offline audit-oracle test drafts. Not module/native/backend qualification; NOT_RUN."""

import json
import unittest
from fractions import Fraction
from pathlib import Path

from audit_evidence import percentile, relative_file, sse_facts


def packet(ns, event):
    return {"perf_ns": ns, "line": "data: " + json.dumps(event)}


class AuditOracleDrafts(unittest.TestCase):
    def test_role_empty_usage_are_not_first_content(self):
        row = {"start_perf_ns": 0, "packets": [
            packet(1, {"choices": [{"delta": {"role": "assistant"}}]}),
            packet(1000000, {"choices": [{"delta": {"content": ""}}]}),
            packet(2000000, {"choices": [{"delta": {"content": "xxxxx"}}]}),
            packet(11000000, {"choices": [{"delta": {"content": "xxxxx"}, "finish_reason": "stop"}]}),
            packet(12000000, {"choices": [], "usage": {"completion_tokens": 10}}),
            {"perf_ns": 13000000, "line": "data: [DONE]"}]}
        facts = sse_facts(row)
        self.assertEqual(facts["ttft"], 2)
        self.assertEqual(facts["tpot"], 1)
        self.assertEqual(facts["contents"], 2)
        self.assertEqual(facts["units"], 10)
        self.assertEqual(facts["diagnostics"], [])  # Never synthesize backend D from client metric.

    def test_single_unit_visible_tpot_is_unknown(self):
        row = {"start_perf_ns": 0, "packets": [packet(100, {"choices": [{"delta": {"content": "x"}}], "usage": {"completion_tokens": 1}})]}
        self.assertIsNone(sse_facts(row)["tpot"])

    def test_missing_content_does_not_guess_zero_ttft(self):
        self.assertIsNone(sse_facts({"start_perf_ns": 0, "packets": []})["ttft"])

    def test_no_done_is_visible_to_gate(self):
        row = {"start_perf_ns": 0, "packets": [packet(1, {"choices": [], "mock_diagnostic": {"generation_complete": True}})]}
        self.assertEqual(sse_facts(row)["done"], 0)

    def test_manifest_path_escape_rejected(self):
        root = Path(__file__).resolve().parent
        with self.assertRaises(ValueError):
            relative_file(root, "../outside.json")

    def test_percentiles_interpolate_raw_values(self):
        self.assertEqual(percentile([0, 10], .95), 9.5)
        self.assertIsNone(percentile([], .99))

    def test_strict_rank_thresholds_exact(self):
        # Exact arithmetic oracle for the proposal, not a production M7 test.
        for count, required in ((2, 79), (4, 159), (8, 319)):
            a = Fraction(1, 20) / (2 * count)
            for n, ready in ((required - 1, False), (required, True)):
                rank_value = (n + 1) * (1 - a)
                rank = -(-rank_value.numerator // rank_value.denominator)
                self.assertEqual(rank <= n, ready)


if __name__ == "__main__":
    unittest.main()
