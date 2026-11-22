"""Small parser/binding tests for a-l3low-novel-tail-v2.py.

These tests only exercise pure functions; they do not read the experiment
captures, start services, or execute the v1 script.
"""
import importlib.util
import unittest
from pathlib import Path

MODULE_PATH = Path(__file__).with_name("a-l3low-novel-tail-v2.py")


def load_module():
    spec = importlib.util.spec_from_file_location("novel_tail_v2", MODULE_PATH)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class NovelTailV2Test(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.m = load_module()

    def test_missing_observed_is_null(self):
        row = {
            "trace_index": "1",
            "kind": "novel",
            "request_id": "req_1_1_a",
            "first_content_observed": "false",
            "first_content_elapsed_ns": "123",
            "first_response_byte_observed": "false",
            "first_response_byte_elapsed_ns": "100",
            "connection_wait_observed": "false",
            "connection_wait_ns": "5",
            "request_prep_observed": "true",
            "request_prep_elapsed_ns": "",
        }
        parsed = self.m.parse_client_row(row)
        self.assertIsNone(parsed["first_content_ms"])
        self.assertIsNone(parsed["first_response_byte_ms"])
        self.assertIsNone(parsed["connection_wait_ms"])
        self.assertIsNone(parsed["request_prep_ms"])

    def test_observed_zero_stays_zero(self):
        row = {
            "trace_index": "2",
            "kind": "novel",
            "request_id": "req_2_2_b",
            "first_content_observed": "true",
            "first_content_elapsed_ns": "0",
            "request_prep_observed": "true",
            "request_prep_elapsed_ns": "0",
            "connection_wait_observed": "true",
            "connection_wait_ns": "3199500",
            "request_written_observed": "true",
            "request_written_elapsed_ns": "3199500",
        }
        parsed = self.m.parse_client_row(row)
        self.assertEqual(parsed["first_content_ms"], 0.0)
        self.assertEqual(parsed["request_prep_ms"], 0.0)
        self.assertEqual(parsed["connection_wait_ms"], 3.1995)
        self.assertEqual(parsed["request_written_ms"], 3.1995)

    def test_connection_wait_is_subinterval_not_additive(self):
        # request_written contains prep+connection_wait; v1 summed them again.
        row = {
            "trace_index": "3",
            "kind": "novel",
            "request_id": "req_3_3_c",
            "first_content_observed": "true",
            "first_content_elapsed_ns": "191255300",
            "first_response_byte_observed": "true",
            "first_response_byte_elapsed_ns": "124822000",
            "request_prep_observed": "true",
            "request_prep_elapsed_ns": "0",
            "connection_wait_observed": "true",
            "connection_wait_ns": "3199500",
            "request_written_observed": "true",
            "request_written_elapsed_ns": "3199500",
            "dispatch_lag_ns": "2789500",
        }
        parsed = self.m.parse_client_row(row)
        self.assertEqual(parsed["request_written_ms"], parsed["connection_wait_ms"] + parsed["request_prep_ms"])
        self.assertEqual(parsed["first_content_ms"] - parsed["first_response_byte_ms"], 66.4333)

    def test_mock_decode_requires_both_fields(self):
        self.assertIsNone(self.m.mock_decode_before_first_content({
            "first_content_elapsed_ms": 187.654, "prefill_end_elapsed_ms": None}))
        self.assertIsNone(self.m.mock_decode_before_first_content({
            "first_content_elapsed_ms": None, "prefill_end_elapsed_ms": 120.605}))
        self.assertAlmostEqual(self.m.mock_decode_before_first_content({
            "first_content_elapsed_ms": 187.654, "prefill_end_elapsed_ms": 120.605}), 67.049)

    def test_join_by_request_id_and_sequential_bound(self):
        rows = [{"trace": 77, "request_id": "req_77", "kind": "novel",
                 "client": {"first_content_ms": 242.7771, "first_response_byte_ms": 175.7286,
                            "dispatch_lag_ms": 0.3139, "request_prep_ms": 0.0,
                            "connection_wait_ms": None, "request_written_ms": None,
                            "first_frame_ms": 175.7286, "last_content_ms": None, "total_ms": None,
                            "prompt_tokens": 18, "completion_tokens": 22},
                 "gateway": {"semantic_query_ms": 55.0, "gateway_dispatch_started_ms": 55.122,
                             "stage_prefill_ms": 120.605, "first_visible_ttft_ms": 242.7771},
                 "mock": {"first_content_elapsed_ms": 187.654, "prefill_end_elapsed_ms": 120.605,
                          "prefill_rule_ms": 120.0},
                 "derived": {"client_content_after_first_byte_ms": 67.0485,
                             "mock_decode_before_first_content_ms": 67.049,
                             "gateway_pre_dispatch_ms": 55.122}}]
        # analyze() re-binds from raw rows + indexes; use a tiny fake pair here.
        gw = {"req_77": rows[0]["gateway"]}
        mk = {"req_77": rows[0]["mock"]}
        arm = [{"trace": 77, "request_id": "req_77", "kind": "novel",
                "dispatch_lag_ms": 0.3139, "request_prep_ms": 0.0, "connection_wait_ms": None,
                "request_written_ms": None, "first_response_byte_ms": 175.7286,
                "first_frame_ms": 175.7286, "first_content_ms": 242.7771,
                "last_content_ms": None, "total_ms": None, "prompt_tokens": 18,
                "completion_tokens": 22, "cache_outcome": "MISS", "request_state": "completed"}]
        out = self.m.analyze(arm, gw, mk)
        self.assertEqual(out["joined_complete_three_domains"], 1)
        self.assertAlmostEqual(out["derived"]["sequential_lower_bound_residual_ms"]["min"], 0.0011, places=6)
        self.assertEqual(out["derived"]["sequential_lower_bound_negative_count"], 0)
        self.assertEqual(out["gateway"]["semantic_query_ms"]["max"], 55.0)


if __name__ == "__main__":
    unittest.main()
