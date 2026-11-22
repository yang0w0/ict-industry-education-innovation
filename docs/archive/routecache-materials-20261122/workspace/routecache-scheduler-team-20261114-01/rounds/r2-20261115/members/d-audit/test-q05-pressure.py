"""Small scalar availability and real-clock wave-accounting regressions."""

import tempfile
import unittest
from pathlib import Path

import q05_functional as q


class PressureTests(unittest.TestCase):
    def test_only_finite_positive_scalar_is_available(self):
        for value in (1, 2.5):
            self.assertTrue(q.finite_pressure(value))
        for value in (None, 0, -1, True, "1", float("nan"), float("inf"), -float("inf")):
            self.assertFalse(q.finite_pressure(value))

    def test_missing_and_zero_are_unknown_not_candidate_equality(self):
        with tempfile.TemporaryDirectory(dir=q.HERE) as temporary:
            folder = Path(temporary)
            records = [{"sequence": i, "headers": {"x-request-id": str(i)}} for i in range(3)]
            lines = [{"msg": "request", "request_id": "0", "queue_pressure_at_decision": 2.5},
                     {"msg": "request", "request_id": "1", "queue_pressure_at_decision": 0},
                     {"msg": "request", "request_id": "2"}]
            lines[0]["route_decision_evidence"] = [{"candidate_scores": [{"selected_by_scheduler": True, "projected_active_streams": 1}]}]
            (folder / "gateway.log").write_text("\n".join(q.json.dumps(x) for x in lines), encoding="utf-8")
            evidence = q.scalar_evidence(folder, records)
            self.assertEqual(evidence["finite_positive_n"], 1)
            self.assertEqual(evidence["rows"][1]["selected_scalar"], 0)
            self.assertEqual(evidence["rows"][0]["scalar_minus_decode_context"], 1.5)
            self.assertTrue(all(x["independent_candidate_prediction_x"].startswith("UNKNOWN") for x in evidence["rows"]))

    def test_128_then8_and_drain_barrier_require_all_intervals(self):
        records = [{"start_perf_ns": i + 1, "end_perf_ns": i + 1000} for i in range(128)]
        records += [{"start_perf_ns": i + 2000, "end_perf_ns": i + 3000} for i in range(8)]
        evidence = q.wave_evidence(records)
        self.assertTrue(evidence["first128"]["complete"])
        self.assertTrue(evidence["last8"]["complete"])
        self.assertTrue(evidence["barrier_no_overlap"])
        records[-1]["start_perf_ns"] = 500
        self.assertFalse(q.wave_evidence(records)["barrier_no_overlap"])
        records[0].pop("end_perf_ns")
        self.assertFalse(q.wave_evidence(records)["first128"]["complete"])


if __name__ == "__main__":
    unittest.main()
