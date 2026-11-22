"""R2 meaningful offline test drafts. NOT_RUN pending controller ticket."""

import unittest
from fractions import Fraction as F

from r2_acceptance import joint_gate, nearest, peak, query_denominators


class R2GateDrafts(unittest.TestCase):
    def test_29_point_879_is_not_30(self):
        result = joint_gate({"p50": F("634.4482"), "p99": F("2213.7234")},
                            {"p50": F("634.4482"), "p99": F("1552.2748")})
        self.assertFalse(result["P99"])

    def test_exact_30_boundary_and_no_epsilon(self):
        base = {"p50": F(10), "p99": F(100)}
        self.assertTrue(joint_gate(base, {"p50": F(10), "p99": F(70)})["P99"])
        self.assertFalse(joint_gate(base, {"p50": F(10), "p99": F("70.0000000001")})["P99"])

    def test_tail_pass_does_not_buy_slower_median(self):
        result = joint_gate({"p50": F(10), "p99": F(100)}, {"p50": F("10.00000001"), "p99": F(60)})
        self.assertEqual(result["status"], "FAIL")
        self.assertTrue(result["P99"])
        self.assertFalse(result["P50"])

    def test_nearest_rank_instead_of_interpolation(self):
        self.assertEqual(nearest([F(1), F(100)], 50), 1)
        self.assertEqual(nearest([F(1), F(100)], 99), 100)
        self.assertIsNone(nearest([], 99))

    def test_joint_gate_unknown_stays_unknown(self):
        self.assertEqual(joint_gate({"p50": None, "p99": None}, {"p50": F(1), "p99": F(1)})["status"], "UNKNOWN")

    def test_actual_IO_peak_and_boundary_reuse(self):
        self.assertEqual(peak([(0, 1)] * 128), 128)
        self.assertEqual(peak([(0, 1), (1, 2)]), 1)
        self.assertEqual(peak([(0, 2)] * 129), 129)

    def test_skip_cannot_be_zero_latency_executed_query(self):
        row = {"business_id": "a", "execution_class": "busy", "actual_query_executed": False,
               "executed_query_ms": 0, "RPC": {"embedding": 0, "vector": 0, "rerank": 0}}
        result = query_denominators([row], {"a"})
        self.assertEqual(result["executed_query_n"], 0)
        self.assertIn("zero_imputed_or_unproved_execution", result["issues"])

    def test_executed_query_keeps_its_own_denominator(self):
        rows = [{"business_id": "a", "execution_class": "remote", "actual_query_executed": True,
                 "executed_query_ms": 400, "RPC": {"embedding": 1, "vector": 2, "rerank": 1}},
                {"business_id": "b", "execution_class": "busy", "actual_query_executed": False,
                 "executed_query_ms": None, "RPC": {"embedding": 0, "vector": 0, "rerank": 0}}]
        result = query_denominators(rows, {"a", "b"})
        self.assertEqual(result["eligible_n"], 2)
        self.assertEqual(result["executed_query_n"], 1)
        self.assertEqual(result["executed_query_P50"], 400)
        self.assertEqual(result["RPC_counts"]["vector"], 2)
        self.assertFalse(result["issues"])

    def test_missing_lookup_is_not_removed_from_denominator(self):
        self.assertIn("eligible_lookup_denominator_not_closed", query_denominators([], {"lost"})["issues"])


if __name__ == "__main__":
    unittest.main()
