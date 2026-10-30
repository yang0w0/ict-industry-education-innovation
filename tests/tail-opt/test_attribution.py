"""Statistical regressions for attribution; no services or internal Go imports."""
import json
import tempfile
import unittest
from pathlib import Path

import analyze_baseline_ledger as ledger
import run_attribution as campaign
import analyze_attribution as attribution


class AttributionTests(unittest.TestCase):
    def test_client_windows_close_with_observed_zero(self):
        row = dict(first_content_observed="true", first_content_elapsed_ns="5000000",
            request_prep_observed="true", request_prep_elapsed_ns="0",
            request_written_observed="true", request_written_elapsed_ns="1000000", request_write_events="1",
            first_response_byte_observed="true", first_response_byte_elapsed_ns="3000000", first_response_byte_events="1",
            response_headers_available_observed="true", response_headers_available_elapsed_ns="4000000")
        state, parts = attribution.client_phase_windows(row)
        self.assertEqual(state, "valid")
        self.assertEqual(parts["request_prep"], 0)
        self.assertEqual(sum(parts.values()), 5)

    def test_client_windows_do_not_invent_missing_or_multi_attempt_phases(self):
        self.assertEqual(attribution.client_phase_windows({})[0], "missing")
        row = dict(first_content_observed="true", first_content_elapsed_ns="5000000",
            request_prep_observed="true", request_prep_elapsed_ns="0",
            request_written_observed="true", request_written_elapsed_ns="3000000", request_write_events="2",
            first_response_byte_observed="true", first_response_byte_elapsed_ns="2000000", first_response_byte_events="1",
            response_headers_available_observed="true", response_headers_available_elapsed_ns="4000000")
        self.assertEqual(attribution.client_phase_windows(row)[0], "multiple_events")
        row["request_write_events"] = "1"
        self.assertEqual(attribution.client_phase_windows(row)[0], "event_order_not_applicable")

    def row(self, **changes):
        row = dict(status_code="200", request_state="completed", client_tpot_state="valid",
                   client_tpot_valid_ms="10", completion_tokens="512",
                   first_content_elapsed_ns="1000000", last_content_elapsed_ns="11000000")
        row.update(changes)
        return row

    def test_zero_and_nonfinite_are_distinct_from_missing(self):
        self.assertEqual(ledger.num({"v": 0}, "v"), 0)
        for value in [None, "", "nan", "inf", []]:
            self.assertIsNone(ledger.num({"v": value}, "v"))

    def test_paired_windows_keep_signed_differences_and_validate_work(self):
        mock = dict(first_content_elapsed_ms=1, decode_start_elapsed_ms=0,
                    decode_wall_ms=12, output_work_units=512)
        pair = ledger.paired_window(self.row(), mock)
        self.assertEqual(pair["signed_delta_ms"], -1)
        mock["output_work_units"] = 511
        self.assertIsNone(ledger.paired_window(self.row(), mock))
        mock["output_work_units"] = 512
        self.assertIsNone(ledger.paired_window(self.row(last_content_elapsed_ns="1000000"), mock))
        self.assertIsNone(ledger.paired_window(self.row(cache_status="HIT"), mock))

    def test_quantile_difference_is_not_a_paired_residual(self):
        rows = []
        for client, mock, delta in [(10, 200, -190), (100, 10, 90), (99, 11, 88)]:
            rows.append(dict(_tpot=client, _mock_tpot=mock, _log=None,
                _paired_window=dict(client_ms=client, mock_ms=mock, signed_delta_ms=delta)))
        result = ledger.tpot_ledger(rows, 100)
        self.assertEqual(result["mock_p99"], 200)  # Includes the non-client-tail outlier.
        self.assertEqual(result["paired_windows"]["signed_delta_ms"]["p99"], 90)
        self.assertFalse(result["causal_attribution_supported"])
        self.assertNotIn("gateway_attributable_ms", result)
        self.assertNotIn("residual_ms", result)

    def test_client_handler_ttft_gap_keeps_boundary_and_missing_distinctions(self):
        row = self.row(first_content_elapsed_ns="10000000")
        self.assertEqual(ledger.paired_ttft_window(row, {"gateway_ttft_ms": 7})["signed_delta_ms"], 3)
        self.assertEqual(ledger.paired_ttft_window(row, {"gateway_ttft_ms": 12})["signed_delta_ms"], -2)
        self.assertIsNone(ledger.paired_ttft_window(row, None))
        self.assertIsNone(ledger.paired_ttft_window(row, {"gateway_ttft_ms": None}))

    def test_503_capacity_rejection_is_not_automatically_a_timeout(self):
        self.assertFalse(ledger.is_timeout(dict(status_code="503", error="at capacity")))
        self.assertTrue(ledger.is_timeout(dict(status_code="504")))
        self.assertTrue(ledger.is_timeout(dict(status_code="503", error="queue deadline exceeded")))

    def test_queue_redispatch_is_not_an_application_network_retry(self):
        self.assertFalse(ledger.is_retry({"client_attempts": "1"}, {"redispatch": 3, "retries": 0}))
        self.assertTrue(ledger.is_retry({"client_attempts": "2"}, {}))
        self.assertTrue(ledger.is_retry({"client_attempts": "1"}, {"retries": 1}))

    def test_prefill_bound_requires_all_cold_and_prefix_reuse_off(self):
        rows = [dict(_ok=True, _pool="cold", _ttft=4766, prompt_tokens="2900")]
        protocol = dict(mock=dict(base_latency_ms=[438, 876], prefix_cache_capacity=0))
        result = ledger.cold_ttft_bound(rows, protocol)
        self.assertTrue(result["valid"])
        self.assertEqual(result["fastest_prefill_p99_ms"], 3613.5)
        self.assertAlmostEqual(result["optimistic_reduction_upper"], 1 - 3613.5 / 4766)
        rows[0]["_pool"] = "hot_exact"
        self.assertFalse(ledger.cold_ttft_bound(rows, protocol)["valid"])
        rows[0]["_pool"] = "cold"
        protocol["mock"]["prefix_cache_capacity"] = 64
        self.assertFalse(ledger.cold_ttft_bound(rows, protocol)["valid"])

    def test_occupancy_uses_real_capacity_and_time_not_sample_count(self):
        with tempfile.TemporaryDirectory() as directory:
            folder = Path(directory)
            records = []
            for t in range(0, 101, 10):
                records.append(dict(t=t, nodes=[dict(node=f"node-{i}", inflight=i,
                    max_inflight=i+1, waiting=0) for i in range(1, 5)]))
            (folder / "load-samples.jsonl").write_text("\n".join(json.dumps(r) for r in records), encoding="utf-8")
            result = ledger.load_rho(folder)
            self.assertTrue(result["steady_window"])
            self.assertEqual(result["samples"], 6)
            self.assertAlmostEqual(result["cluster_rho"]["mean"], 10 / 14)

    def test_fixed_arrival_trace_preserves_request_content(self):
        with tempfile.TemporaryDirectory() as directory:
            source, target = Path(directory) / "source", Path(directory) / "target"
            original = [dict(i=9+i, at_ms=0, prompt=f"request {i}", system="fixed", max_tokens=512) for i in range(3)]
            source.write_text("\n".join(json.dumps(r) for r in original), encoding="utf-8")
            campaign.make_trace(source, target, 3, 4)
            result = [json.loads(line) for line in target.read_text(encoding="utf-8").splitlines()]
            self.assertEqual([r["at_ms"] for r in result], [0, 250, 500])
            self.assertEqual([r["prompt"] for r in result], [r["prompt"] for r in original])
            self.assertEqual([r["max_tokens"] for r in result], [512]*3)


if __name__ == "__main__":
    unittest.main()
