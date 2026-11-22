import json
from pathlib import Path
import tempfile
import unittest

import rerank_http_timing_report as timing
from test_planning_defer_trial import cut


GATEWAY_SHA = "f" * 64
PID = 302
START_NS = 1_700_000_000_000_000_000
WINDOW_NS = START_NS + 5_000_000_000


def attempt(ordinal, *, lane="lookup", pid=PID, start_ns=WINDOW_NS, elapsed=40_000_000,
            status="completed", queued=2_000_000):
    return dict(msg=timing.ATTEMPT, version=1, pid=pid, lane=lane, ordinal=ordinal,
                start_unix_ns=start_ns, elapsed_ns=elapsed, status=status, queue_to_submit_ns=queued)


class RerankHTTPReportTest(unittest.TestCase):
    def setUp(self):
        tmp = self.enterContext(tempfile.TemporaryDirectory())
        self.case = Path(tmp)
        self.write("manifest.json", dict(gateway_sha256=GATEWAY_SHA, role="G", start_unix=WINDOW_NS // 1_000_000_000))
        self.write("native-result.json", dict(returncode=0, error=None, cleanup_alive=[]))
        self.write("analysis.json", dict(native_summary=dict(is_complete=True, was_cancelled=False),
                                         counts=dict(requests=2, native_raw_records=2, native_metric_records=2)))
        self.write_lines("requests-audited.jsonl", [dict(session_num=0, request_id="one"),
                                                    dict(session_num=1, request_id="two")])
        self.marker = dict(msg=timing.START, version=1, pid=PID, process_start_time_seconds=START_NS // 1_000_000_000)
        cut(self.case, "before", 7, 4)
        cut(self.case, "after", 107, 5, start="1700000000.0")

    def write(self, name, value):
        (self.case / name).write_text(json.dumps(value), encoding="utf-8")

    def write_lines(self, name, values):
        (self.case / name).write_bytes(b"".join((json.dumps(value) + "\n").encode() for value in values))

    def report(self):
        return timing.summarize(self.case, GATEWAY_SHA)

    def test_reconciles_actual_attempts_independently_of_caller_scope(self):
        attempts = [attempt(i) for i in range(8, 107)]
        attempts.extend([
            attempt(107, elapsed=50_000_000, status="deadline"),
            attempt(5, lane="background", status="canceled", queued=None),
            attempt(7, elapsed=200_000_000),
            attempt(108, elapsed=200_000_000),
        ])
        caller = dict(msg="request", request_id="one", semantic_observation={
            "rerank": dict(mode="speculative", caller_ns=1_000_000, status="completed")
        })
        self.write_lines("gateway.log", [attempt(1, lane="unscoped", start_ns=START_NS), self.marker,
                                         *reversed(attempts), caller, dict(msg="request", request_id="two")])
        report = self.report()
        self.assertTrue(report["full_attempt_coverage"])
        self.assertTrue(report["full_http_p99_lt_50ms"]["passed"])
        self.assertEqual(report["full_http_p99_lt_50ms"]["p99_ms"], 40)
        self.assertEqual(report["expected_actual_attempts"], 101)
        self.assertEqual(report["http_ms_observed"]["at_or_above_50ms"], 1)
        self.assertEqual(report["http_ms_observed"]["max"], 50)
        self.assertEqual(report["admission_queue_to_submit_ms_observed"]["missing"], 1)
        self.assertEqual(report["observed_terminal_status"], dict(completed=99, deadline=1, canceled=1))
        self.assertEqual(report["unscoped_before_manifest"], 1)
        self.assertEqual((report["lanes"]["lookup"]["pre_cut_rows"], report["lanes"]["lookup"]["after_cut_rows"]), (1, 1))
        self.assertEqual(report["per_request_caller"]["speculative_apply_ms"]["p99"], 1)

    def test_preserves_missing_ordinals_duplicate_rows_and_truncated_tail(self):
        self.write_lines("gateway.log", [self.marker, attempt(8), attempt(8), attempt(9, pid=PID + 1)])
        with (self.case / "gateway.log").open("ab") as log:
            log.write(b'{"msg":"rerank_http_attempt","version":1,\n{"msg":"rerank_ht')
        report = self.report()
        self.assertFalse(report["full_attempt_coverage"])
        self.assertIsNone(report["full_http_p99_lt_50ms"]["passed"])
        self.assertEqual(report["lanes"]["lookup"]["duplicate_ordinals"], [8])
        self.assertEqual(report["lanes"]["lookup"]["missing_ordinal_ranges"], [[9, 107]])
        self.assertEqual(report["http_ms_observed"]["missing"], 101)
        self.assertEqual(report["integrity"]["unbound_process_rows"], 1)
        self.assertEqual(report["integrity"]["malformed_telemetry_rows"], 1)
        self.assertEqual(report["integrity"]["unterminated_tail"], 1)

    def test_requires_matching_started_process_drain_and_mode(self):
        self.write_lines("gateway.log", [self.marker, attempt(8)])
        cut(self.case, "after", 8, 4, start="1700000001")
        self.assertFalse(self.report()["counter_cuts"]["same_gateway_process"])
        cut(self.case, "after", 8, 4, flights=1)
        report = self.report()
        self.assertTrue(report["counter_cuts"]["startup_matches_process"])
        self.assertFalse(report["counter_cuts"]["memo_idle_at_both_cuts"])
        self.assertFalse(report["full_attempt_coverage"])
        cut(self.case, "after", 8, 4)
        self.write("planning-residents.json", dict(gateway_env={timing.TIMING_ENV: "0"}))
        self.assertFalse(self.report()["full_attempt_coverage"])
        self.write("planning-residents.json", dict(gateway_env={timing.TIMING_ENV: "1"}))
        self.assertTrue(self.report()["full_attempt_coverage"])
        self.assertFalse(timing.summarize(self.case, "a" * 64)["full_attempt_coverage"])

    def test_discloses_unscoped_and_requires_sample_floor(self):
        cut(self.case, "after", 8, 4)
        self.write_lines("gateway.log", [self.marker, attempt(8)])
        report = self.report()
        self.assertTrue(report["full_attempt_coverage"])
        self.assertIsNone(report["full_http_p99_lt_50ms"]["passed"])
        self.write_lines("gateway.log", [self.marker, attempt(8), attempt(1, lane="unscoped")])
        report = self.report()
        self.assertEqual(report["unscoped_window_unresolved"], 1)
        self.assertFalse(report["full_attempt_coverage"])
        probe = attempt(1, lane="unscoped", start_ns=START_NS)
        self.write_lines("gateway.log", [self.marker, attempt(8), probe, probe])
        report = self.report()
        self.assertEqual(report["unscoped_before_manifest"], 2)
        self.assertEqual(report["integrity"]["duplicate_unscoped_ordinals"], [1])
        self.assertFalse(report["full_attempt_coverage"])

    def test_exact_p99_at_the_boundary_does_not_pass(self):
        cut(self.case, "after", 107, 4)
        rows = [attempt(i, elapsed=49_999_999) for i in range(8, 107)]
        self.write_lines("gateway.log", [self.marker, *rows, attempt(107, elapsed=50_000_099)])
        threshold = self.report()["full_http_p99_lt_50ms"]
        self.assertEqual(threshold["p99_ms"], 50)
        self.assertIs(threshold["passed"], False)


if __name__ == "__main__":
    unittest.main()
