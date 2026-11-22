import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch


sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "runner"))

import batch_report
from test_planning_defer_trial import cut
from test_rerank_http_timing_report import PID, START_NS, WINDOW_NS, attempt


class BatchReportTest(unittest.TestCase):
    def test_threshold_remains_strict_and_domain_proof_gates_only_claims(self):
        with TemporaryDirectory() as temporary:
            case_a, case_b = (Path(temporary) / name for name in ("a", "b"))
            native = [self.arm(case, elapsed) for case, elapsed in ((case_a, 51_000_000), (case_b, 50_000_000))]

            def run(domain):
                with patch.object(batch_report.planning, "arm_report", side_effect=native):
                    return batch_report.report(case_a, case_b, [], execution_verified=True,
                                               probe_verified=True, domain_verified=domain)

            good = run({"A": True, "B": True})
            self.assertTrue(good["comparison_eligible"])
            self.assertEqual(good["B"]["expected_native_batch"], {"n_batch": 512, "n_ubatch": 512})
            self.assertEqual(good["B"]["prompt_coalescing_target_tokens"], 384)
            self.assertIs(good["B"]["full_http_p99_lt_50ms"]["passed"], False)
            self.assertEqual(good["B"]["full_http_p99_lt_50ms"]["p99_ms"], 50)
            self.assertEqual(good["B"]["rerank_http"]["expected_actual_attempts"], 101)
            self.assertEqual(good["B"]["rerank_http"]["observed_terminal_status"], {"completed": 100, "canceled": 1})
            self.assertEqual(good["B"]["rerank_http"]["http_ms_observed"]["at_or_above_50ms"], 100)
            self.assertEqual(good["paired"]["deltas_b_minus_a"]["http_p99_ms"], -1)

            rejected = run({"A": True, "B": 1})
            self.assertFalse(rejected["comparison_eligible"])
            self.assertIsNone(rejected["paired"])
            self.assertIsNone(rejected["B"]["full_http_p99_lt_50ms"]["passed"])
            self.assertEqual(rejected["B"]["rerank_http"]["http_ms_observed"]["at_or_above_50ms"], 100)

            with (case_b / "gateway.log").open("ab") as log:
                log.write((json.dumps(attempt(1, elapsed=50_000_000)) + "\n").encode())
            duplicate = run({"A": True, "B": True})
            self.assertFalse(duplicate["comparison_eligible"])
            self.assertIsNone(duplicate["paired"])
            self.assertEqual(duplicate["B"]["rerank_http"]["lanes"]["lookup"]["duplicate_ordinals"], [1])

    @staticmethod
    def arm(case, elapsed):
        case.mkdir()
        artifacts = {
            "manifest.json": dict(gateway_sha256=batch_report.NO_SPEC_SHA, role="G",
                                  start_unix=WINDOW_NS // 1_000_000_000),
            "native-result.json": dict(returncode=0, error=None, cleanup_alive=[]),
            "analysis.json": dict(native_summary=dict(is_complete=True, was_cancelled=False),
                                  counts=dict(requests=2, native_raw_records=2, native_metric_records=2)),
            "planning-residents.json": dict(gateway_env=batch_report.GATEWAY_ENV),
        }
        for name, value in artifacts.items():
            (case / name).write_text(json.dumps(value), encoding="utf-8")
        cut(case, "before", 0, 0)
        cut(case, "after", 100, 1)
        marker = dict(msg="rerank_http_timing_start", version=1, pid=PID,
                      process_start_time_seconds=START_NS // 1_000_000_000)
        rows = [marker, *(attempt(i, elapsed=elapsed) for i in range(1, 101)),
                attempt(1, lane="background", status="canceled")]
        (case / "gateway.log").write_bytes(b"".join((json.dumps(row) + "\n").encode() for row in rows))
        verified = dict(checks={"fixture": True},
                        gateway_sha256=batch_report.NO_SPEC_SHA, input_sha256="fixture", residents_sha256="fixture",
                        normalized_config_sha256="fixture", seed_protocol="fixture", points_after_prime=64,
                        ttft_ms={"p99": 1}, origin_tpot_ms={"mean": 1},
                        window_timing={"success_rps_including_drain": 1}, semantic_requests=1)
        return verified, {1}, set(), {0: 1}


if __name__ == "__main__":
    unittest.main()
