"""Synthetic pure-Python checks only. No capture/config/network/Go calls."""
import copy
import unittest

from analyze import analyze_rerank_events, convert_ns_fields


def event(request_id, offset=0, *, worker_id=2**63 + 7):
    def point(value):
        return value * 1_000_000 + offset
    rpc = {"worker_id": worker_id, "status": "completed",
           "build_begin_elapsed_ns": point(-2), "build_end_elapsed_ns": point(0),
           "do_enter_elapsed_ns": point(0), "headers_return_elapsed_ns": point(3),
           "read_begin_elapsed_ns": point(3), "read_end_elapsed_ns": point(4),
           "decode_begin_elapsed_ns": point(4), "decode_end_elapsed_ns": point(5),
           "end_elapsed_ns": point(5), "request_write_begin_elapsed_ns": None,
           "service_eval_end_elapsed_ns": None}
    slot = {"invocation": 1, "caller_begin_elapsed_ns": point(2),
            "caller_end_elapsed_ns": point(3), "worker_begin_elapsed_ns": point(-3),
            "worker_end_elapsed_ns": point(5), "worker_run_ns": 8_000_000,
            "completed_dependency": {"mode": "new", "work_ns": 7_000_000,
                                     "caller_ns": None, "rpc_done": True}, "rpc": rpc}
    return {"event": {"request_id": request_id, "semantic_observation": {
        "rerank": {"mode": "speculative", "caller_ns": 1_000_000},
        "rerank_execution": {"clock_basis": "handler", "speculation": slot, "fallback": None}}}}


class SyntheticChecks(unittest.TestCase):
    def analyze(self, rows, phase="G32-R07"):
        return analyze_rerank_events(rows, run_phase=phase,
                                     gateway_process_identity="synthetic-pid|creation|binary")

    def test_units_null_zero_negative_and_input_immutable(self):
        raw = {"point_ns": -1_500_000, "zero_ns": 0, "missing_ns": None,
               "worker_id": 2**63 + 7, "nested": {"elapsed_ns": 2_500_000}}
        original = copy.deepcopy(raw)
        converted = convert_ns_fields(raw)
        self.assertEqual(converted["point_ms"], -1.5)
        self.assertEqual(converted["zero_ms"], 0)
        self.assertIsNone(converted["missing_ms"])
        self.assertEqual(converted["worker_id"], 2**63 + 7)
        self.assertEqual(converted["nested"]["elapsed_ms"], 2.5)
        self.assertEqual(raw, original)
        with self.assertRaises(ValueError):
            convert_ns_fields({"x_ns": True})
        with self.assertRaises(ValueError):
            convert_ns_fields({"x_ns": 1, "x_ms": 99})

    def test_shared_owner_different_origin_and_overlap_not_added(self):
        rows = [event("a"), event("b", 50_000_000)]
        original = copy.deepcopy(rows)
        result = self.analyze(rows)
        self.assertEqual(rows, original)
        self.assertEqual(result["counts"]["rpc_copies"], 2)
        self.assertEqual(result["counts"]["unique_RPC_owners"], 1)
        owner = result["unique_RPC_owners"][0]
        self.assertFalse(owner["conflict"])
        self.assertEqual(owner["copies"], 2)
        self.assertEqual(owner["facts"]["intervals_ms"]["Do_to_headers_ms"], 3)
        spec = result["requests"][0]["slots"]["speculation"]
        self.assertEqual(spec["intervals_ms"]["caller_wall_ms"], 1)
        self.assertEqual(spec["intervals_ms"]["worker_run_ms"], 8)
        self.assertEqual(spec["rpc_intervals_ms"]["RPC_owner_wall_ms"], 7)
        self.assertNotIn("total_ms", spec)
        self.assertEqual(result["requests"][0]["legacy_caller_kind"], "apply_wait")
        projected = result["requests"][0]["rerank_execution_ms"]["speculation"]["rpc"]
        self.assertEqual(projected["build_begin_elapsed_ms"], -2)
        self.assertIsNone(projected["service_eval_end_elapsed_ms"])
        self.assertEqual(owner["identity"]["worker_id"], 2**63 + 7)
        self.assertNotEqual(self.analyze(rows, "other")["unique_RPC_owners"][0]["identity"], owner["identity"])

    def test_missing_unfinished_and_fallback(self):
        row = event("unfinished")
        root = row["event"]["semantic_observation"]["rerank_execution"]
        root["speculation"]["completed_dependency"] = None
        root["speculation"]["rpc"] = None
        root["speculation"]["worker_run_ns"] = None
        root["speculation"]["caller_end_elapsed_ns"] = None
        root["fallback"] = {"invocation": 2, "caller_begin_elapsed_ns": 0,
                            "caller_end_elapsed_ns": 0, "completed_dependency": None, "rpc": None}
        result = self.analyze([{}, row])
        self.assertEqual(result["counts"]["requests"], 2)
        self.assertEqual(result["counts"]["root_missing"], 1)
        self.assertEqual(result["counts"]["unique_RPC_owners"], 0)
        spec = result["requests"][1]["slots"]["speculation"]
        self.assertIsNone(spec["intervals_ms"]["caller_wall_ms"])
        self.assertIsNone(spec["intervals_ms"]["worker_run_ms"])
        self.assertEqual(result["requests"][1]["slots"]["fallback"]["intervals_ms"]["caller_wall_ms"], 0)

    def test_conflicting_copies_fail_closed(self):
        a, b = event("a"), event("b")
        b["event"]["semantic_observation"]["rerank_execution"]["speculation"]["rpc"]["status"] = "read_error"
        result = self.analyze([a, b])
        self.assertEqual(result["counts"]["RPC_owner_conflicts"], 1)
        self.assertIsNone(result["unique_RPC_owners"][0]["facts"])


if __name__ == "__main__":
    unittest.main()
