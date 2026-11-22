import unittest

from trial import lookup_phase, paired_phase_times, phase_timing, point_witness


def point_event():
    empty = {"mode": "", "status": "", "gate": "", "caller_ns": None, "gate_wait_ns": None,
             "shared_wait_ns": None, "work_ns": None, "remaining_ns": None, "rpc_started": None, "rpc_done": None}
    return {"semantic_observation": dict(v=1, planning_point_hit=True, embedding=dict(empty),
                                         vector=dict(empty), rerank=dict(empty))}


class NativePointEvidence(unittest.TestCase):
    def test_marker_requires_correct_verified_hit_and_untouched_native_fields(self):
        events = {i: point_event() for i in range(7)}
        del events[1]["semantic_observation"]["planning_point_hit"]
        del events[2]["semantic_observation"]["embedding"]["rpc_started"]
        events[3]["semantic_observation"]["embedding"].update(mode="shared", status="completed", caller_ns=5)
        events[4]["semantic_observation"]["planning_point_hit"] = 1
        marked, exact, abandoned = point_witness(events, correct={0, 1, 2, 3, 4, 5}, verified={0, 1, 2, 3, 4, 6})
        self.assertEqual(marked, {0, 2, 3, 4, 5, 6})
        self.assertEqual(exact, {0})
        self.assertEqual(abandoned, set())

    def test_abandoned_point_observation_is_not_a_delivered_l3_hit(self):
        event = point_event() | dict(request_execution_lookup_abandoned=True, request_execution_discarded_lookup_hit=True,
                                    request_execution_abandoned_lookup_reason="verified_planning",
                                    request_execution_selected_outcome="upstream")
        self.assertEqual(point_witness({0: event}, correct=set(), verified=set()), ({0}, set(), {0}))
        self.assertEqual(point_witness({0: event}, correct={0}, verified={0}), ({0}, set(), set()))

    def test_missing_or_invalid_phase_never_becomes_zero_ms(self):
        values = [0, 3.0, None, -1, True, float("nan"), float("inf"), "1"]
        parsed = [lookup_phase({"phase_segments": {"cache_semantic_ms": value}}) for value in values]
        self.assertIsNone(lookup_phase({"phase_segments": None}))
        self.assertEqual(parsed, [0, 3.0, None, None, None, None, None, None])
        summary = phase_timing(parsed, len(values))
        self.assertEqual((summary["n"], summary["expected"], summary["missing"], summary["p50"]), (2, 8, 6, 1.5))
        self.assertFalse(summary["complete"])

    def test_common_phase_uses_same_keys_even_with_one_sided_missing_values(self):
        paired, coverage = paired_phase_times({0: 10, 1: None, 2: 30, 3: 3}, {0: 2, 1: 11, 2: None, 4: 6})
        self.assertEqual(coverage, dict(expected=3, paired=1, missing=2, missing_off=1, missing_on=1, complete=False))
        self.assertEqual(paired["off"]["n"], paired["on"]["n"])
        self.assertEqual((paired["off"]["p99"], paired["on"]["p99"]), (10, 2))
        self.assertFalse(paired_phase_times({}, {1: 15})[1]["complete"])
        self.assertTrue(paired_phase_times({1: 0}, {1: 2})[1]["complete"])


if __name__ == "__main__":
    unittest.main()
