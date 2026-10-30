"""Statistical regressions for the stability matrix; no services or internal Go imports."""
import json
import tempfile
import unittest
from pathlib import Path

import analyze_baseline_ledger as ledger
import analyze_stability as stability
import compact_evidence


PROTOCOL = dict(mock=dict(tpot_duration_ns=9500000, batch_threshold=6, batch_slope=0.02,
                          batch_max_multiple=2.0))


def ok_row(request_id, ttft_ms):
    return dict(request_id=request_id, status_code="200", request_state="completed",
                first_content_elapsed_ns=str(int(ttft_ms * 1e6)), client_tpot_state="valid",
                client_tpot_valid_ms="10", generation_state="valid",
                mock_decode_valid_ms_per_work_unit="19.5", completion_tokens="512",
                max_tokens="512", prompt_tokens="1000", trace_index=request_id,
                _ok=True, _ttft=ttft_ms, _timeout=False, _client_tpot=10.0, _mock_tpot=19.5,
                _output=512, _max_tokens=512, _prompt=1000)


class TailQueueFractionTests(unittest.TestCase):
    """The tail fraction is a per-request ratio, averaged over the slowest 1%."""

    def build(self, count, ttft_and_wait):
        rows, logs = [], {}
        for index, (ttft, wait) in enumerate(ttft_and_wait):
            request_id = f"r{index}"
            rows.append(ok_row(request_id, ttft))
            segments = {"upstream_headers": 1.0}
            if wait is not None:
                segments["queue_wait"] = wait
            logs[request_id] = {"segments": segments}
        return rows, logs

    def test_fraction_is_mean_of_per_request_ratios(self):
        # 100 requests: 99 fast without queueing, 1 slow with a 2ms wait.
        pairs = [(10.0, None)] * 99 + [(20.0, 2.0)]
        rows, logs = self.build(100, pairs)
        result = stability.tail_fraction(rows, logs)
        self.assertEqual(result["tail_n"], 1)
        # 2ms wait on a 20ms TTFT is 10%, not "tail mean 2000 / population P99".
        self.assertAlmostEqual(result["tail_fraction_mean"], 0.1, places=9)

    def test_fraction_does_not_use_population_p99(self):
        # One request with a huge queue wait on a fast request, and a separate
        # very slow request without queueing. Dividing the tail queue mean by
        # the population P99 would give a different number than the per-request
        # ratio averaged over the slowest 1%.
        pairs = [(10.0, 5.0)] * 99 + [(1000.0, None)]
        rows, logs = self.build(100, pairs)
        result = stability.tail_fraction(rows, logs)
        self.assertAlmostEqual(result["tail_fraction_mean"], 0.0, places=9)
        self.assertEqual(result["tail_pair_n"], 1)

    def test_absent_queue_wait_is_zero_not_missing(self):
        rows, logs = self.build(10, [(10.0, None)] * 10)
        result = stability.tail_fraction(rows, logs)
        self.assertEqual(result["observed_queue_n"], 0)
        self.assertEqual(result["tail_fraction_mean"], 0.0)

    def test_requests_without_a_gateway_record_are_excluded_from_the_pair_count(self):
        rows, logs = self.build(10, [(10.0, 1.0)] * 10)
        del logs["r0"]
        result = stability.tail_fraction(rows, logs)
        self.assertEqual(result["tail_pair_n"], 1)


class TpotSensitivityTests(unittest.TestCase):
    """The Mock curve is mapped back onto the effective whole-request inflight."""

    def write(self, records):
        folder = Path(tempfile.mkdtemp())
        (folder / "mock-1.log").write_text("\n".join(json.dumps(record) for record in records) + "\n",
                                            encoding="utf-8")
        return folder

    def stage(self, sleep_per_unit_ms, units=512):
        return dict(event="mock_request_stages", status="completed", request_id="x",
                    output_work_units=units, decode_sleep_sum_ms=sleep_per_unit_ms * units,
                    decode_wall_ms=sleep_per_unit_ms * units)

    def test_flat_linear_and_capped_regimes_are_separated(self):
        folder = self.write([
            self.stage(9.5),          # inflight <= threshold -> flat
            self.stage(11.4),         # multiple 1.2 -> inflight 6 + 10
            self.stage(19.0),         # multiple 2.0 -> capped
        ])
        result = stability.tpot_sensitivity(folder, PROTOCOL)
        self.assertEqual(result["regime_counts"], {"flat_le_threshold": 1, "sensitive": 1, "capped": 1})
        self.assertAlmostEqual(result["inferred_inflight_exact"]["p50"], 16.0, places=6)
        self.assertAlmostEqual(result["inferred_inflight_lower_bound"]["p50"], 56.0, places=6)

    def test_incomplete_and_failed_stages_are_not_measured(self):
        folder = self.write([
            dict(event="mock_request_stages", status="cancelled_or_incomplete", request_id="x",
                 output_work_units=512, decode_sleep_sum_ms=19.0),
            self.stage(11.4),
        ])
        result = stability.tpot_sensitivity(folder, PROTOCOL)
        self.assertEqual(result["n_measured"], 1)


class TailAttributionTests(unittest.TestCase):
    """Ingress delay and gateway queue wait are different things."""

    def build(self, rows, records):
        return rows, records, {row["request_id"]: {"segments": {}} for row in rows}

    def test_ingress_is_reported_separately_from_queue_wait(self):
        # 100 requests so the slowest 1% is a single request.
        rows = []
        for index in range(100):
            row = ok_row(f"r{index}", 100.0 if index < 99 else 500.0)
            row["_ok"] = True
            row["_ttft"] = 100.0 if index < 99 else 500.0
            rows.append(row)
        records = {}
        logs = {}
        for index in range(100):
            request_id = f"r{index}"
            records[request_id] = {"request_id": request_id, "ingress_ms": 0.0, "backend_id": "node-1"}
            logs[request_id] = {"segments": {"upstream_headers": 1000.0, "queue_wait": 2000.0}}
        records["r99"].update({"ingress_ms": 4000.0, "backend_id": "node-2",
                               "gateway_accept_to_active_ns": 1})
        logs["r99"] = {"segments": {"upstream_headers": 1000.0}}
        result = stability.tail_attribution(rows, records, logs)
        tail = result["tail"]
        self.assertEqual(tail["n"], 1)
        self.assertEqual(tail["paired_n"], 1)
        self.assertAlmostEqual(tail["ingress_ms"]["p50"], 4000.0, places=6)
        self.assertIsNone(tail["gateway_queue_wait_ms"]["p50"])
        self.assertEqual(tail["first_request_on_connection_n"], 1)
        whole = result["whole_success"]
        self.assertEqual(whole["n"], 100)
        self.assertEqual(whole["paired_n"], 100)
        self.assertAlmostEqual(whole["gateway_queue_wait_ms"]["p50"], 2000.0, places=6)
        # One request carries 4s of ingress delay out of 99*100ms + 500ms of TTFT.
        self.assertAlmostEqual(whole["ingress_share_of_mean_ttft"], 4000.0 / 10400.0, places=9)


class CompactionTests(unittest.TestCase):
    """Folding the bulky per-candidate dump must not change any recomputable number."""

    def test_compaction_keeps_the_request_marker_and_the_phase_segments(self):
        folder = Path(tempfile.mkdtemp())
        record = {
            "msg": "request", "request_id": "r1", "status": 200, "backend_id": "node-1",
            "retries": 0, "queue_redispatch_attempts": 3, "queue_reject": "wait_timeout",
            "first_visible_ttft_ms": 12.5, "gateway_accept_to_active_ns": 7,
            "gateway_active_to_handler_ns": 0, "ingress_ms": 1234.5,
            "phase_segments": {"queue_wait_ms": 2000.0, "prefill_ms": 7227.0, "upstream_headers_ms": 7694.0},
            "route_decision_evidence": [{
                "request_id": "r1", "selected_backend": "node-1",
                "candidate_backend_ids": ["node-1", "node-2"],
                "candidate_scores": [
                    {"backend_id": "node-1", "cost": 1.0, "cost_unit": "ms",
                     "contributions": {"affinity": 0}, "selected_by_scheduler": True,
                     "conservative_ttft_ms": 100, "ttft_signal_valid": True},
                    {"backend_id": "node-2", "cost": 2.0, "cost_unit": "ms",
                     "contributions": {"affinity": 0}, "selected_by_scheduler": False,
                     "conservative_ttft_ms": 200, "ttft_signal_valid": True},
                ],
                "fields": [{"field": "gpu_usage", "value": 1}] * 50,
            }],
        }
        (folder / "gateway.log").write_text(json.dumps(record) + "\n", encoding="utf-8")
        result = compact_evidence.compact_folder(folder)
        text = (folder / "gateway.log").read_text(encoding="utf-8")
        self.assertIn('"msg":"request"', text)
        logs = stability.gateway_logs(folder)
        self.assertIn("r1", logs)
        self.assertEqual(logs["r1"]["segments"]["queue_wait"], 2000.0)
        self.assertEqual(logs["r1"]["redispatch"], 3)
        self.assertEqual(logs["r1"]["queue_reject"], "wait_timeout")
        self.assertEqual(logs["r1"]["gateway_accept_to_active_ns"], 7)
        self.assertLess(result["gateway"]["bytes_after"], result["gateway"]["bytes_before"])

    def test_compaction_keeps_every_request_including_failures(self):
        folder = Path(tempfile.mkdtemp())
        lines = []
        for index in range(5):
            status = 503 if index == 4 else 200
            lines.append(json.dumps({"msg": "request", "request_id": f"r{index}", "status": status,
                                     "phase_segments": {"queue_wait_ms": 1.0}}))
        (folder / "gateway.log").write_text("\n".join(lines) + "\n", encoding="utf-8")
        result = compact_evidence.compact_folder(folder)
        self.assertEqual(result["gateway"]["requests"], 5)
        records = stability.gateway_records(folder)
        self.assertEqual(len(records), 5)
        self.assertEqual(sorted(record["status"] for record in records), [200, 200, 200, 200, 503])


if __name__ == "__main__":
    unittest.main()
