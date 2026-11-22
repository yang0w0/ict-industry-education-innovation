import copy
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest


sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "runner"))

from batch_probe import GROUPS, compare_probes, run_probes, task_witnesses


class FakeReranker:
    def __init__(self, log, *, truncate_above=None):
        self.log = log
        self.log.touch()
        self.next_task = 1
        self.truncate_above = truncate_above

    def drain(self):
        pass

    def request(self, address, payload, timeout):
        if address.endswith("/tokenize"):
            return 200, json.dumps(dict(tokens=[len(word) for word in payload["content"].split()])).encode()
        lengths = [len(payload["query"].split()) + len(doc.split()) + 4 for doc in payload["documents"]]
        with self.log.open("ab") as log:
            for length in lengths:
                task, self.next_task = self.next_task, self.next_task + 1
                prefix = f"slot update_slots: id 12 | task {task} | "
                truncated = self.truncate_above is not None and length > self.truncate_above
                finished = self.truncate_above if truncated else length
                log.write((prefix + f"new prompt, n_ctx_slot = 512, n_keep = 0, task.n_tokens = {length}\n"
                           + prefix + f"prompt done, n_tokens = {finished}, batch.n_tokens = {finished}\n"
                           + prefix + f"stop processing: n_tokens = {finished}, truncated = {int(truncated)}\n").encode())
        if "texts" in payload:
            return 200, json.dumps([dict(index=i, score=32 - i) for i in range(len(lengths))]).encode()
        return 200, json.dumps(dict(usage=dict(prompt_tokens=sum(lengths), total_tokens=sum(lengths)),
                                    results=[dict(index=i, relevance_score=32 - i)
                                             for i in range(len(lengths))])).encode()


class ProbeTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(TemporaryDirectory()))
        self.payloads = [dict(model="fixture", query=f"warm query {i}", documents=["a", "b"], texts=["a", "b"])
                         for i in range(8)]

    def run_probes(self, name, **kwargs):
        server = FakeReranker(self.root / name, **kwargs)
        return run_probes(server, server, "http://127.0.0.1:18193/rerank", self.payloads, lambda: None)

    def test_probe_scores_full_prompts_and_short_straddle(self):
        baseline, candidate = self.run_probes("a"), self.run_probes("b")
        self.assertTrue(compare_probes(baseline, candidate)["passed"])
        groups = {group["name"]: group for group in baseline["length_groups"]}
        self.assertEqual([group["formatted_tokens"] for group in groups.values()], [sorted(tokens) for _, tokens in GROUPS])
        self.assertEqual(groups["short_straddle"]["total_prompt_tokens"], 604)
        self.assertGreater(groups["slot_limit"]["raw_document_tokens"][0], 384)
        self.assertEqual(groups["slot_limit"]["tasks"][0]["processed_tokens"], 512)

    def test_probe_rejects_native_truncation_and_score_or_order_drift(self):
        baseline = self.run_probes("a")
        truncated = self.run_probes("b", truncate_above=384)
        self.assertIn("Prompt was truncated", truncated["error"])
        self.assertFalse(compare_probes(baseline, truncated)["passed"])
        altered = copy.deepcopy(baseline)
        altered["length_groups"][-1]["scores"]["by_index"][0] += 0.001
        self.assertFalse(compare_probes(baseline, altered)["passed"])
        reordered = copy.deepcopy(baseline)
        reordered["warm"][0]["scores"]["wire_order"].reverse()
        self.assertFalse(compare_probes(baseline, reordered)["passed"])

    def test_probe_requires_exact_matched_task_lifecycle(self):
        started = b"slot update_slots: id 12 | task 5 | new prompt, n_ctx_slot = 512, n_keep = 0, task.n_tokens = 400\n"
        finished = b"slot update_slots: id 12 | task 8 | prompt done, n_tokens = 400, batch.n_tokens = 400\n"
        terminal = b"slot      release: id 12 | task 5 | stop processing: n_tokens = 400, truncated = 0\n"
        with self.assertRaisesRegex(ValueError, "Incomplete prompt lifecycle"):
            task_witnesses(started + finished + terminal)


if __name__ == "__main__":
    unittest.main()
