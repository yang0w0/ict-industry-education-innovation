from contextlib import redirect_stdout
import gzip
import io
import json
import sys
import tempfile
from pathlib import Path
import unittest
from unittest.mock import patch

import queue_report as report


LEASE = "a" * 32
PORT = 19011
INTERNAL = "b" * 64
EXTERNAL = "c" * 64
MS = 1_000_000


def anchor(pid, *, port=PORT, boot="d" * 64):
    return dict(event="anchor", process="engine", pid=pid, port=port, boot=boot, time_ns_id="e" * 64,
                aiperf_mono_confirmed=True)


def event(kind, at, *, pid=201, port=PORT, **facts):
    return dict(event=kind, at=at * MS, pid=pid, port=port, **facts)


def fixture():
    hq = [
        anchor(101),
        anchor(201),
        event("engine_handoff", 10, pid=101, internal=INTERNAL, external=EXTERNAL),
        event("enqueue", 111, internal=INTERNAL),
    ]
    core = [
        dict(anchor(201), lease=LEASE),
        event("intake_put", 35, lease=LEASE, internal=INTERNAL, recv_at=20 * MS, put_begin_at=30 * MS),
        event("intake_get", 101, lease=LEASE, internal=INTERNAL),
        event("head_submit", 60, lease=LEASE, head=1, probe_at=50 * MS, copy_ready=True, future_done=False,
              pending_first=True, submitted=True),
        event("head_result", 90, lease=LEASE, head=1, begin_at=80 * MS, returned=True),
    ]
    return core, hq


def summarize(core, hq):
    return report.summarize(core, hq, lease=LEASE, start_ns=1, end_ns=200 * MS)


class QueueReportTest(unittest.TestCase):
    def test_strict_queue_and_head_timeline(self):
        core, hq = fixture()
        result = summarize(core, hq)
        self.assertEqual(result["handoff_enqueue_pairs"], 1)
        self.assertEqual(result["handoff_enqueue_above_50ms"], 1)
        self.assertEqual(result["request_witness_counts"], {
            "copy_ready_before_next_submit": 1, "copy_ready_requests_over_50ms": 1})
        self.assertEqual(result["distinct_copy_ready_heads"], 1)
        self.assertEqual({name: value["p99"] for name, value in result["stages_ms"].items()},
                         dict(handoff_to_enqueue=101, handoff_to_recv=10, recv_to_put_begin=10, put_call=5,
                              put_return_to_get=66, get_to_enqueue=10, next_submit_to_head_result_enter=20,
                              head_result_call=10))

    def test_get_inside_put_bracket_never_proves_residency(self):
        core, hq = fixture()
        core[1]["at"] = 105 * MS
        result = summarize(core, hq)
        self.assertEqual(result["paths"], {"get_inside_put_bracket": 1})
        self.assertEqual(result["stages_ms"]["handoff_to_enqueue"]["p99"], 101)
        self.assertIsNone(result["stages_ms"]["put_return_to_get"]["p99"])
        self.assertEqual(result["distinct_copy_ready_heads"], 0)

    def test_no_positive_witness_on_unknown_not_ready_or_canceled(self):
        for field, options, expected in (
            (3, {"copy_ready": False}, "copy_not_ready_at_probe"),
            (3, {"copy_ready": None}, "readiness_unknown"),
            (3, {"copy_ready": None, "future_done": True}, "future_done_without_copy_witness"),
            (3, {"pending_first": False}, "no_pending_first_token"),
            (4, {"returned": False}, "head_result_failed_or_canceled"),
            (3, {"probe_at": 34 * MS}, "no_ordered_head_pair"),
            (3, {"submitted": False}, "no_ordered_head_pair"),
        ):
            with self.subTest(expected=expected):
                core, hq = fixture()
                core[field].update(options)
                result = summarize(core, hq)
                self.assertEqual(result["request_witness_counts"], {expected: 1})
                self.assertEqual(result["distinct_copy_ready_heads"], 0)

    def test_rejects_ambiguous_external_unbound_and_other_lease_rows(self):
        core, hq = fixture()
        hq.append(event("engine_handoff", 12, pid=101, internal="f" * 64, external=EXTERNAL))
        self.assertEqual(summarize(core, hq)["paths"]["ambiguous_external_handoff"], 1)
        core, hq = fixture()
        core[3]["lease"] = "f" * 32
        result = summarize(core, hq)
        self.assertEqual(result["request_witness_counts"], {"no_ordered_head_pair": 1})
        self.assertEqual(result["integrity"]["other_lease_rows"], 1)
        core, hq = fixture()
        core[0]["boot"] = "f" * 64
        result = summarize(core, hq)
        self.assertEqual(result["integrity"]["common_clock_unavailable"], 1)
        self.assertEqual(result["handoff_enqueue_pairs"], 0)

    def test_rejects_duplicate_head_and_keeps_handoff_when_core_is_off(self):
        core, hq = fixture()
        duplicated = summarize([*core, core[4]], hq)
        self.assertEqual(duplicated["integrity"]["missing_or_duplicate_head_edge"], 1)
        self.assertEqual(duplicated["distinct_copy_ready_heads"], 0)
        off = summarize([], hq)
        self.assertEqual(off["core_capture_coverage"], "not_observed")
        self.assertEqual(off["handoff_enqueue_pairs"], 1)
        self.assertEqual(off["paths"], {"missing_or_duplicate_intake_edge": 1})
        self.assertEqual(off["distinct_copy_ready_heads"], 0)

    def test_capture_limit_preserves_observations_and_marks_incomplete(self):
        core, hq = fixture()
        core.append(event("capture_limit", 142, lease=LEASE))
        result = summarize(core, hq)
        self.assertEqual(result["core_capture_coverage"], "incomplete")
        self.assertEqual(result["capture_limit_rows"], 1)
        self.assertEqual(result["distinct_copy_ready_heads"], 1)
        hq[0]["process"] = "other"
        self.assertEqual(summarize(core, hq)["handoff_enqueue_pairs"], 0)

    def test_report_marks_invalid_and_truncated_lines_in_gzip(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "h-q.jsonl.gz"
            with gzip.open(path, "wb") as f:
                f.write(b'{}\n{"bad":\n{"tail":')
            self.assertEqual(report.read_rows(path), ([{}], {"invalid_lines": 1, "truncated_lines": 1}))

    def test_cli_reads_multiple_core_files_or_handoff_only(self):
        core, hq = fixture()
        with tempfile.TemporaryDirectory() as temp:
            paths = [Path(temp) / f"{n}.jsonl" for n in range(3)]
            for path, rows in zip(paths, (core[:3], core[3:], hq), strict=True):
                path.write_text("".join(json.dumps(row) + "\n" for row in rows), encoding="utf-8")
            for selected, ready in ((paths, 1), (paths[-1:], 0)):
                args = ["queue_report.py", *map(str, selected), "--lease", LEASE, "--start-ns", "1",
                        "--end-ns", str(200 * MS)]
                out = io.StringIO()
                with patch.object(sys, "argv", args), redirect_stdout(out):
                    report.main()
                result = json.loads(out.getvalue())
                self.assertEqual(result["handoff_enqueue_pairs"], 1)
                self.assertEqual(result["distinct_copy_ready_heads"], ready)
                self.assertNotIn(INTERNAL, out.getvalue())


if __name__ == "__main__":
    unittest.main()
