import unittest

from analyze_tail import cohort, difference, distribution


def row(request_id, value, kind="new", **changes):
    record = dict(request_id=request_id, first_visible_content_ttft_ms=str(value),
                  kind=kind, backend_id="node", cache_status="MISS", error="",
                  request_state="completed", response_complete="true",
                  first_content_observed="true", status_code="200")
    record.update(changes)
    return record


class TailTests(unittest.TestCase):
    def test_tail_join_preserves_missing_stages_and_uses_local_intervals(self):
        rows = [row(str(i), i) for i in range(100)]
        mock = {"99": [dict(backend_id="node", queue_wall_ms=0, prefill_wall_ms=20,
                           prefill_end_elapsed_ms=21, first_content_elapsed_ms=25)]}
        gateway = {"99": [dict(gateway_decision_started_elapsed_ms=2,
                              gateway_decision_completed_elapsed_ms=3,
                              gateway_dispatch_started_elapsed_ms=4,
                              first_visible_ttft_ms=90)]}
        result = cohort(rows, mock, gateway)
        self.assertEqual(result["client_ttft"]["p99_ms"], 98.01)
        tail = result["slowest_one_percent"]
        self.assertEqual(tail["requests"], 1)
        self.assertEqual(tail["stages"]["mock_after_prefill_ms"]["mean_ms"], 4)
        self.assertEqual(tail["stages"]["gateway_dispatch_to_first_content_ms"]["mean_ms"], 86)
        self.assertIsNone(tail["stages"]["gateway_semantic_ms"]["mean_ms"])

    def test_invalid_and_failed_samples_are_counted_and_not_zero_filled(self):
        rows = [row("ok", 10), row("nan", "nan"), row("inf", "inf"),
                row("negative", -1), row("failed", 500, error="timeout"),
                row("partial", 600, response_complete="false")]
        result = cohort(rows, {}, {})
        self.assertEqual(result["excluded_ttft_samples"], 5)
        self.assertEqual(result["client_ttft"]["samples"], 1)
        self.assertIsNone(result["slowest_one_percent"]["stages"]["mock_queue_wall_ms"]["mean_ms"])
        self.assertEqual(distribution([])["samples"], 0)
        self.assertIsNone(difference({"end": 1, "start": 2}, "end", "start"))

    def test_duplicate_or_wrong_backend_logs_do_not_silently_join(self):
        for records in ([dict(backend_id="other")], [dict(backend_id="node")] * 2):
            result = cohort([row("id", 10)], {"id": records}, {})
            tail = result["slowest_one_percent"]
            self.assertEqual(tail["matched_logs"]["mock_ambiguous_or_backend_mismatch"], 1)
            self.assertEqual(tail["stages"]["mock_prefill_wall_ms"]["samples"], 0)


if __name__ == "__main__":
    unittest.main()
