import json
from pathlib import Path
import tempfile
import unittest

import resident_reranker_position_trial as trial
import reranker_position_evidence as evidence


class PlacementEvidenceTest(unittest.TestCase):
    def test_score_identity_requires_order_and_complete_finite_logits(self):
        payload = dict(documents=["one", "two"])

        def reply(order, offset=0):
            return 200, json.dumps(dict(results=[dict(index=i, relevance_score=-i + offset) for i in order]))

        urls = {"A": "one", "B": "two"}
        self.assertTrue(evidence.check_scores(lambda *a, **kw: reply([0, 1]), urls, [payload])["pass_"])
        bare = json.dumps([dict(index=0, score=0), dict(index=1, score=-1)])
        self.assertTrue(evidence.check_scores(lambda *a, **kw: (200, bare), urls, [payload])["pass_"])
        self.assertEqual(evidence.scores(bare, 2), evidence.scores(reply([0, 1])[1], 2))
        self.assertFalse(evidence.check_scores(lambda url, *a, **kw: reply([0, 1] if url == "one" else [1, 0]),
                                               urls, [payload])["pass_"])
        self.assertFalse(evidence.check_scores(lambda url, *a, **kw: reply([0, 1], 0 if url == "one" else .001),
                                               urls, [payload])["pass_"])
        with self.assertRaises(ValueError):
            evidence.scores(reply([0, 0])[1], 2)
        with self.assertRaises(ValueError):
            evidence.scores(reply([0, 1], float("nan"))[1], 2)

    def test_caller_includes_deadlines_and_keeps_handoff_separate(self):
        rows = [dict(session_number=i, group="origin", quality=dict(ok=True), stages_ms={}) for i in range(2)]

        def caller(ms, status="completed"):
            return dict(rerank=dict(caller_ns=ms * 10**6, status=status), caller_declared=True,
                        observation_missing=False, observed_semantic=True, timeout=status == "deadline", fail_open=False)

        a = {0: caller(5), 1: caller(60, "deadline")}
        b = {0: caller(10), 1: caller(20)}
        stats = trial._rank_stats(rows, a)
        self.assertEqual(stats["caller_deadlines"], 1)
        self.assertFalse(stats["caller_p99_lt_50ms"]["passed"])
        self.assertTrue(trial._rank_stats(rows, b)["caller_p99_lt_50ms"]["passed"])
        self.assertIsNone(trial._rank_stats(rows, {0: caller(10)})["caller_p99_lt_50ms"]["passed"])
        self.assertFalse(trial._threshold(dict(p99=50, missing=0), 50, inclusive=False)["passed"])
        self.assertTrue(trial._threshold(dict(p99=50, missing=0), 50, inclusive=True)["passed"])
        paired = trial._common_callers(a, b, {0, 1, 2})
        self.assertEqual((paired["common_input_sessions"], paired["common_caller_sessions"], paired["A_deadlines"]), (3, 2, 1))
        self.assertEqual(paired["phases_ms"]["work"]["B"]["missing"], 2)

    def test_native_counters_and_device_samples_have_distinct_coverage(self):
        with tempfile.TemporaryDirectory() as tmp:
            case = Path(tmp)
            (case / "prometheus").mkdir()
            (case / "requests-audited.jsonl").write_text('{"start_ns":1000000000,"end_ns":3200000000}\n')
            gpu = {"index": "0", "utilization.gpu": "43", "memory.free": "4096"}
            samples = [dict(unix=x, monotonic=y, gpus=[gpu], sampling_errors=[]) for x, y in ((1.1, 2), (.7, 1), (3, 3.9))]
            (case / "resources.jsonl").write_text("\n".join(map(json.dumps, samples)))
            for name, deferred, seconds in (("before-reranker", 0, 8), ("after-reranker", 0, 11),
                                            ("before-reranker-gpu0", 0, 2), ("after-reranker-gpu0", 1, 4)):
                (case / "prometheus" / (name + ".prom")).write_text(
                    f"llamacpp:requests_processing 0\nllamacpp:requests_deferred {deferred}\nllamacpp:prompt_seconds_total {seconds}\n")
            result = evidence.resource_report(case)
        self.assertEqual(result["resource_samples"], 2)
        self.assertEqual(result["gpu_samples"]["0"]["utilization.gpu"]["mean"], 43)
        self.assertEqual(result["service_native_counters"]["18192"]["counter_deltas"], {"prompt_seconds_total": 3})
        self.assertFalse(result["service_native_counters"]["18193"]["drained_boundary"])
        self.assertFalse(result["reranker_gpu_kernel_ms"]["observed"])

    def test_native_batch_config_and_two_endpoint_monitor(self):
        class Monitor:
            def __init__(self, folder, gateway):
                self.sources = {"reranker": "http://127.0.0.1:18192/metrics"}

        with tempfile.TemporaryDirectory() as tmp:
            log = Path(tmp) / "llama.log"
            log.write_text("llama_context: n_batch = 512\nllama_context: n_ubatch = 512\n")
            self.assertEqual(evidence.startup(log)["n_ubatch"], 512)
            with log.open("a") as stream:
                stream.write("llama_context: n_ubatch = 1024\n")
            with self.assertRaises(ValueError):
                evidence.startup(log)
        self.assertEqual(len(evidence.monitor_class(Monitor)(None, True).sources), 2)


if __name__ == "__main__":
    unittest.main()
