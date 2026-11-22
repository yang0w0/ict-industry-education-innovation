import contextlib
import io
import json
from pathlib import Path
import sys
import unittest
from unittest.mock import patch
from uuid import uuid4

from reranker_slots import aggregate, remote_source


NS = 1_000_000_000
LAUNCH = "slot launch_slot_: id {slot} | task {task} | processing task\n"
PROMPT = "slot update_slots: id {slot} | task {task} | new prompt, n_ctx_slot = 512, n_tokens = {tokens}\n"
DONE = "slot update_slots: id {slot} | task {task} | prompt done, n_tokens = {tokens}, batch.n_tokens = 90\n"
RELEASE = "slot release: id {slot} | task {task} | stop processing: n_tokens = {tokens}\n"
HTTP = "srv  log_server_r: request: POST /rerank 127.0.0.1 200\n"


def task(slot, task_id, tokens):
    return [line.format(slot=slot, task=task_id, tokens=tokens)
            for line in (LAUNCH, PROMPT, DONE, RELEASE)]


class RerankerSlots(unittest.TestCase):
    def setUp(self):
        directory = Path(__file__).resolve().parent / (".test-reranker-slots-" + uuid4().hex)
        directory.mkdir()
        self.addCleanup(directory.rmdir)
        self.window = directory / "window-G"
        self.window.mkdir()
        self.addCleanup(self.window.rmdir)
        self.native = self.window / "requests-audited.jsonl"
        self.addCleanup(self.native.unlink, missing_ok=True)
        self.native.write_text(json.dumps({"start_ns": NS, "end_ns": 3 * NS,
                                           "request_id": "PRIVATE_REQUEST"}) + "\n", encoding="utf-8")
        self.log = directory / "reranker.log"
        self.addCleanup(self.log.unlink, missing_ok=True)

    def fixture(self, chunks, ticks):
        self.log.write_bytes("".join(chunks).encode())
        inode = self.log.stat().st_ino
        offset = 0
        samples = []
        for chunk, tick in zip(chunks, ticks, strict=True):
            offset += len(chunk.encode())
            samples.append([tick, tick + 10_000_000, inode, offset])
        return samples

    @staticmethod
    def rows(*batches):
        return [{"observations": batch, "stage": "WINDOW"} for batch in batches]

    def test_payload_counts_overlap_and_same_bracket(self):
        a = task(15, 918278, 28)
        b = task(0, 918279, 35)
        samples = self.fixture(["", a[0] + a[1], "".join(b) + a[2] + a[3] + HTTP],
                               [NS, 1_500_000_000, 2_500_000_000])
        rows = self.rows(samples[:2], samples[2:])
        rows[-1]["stage"] = "COMPLETE"
        output = io.StringIO()
        with patch.object(sys, "argv", ["-", str(self.window)]), contextlib.redirect_stdout(output):
            exec(compile(remote_source(rows), "<remote>", "exec"), {})
        result = json.loads(output.getvalue())
        self.assertEqual(result["status"], "PASS")
        self.assertEqual(result["covered_seconds"], 1.49)
        self.assertEqual(result["boundary_loss_upper_seconds"], .51)
        self.assertEqual(result["file_visibility_error_upper_seconds"], 1.01)
        self.assertEqual(result["inter_batch_intervals_seconds"]["n"], 1)
        counts = result["counts"]
        self.assertEqual(counts["peak_active_slots"], 2)
        self.assertEqual(counts["peak_active_prompt_tokens_known"], 63)
        self.assertEqual(counts["http_rerank_completions"], 1)
        self.assertEqual(counts["prompt_done_logged_batch_n_tokens"]["median"], 90)
        self.assertEqual(counts["complete_task_n_tokens_histogram"], {"28": 1, "35": 1})
        durations = counts["complete_task_file_visibility_duration_ms"]
        self.assertEqual(durations["lower"]["max"], 0)
        self.assertEqual(durations["upper"]["max"], 1510)
        self.assertEqual(durations["same_observation_bracket"], 1)
        for private in ("PRIVATE_REQUEST", "918278", "918279", "127.0.0.1"):
            self.assertNotIn(private, output.getvalue())

    def test_boundary_carry_and_partial_lines(self):
        a = task(1, 101, 28)
        b = task(2, 102, 35)
        prompt_split = len(a[1]) // 2
        samples = self.fixture(
            [a[0] + a[1][:prompt_split], a[1][prompt_split:] + b[0] + a[2] + a[3] + HTTP[:7],
             HTTP[7:] + b[1] + b[2] + b[3]],
            [NS, 2 * NS, 3 * NS])
        result = aggregate(self.window, self.rows(samples))
        self.assertEqual(result["status"], "PASS")
        counts = result["counts"]
        self.assertEqual(counts["left_partial_line_bytes_skipped"], len(a[1]) - prompt_split)
        self.assertEqual(counts["right_partial_line_bytes_skipped"], 7)
        self.assertEqual(counts["http_rerank_completions"], 0)
        self.assertEqual(counts["peak_active_slots"], 2)
        self.assertEqual(counts["peak_active_prompt_tokens_known"], 28)
        self.assertEqual(counts["peak_active_tasks_with_unknown_tokens"], 1)
        self.assertEqual(counts["tasks"], {"active_at_left": 1, "launched": 1, "released": 1,
                                          "complete": 0, "active_at_right": 1,
                                          "left_boundary_released": 1, "right_boundary_launched": 1,
                                          "spanning_both": 0})

    def test_empty_window_and_missing_samples_are_distinct_from_zero_events(self):
        self.native.write_text("", encoding="utf-8")
        self.assertEqual(aggregate(self.window, [])["reason"], "empty_native_window")
        self.native.write_text(json.dumps({"start_ns": NS, "end_ns": 3 * NS}) + "\n",
                               encoding="utf-8")
        missing = aggregate(self.window, self.rows([]))
        self.assertEqual(missing["status"], "NO_COVERAGE")
        self.assertIsNone(missing["counts"])
        samples = self.fixture(["", ""], [NS, 2 * NS])
        result = aggregate(self.window, self.rows(samples))
        self.assertEqual(result["status"], "PASS")
        self.assertEqual(result["counts"]["peak_active_slots"], 0)

    def test_corrupt_lifecycle_and_samples_fail(self):
        for lines, reason in (
            (task(16, 101, 28), "slot_outside_16"),
            (task(1, 101, 28)[1:], "unpaired_slot_task_event"),
            (task(1, 101, 28)[:2] + task(1, 101, 28)[3:], "release_without_prompt_done"),
        ):
            with self.subTest(reason=reason):
                samples = self.fixture(["", "".join(lines)], [NS, 2 * NS])
                self.assertEqual(aggregate(self.window, self.rows(samples))["reason"], reason)
        samples[1][2] += 1
        result = aggregate(self.window, self.rows(samples))
        self.assertEqual(result["status"], "FAIL")
        self.assertFalse(result["inode_consistent"])
        samples[0][2] += 1
        result = aggregate(self.window, self.rows(samples))
        self.assertFalse(result["log_inode_matches"])
        samples[1][3] = 0
        samples[0][3] = 1
        result = aggregate(self.window, self.rows(samples))
        self.assertFalse(result["offsets_nondecreasing"])


if __name__ == "__main__":
    unittest.main()
