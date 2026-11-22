import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock, patch

import test_four_timestamp_report as fixture
from ts1_trial import JOB, SERVER_TRACE, CUPTI_TRACE
from ts1_canary import assess, count_live_kernels, stress


class PressureCanaryTest(unittest.TestCase):
    def test_live_counter_retries_only_unfinished_row(self):
        with TemporaryDirectory() as temporary:
            path = Path(temporary) / "ledger"
            path.write_bytes(b'{"event":"kernel","start_ns":99}\n{"event":"kernel","start_ns":101}\n{"event":"kernel"')
            with path.open("rb") as stream:
                self.assertEqual(count_live_kernels(stream, 100), 1)
                with path.open("ab") as writer:
                    writer.write(b',"start_ns":102}\n')
                self.assertEqual(count_live_kernels(stream, 100), 1)
                self.assertEqual(count_live_kernels(stream, 100), 0)

    def test_pressure_wave_uses_distinct_ordinals_and_respects_live_floor(self):
        with TemporaryDirectory() as temporary:
            trace = Path(temporary) / CUPTI_TRACE
            trace.touch()
            sends = Mock()
            drain = Mock()
            with patch("ts1_canary.tagged_request", return_value=None) as tags, \
                    patch("ts1_canary.probe_scores", sends), patch("ts1_canary.count_live_kernels", return_value=110_000):
                rows, start, end, observed = stress("http://127.0.0.1:18193/rerank", "ab" * 16,
                                                    [{"documents": ["a"]}], trace, Mock(), drain)
            self.assertEqual(observed, 110_000)
            self.assertLessEqual(start, end)
            self.assertEqual([row["ordinal"] for row in rows], list(range(1, 33)))
            self.assertCountEqual([call.args[2] for call in tags.call_args_list], range(1, 33))
            self.assertEqual(JOB, "latency-loop-ts2")

    def test_pressure_assay_rejects_low_coverage_and_archive_style_loss(self):
        sample = fixture.FourTimestampReportTest()
        sample.setUp()
        self.addCleanup(sample.doCleanups)
        report = fixture.ts1
        sample.scope["collector_revision"] = 2
        sample.cupti_start.update(report.CUPTI_ACTIVITY_CONFIG)
        sample.cupti_end["ts1_activity"] = dict.fromkeys((*report.CUPTI_ACTIVITY_ERRORS,
                                                         *report.CUPTI_ACTIVITY_COUNTS), 0)
        sample.cupti_end["ts1_activity"].update(host_peak=1, host_requests=2, host_completed=2, normal_flushes=1)
        sample.server_end.update(dict.fromkeys((*report.SERVER_DROP_FIELDS, *report.SERVER_CPU_FIELDS.values()), 0))
        for row in sample.server:
            if row["event"] in report.SERVER_CPU_FIELDS:
                row["thread_cpu_status"] = "observed"
        attempts = [dict(lane=lane, ordinal=1, elapsed_ns=49_000_000, status="completed", document_count=1)
                    for lane in ("lookup", "background")]

        def run(minimum):
            sample.result()
            for old, new in (("server.jsonl", SERVER_TRACE), ("cupti.jsonl", CUPTI_TRACE)):
                (sample.case / new).write_bytes((sample.case / old).read_bytes())
            with patch("ts1_canary.MIN_KERNELS", minimum):
                return assess(sample.case, sample.scope, attempts)

        self.assertTrue(run(3)["passed"])
        self.assertFalse(run(4)["passed"])
        sample.cupti_start["ts1_host_phase_enabled"] = True
        bad_phase = run(3)
        self.assertFalse(bad_phase["passed"])
        self.assertTrue(bad_phase["checks"]["cupti"])
        self.assertFalse(bad_phase["host_phases"]["intact_if_active"])
        del sample.cupti_start["ts1_host_phase_enabled"]
        sample.cupti_end.update(dropped=1, error=True)
        rejected = run(3)
        self.assertFalse(rejected["passed"])
        self.assertFalse(rejected["checks"]["cupti"])


if __name__ == "__main__":
    unittest.main()
