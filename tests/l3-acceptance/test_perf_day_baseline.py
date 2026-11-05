"""Pure native-direct mapping/CLI fixtures; no HTTP, services or temp files."""
import copy
import hashlib
import json
from pathlib import Path
import unittest
from unittest import mock

import perf_day_baseline as B


TARGETS = ["http://127.0.0.1:" + str(49010 + i) for i in range(4)]


def trace():
    return [{"i": i, "at_ms": ordinal * 100, "warmup": ordinal < 2, "prompt": "question " + str(i),
             "kind": "new" if ordinal % 2 else "repeat", "max_tokens": 512,
             "original_trace_i": 100 + i, "expected_answer_id": "ans-" + str(i)}
            for ordinal, i in enumerate((10, 5, 17, 4))]


def command():
    return ["loadgen", "-trace", "/owned/trace.jsonl", "-control-stdin", "-model", "test-model",
            "-concurrency", "128", "-max-tokens", "512", "-stream=true", "-url", "http://127.0.0.1:49000",
            "-drain", "30s", "-request-timeout", "15s"]


class BaselineTests(unittest.TestCase):
    def test_sparse_unsorted_global_ids_and_separate_warmup_phase(self):
        rows = trace()
        before = copy.deepcopy(rows)
        result = B.static_rr_mapping(rows, TARGETS, direct_phase=1, warmup_phase=2, request_cap=4)
        self.assertEqual([r["target_index"] for r in result["mappings"]], [3, 2, 1, 0])
        self.assertEqual([r["global_i"] for r in result["mappings"]], [10, 5, 17, 4])
        self.assertEqual([r["local_i"] for r in result["mappings"]], [10, 5, 17, 4])
        self.assertEqual([r["original_i"] for r in result["mappings"]], [110, 105, 117, 104])
        self.assertEqual(rows, before)

    def test_global_i_not_file_ordinal_drives_selection(self):
        result = B.static_rr_mapping(trace(), TARGETS, request_cap=4)
        self.assertEqual([x["target_index"] for x in result["mappings"]], [1, 0, 0, 3])
        self.assertEqual(result["trace"]["warmup_ids"], [10, 5])
        self.assertEqual(result["trace"]["measured_ids"], [17, 4])

    def test_counts_and_50_percent_mix_are_exposed_not_rebalanced(self):
        result = B.static_rr_mapping(trace(), TARGETS, request_cap=4)
        self.assertEqual(sum(sum(v for k, v in x["counts"].items() if k.endswith(".count")) for x in result["allocation"]), 4)
        self.assertEqual(result["allocation"][1]["counts"]["warmup.kind.repeat"], 1)

    def test_cap_duplicate_bad_id_time_and_warmup_rejected(self):
        mutations = [lambda x: x[0].update(i=0), lambda x: x[0].update(i=True), lambda x: x[1].update(i=10),
                     lambda x: x[0].update(at_ms=-1), lambda x: x[2].update(at_ms=1),
                     lambda x: x[0].update(at_ms=float("nan")), lambda x: x[0].update(warmup="false")]
        for mutate in mutations:
            rows = trace()
            mutate(rows)
            with self.subTest(mutation=mutate), self.assertRaises(B.BaselineError):
                B.validate_trace(rows, request_cap=4)
        with self.assertRaises(B.BaselineError):
            B.validate_trace(trace(), request_cap=3)

    def test_trace_raw_hash_and_semantic_hash_are_separate(self):
        raw = b"\n".join(json.dumps(x).encode() for x in trace()) + b"\n"
        with mock.patch.object(Path, "read_bytes", return_value=raw):
            rows, receipt = B.load_trace("fixture", hashlib.sha256(raw).hexdigest(), request_cap=4)
            self.assertEqual(rows, trace())
            self.assertNotEqual(receipt["file_sha256"], receipt["records_sha256"])
            with self.assertRaises(B.BaselineError):
                B.load_trace("fixture", "wrong", request_cap=4)

    def test_phase_bounds_and_target_ownership(self):
        for targets, phase in ((TARGETS, 4), (TARGETS, -1), (TARGETS, True), (TARGETS + TARGETS[:1], 0),
                               (["http://example.com:80"], 0), (["http://127.0.0.1:49010/proxy"], 0)):
            with self.subTest(targets=targets, phase=phase), self.assertRaises(B.BaselineError):
                B.static_rr_mapping(trace(), targets, direct_phase=phase, request_cap=4)

    def test_single_mock_calibration_uses_same_mapping(self):
        result = B.static_rr_mapping(trace(), TARGETS[:1], request_cap=4)
        self.assertEqual([r["target_index"] for r in result["mappings"]], [0, 0, 0, 0])

    def test_D_uses_native_targets_and_first_target_fallback_no_proxy(self):
        original = command()
        output = B.apply_transport(original, arm="D", direct_targets=TARGETS, direct_phase=2, warmup_phase=1)
        self.assertEqual(output[output.index("-url") + 1], TARGETS[0])
        self.assertEqual(output[output.index("-direct-targets") + 1], ",".join(TARGETS))
        self.assertEqual(output[output.index("-direct-phase") + 1], "2")
        self.assertEqual(output[output.index("-direct-warmup-phase") + 1], "1")
        self.assertEqual(original, command())

    def test_G_O_share_every_nontransport_argument_and_trace(self):
        original = command() + ["-direct-targets=" + ",".join(TARGETS), "-direct-phase=2", "-direct-warmup-phase=1"]
        for arm in ("G", "O"):
            output = B.apply_transport(original, arm=arm, direct_targets=TARGETS, gateway_url="http://127.0.0.1:49030")
            self.assertNotIn("-direct-targets", " ".join(output))
            self.assertEqual(output[output.index("-url") + 1], "http://127.0.0.1:49030")
            for name in ("-trace", "-model", "-concurrency", "-max-tokens", "-drain", "-request-timeout"):
                self.assertEqual(output[output.index(name) + 1], original[original.index(name) + 1])
            self.assertIn("-stream=true", output)

    def test_missing_control_model_trace_or_ambiguous_url_rejected(self):
        for option in ("-control-stdin", "-model", "-trace"):
            args = command()
            index = args.index(option)
            del args[index:index + (1 if option == "-control-stdin" else 2)]
            with self.subTest(option=option), self.assertRaises(B.BaselineError):
                B.apply_transport(args, arm="D", direct_targets=TARGETS)
        with self.assertRaises(B.BaselineError):
            B.apply_transport(command() + ["-url=http://127.0.0.1:49001"], arm="D", direct_targets=TARGETS)
        with self.assertRaises(B.BaselineError):
            B.apply_transport(command(), arm="G", direct_targets=TARGETS, gateway_url=TARGETS[0])


if __name__ == "__main__":
    unittest.main()
