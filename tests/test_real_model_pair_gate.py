"""Offline boundaries and integrity for the real-model 30/20 gate."""
import hashlib
import json
from pathlib import Path
import tempfile
import unittest

import real_model_pair_gate as gate


def seal(path, value, *, jsonl=False):
    if jsonl:
        text = "".join(json.dumps(row) + "\n" for row in value)
    else:
        text = json.dumps(value)
    data = text.encode("utf-8")
    path.write_bytes(data)
    return hashlib.sha256(data).hexdigest()


def row(sequence, ttft, tpot, *, origin=True, correct=True):
    return {
        "session_id": str(sequence),
        "sequence": sequence,
        "payload_sha256": hashlib.sha256(str(sequence).encode()).hexdigest(),
        "cohort": "NEW" if sequence == 0 else "REPEAT",
        "origin": origin,
        "success": True,
        "exact_integer": correct,
        "ttft_ms": ttft,
        "tpot_ms": tpot,
        "output_tokens": 3,
    }


class PairGateTests(unittest.TestCase):
    def evaluate(self, d, g, *, g_labels=None):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            identity = {"workload_sha256": "a" * 64, "labels_sha256": "b" * 64}
            plan_path = root / "plan.json"
            plan_sha256 = seal(plan_path, {
                "schema": gate.PLAN_SCHEMA,
                "protocol": gate.PROTOCOL,
                "metrics": gate.METRICS,
                **identity,
            })
            receipts = {}
            for arm, rows in (("D", d), ("G", g)):
                name = f"{arm}.jsonl"
                receipts[arm] = {
                    "arm": arm,
                    "requests": name,
                    "requests_sha256": seal(root / name, rows, jsonl=True),
                    "source_archive_sha256": hashlib.sha256(arm.encode()).hexdigest(),
                    "raw_audit_passed": True,
                    "plan_sha256": plan_sha256,
                    **identity,
                }
            if g_labels:
                receipts["G"]["labels_sha256"] = g_labels
            pair_path = root / "pair.json"
            pair_sha256 = seal(pair_path, {"schema": gate.PAIR_SCHEMA, "arms": receipts})
            return gate.evaluate(plan_path, plan_sha256, pair_path, pair_sha256)

    def test_exact_inclusive_boundary_and_each_failure(self):
        for ttft, tpot, ttft_pass, tpot_pass in (
            (70, 80, True, True),
            (70.00000000000001, 80, False, True),
            (70, 80.00000000000001, True, False),
            (69, 79, True, True),
        ):
            with self.subTest(ttft=ttft, tpot=tpot):
                result = self.evaluate(
                    [row(0, 100, 100), row(1, 60, 160)],
                    [row(0, ttft, tpot), row(1, 3, 0, origin=False)],
                )
                self.assertEqual(result["ttft_p99_ms"]["ratio_pass"], ttft_pass)
                self.assertEqual(result["origin_mean_tpot_ms_per_token"]["ratio_pass"], tpot_pass)
                self.assertEqual(result["numerical_gate_pass"], ttft_pass and tpot_pass)
                self.assertEqual(result["shared_successful_ttft"], 2)
                self.assertEqual(result["shared_origins_with_native_tpot"], 1)
                self.assertFalse(result["formal_acceptance"])

    def test_mismatched_frozen_labels_and_payload(self):
        direct = [row(0, 100, 100)]
        candidate = [row(0, 60, 70)]
        with self.assertRaisesRegex(ValueError, "frozen workload, labels or plan mismatch"):
            self.evaluate(direct, candidate, g_labels="c" * 64)
        candidate[0]["payload_sha256"] = "e" * 64
        with self.assertRaisesRegex(ValueError, "common input identity mismatch"):
            self.evaluate(direct, candidate)

    def test_wrong_answer_outside_common_prefix_blocks_pass(self):
        result = self.evaluate(
            [row(0, 100, 100)],
            [row(0, 60, 70), row(1, 4, 0, origin=False, correct=False)],
        )
        self.assertEqual(result["counts"]["G"]["wrong"], 1)
        self.assertTrue(result["ttft_p99_ms"]["ratio_pass"])
        self.assertTrue(result["origin_mean_tpot_ms_per_token"]["ratio_pass"])
        self.assertFalse(result["numerical_gate_pass"])
