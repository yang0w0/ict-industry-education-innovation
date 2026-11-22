from copy import deepcopy
import hashlib
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from accept import Evidence, INPUT, INPUT_HASHES, PROTOCOLS
import resident_c64_stages as stages


class ResidentC64StageTests(unittest.TestCase):
    def setUp(self):
        work = TemporaryDirectory()
        self.addCleanup(work.cleanup)
        self.root = Path(work.name)
        self.base = "C64-fixture-r1"
        self.arm = self.base + "-G"
        self.stage_path = f"{self.arm}/{stages.STAGES_FILE}"
        self.sha = "a" * 64
        self.exporter_sha = stages._hash(Path(stages.__file__))
        self.catalog = {}
        manifest = dict(gateway_sha256=self.sha, input_sha256=INPUT, role="G", concurrency=64, issue_seconds=60)
        for name in stages.COMMON_SOURCES:
            self.write(f"{self.arm}/{name}", manifest if name == "manifest.json" else {"fixture": name})
        self.sources = {name: self.catalog[f"{self.arm}/{name}"] for name in stages.COMMON_SOURCES}
        self.gateway = dict(audited_source_sha256=self.sources["requests-audited.jsonl"], origin_session_ids=[5, 17])
        handoff = dict(status="observed", samples=[[5, 50_000_000], [17, 50_000_000]], expected=2,
                       coverage=dict(native_scope=True, clock=True, issue_path=True, origin_census=True),
                       capture_sha256="b" * 64, archive_sha256="c" * 64, first_mono_ns=100, last_mono_ns=200)
        http = dict(status="observed", samples=dict(lookup=[[44, 49_999_999, "completed", 2_000_000],
                                                            [45, 49_999_999, "deadline", None]],
                                                    background=[[6, 200, "canceled", None]]),
                    expected=3, before=dict(lookup=43, background=5), after=dict(lookup=45, background=6),
                    coverage=dict(ledger=True, process=True), gateway_pid=42, process_start_time_seconds="123.5",
                    gateway_log_sha256="d" * 64, cut_files_sha256={name: "e" * 64 for name in stages.CUT_FILES},
                    gateway_config_sha256="f" * 64, reranker_authority=stages.RERANK_ENDPOINT,
                    native_bindings=self.sources)
        self.stage = dict(schema="routecache.resident-c64.stages.v1", arm=self.arm, gateway_sha256=self.sha,
                          input_sha256=INPUT, exporter_sha256=self.exporter_sha, sources=self.sources,
                          handoff=handoff, http=http)

    def write(self, name, value):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        data = json.dumps(value).encode("utf-8")
        path.write_bytes(data)
        self.catalog[name] = hashlib.sha256(data).hexdigest()

    def store(self):
        (self.root / "transfer.json").write_text(json.dumps(self.catalog), encoding="utf-8")
        return Evidence(self.root)

    def stage_result(self):
        self.write(self.stage_path, self.stage)
        store = self.store()
        for name in stages.COMMON_SOURCES:
            store.read(f"{self.arm}/{name}", dict)
        self.last_store = store
        return stages.audit_stages(store, self.base, self.sha, self.gateway)

    def test_full_population_passes_and_keeps_queue_and_terminal_status(self):
        checks, result = self.stage_result()
        self.assertTrue(all(checks.values()))
        self.assertEqual(result["handoff_to_enqueue_ms"]["p99_ms"], 50)
        http = result["rerank_http_ms"]
        self.assertEqual(http["n"], 3)
        self.assertEqual(http["queue_to_submit_ms"], dict(n=1, expected=3, missing=2, mean_ms=2, p99_ms=2))
        self.assertEqual(http["terminal_status"], dict(completed=1, deadline=1, canceled=1))

    def test_exact_limit_only_passes_inclusive_handoff(self):
        for sample in self.stage["http"]["samples"]["lookup"]:
            sample[1] = 50_000_000
        checks, result = self.stage_result()
        self.assertTrue(checks["handoff_to_enqueue_p99_le_50ms"])
        self.assertFalse(checks["full_rerank_http_p99_lt_50ms"])
        self.assertEqual(result["rerank_http_ms"]["p99_ms"], 50)
        self.assertTrue(result["rerank_http_ms"]["complete"])
        self.assertEqual(result["rerank_http_ms"]["over_threshold"], 2)
        self.assertEqual(self.last_store.missing, [])

    def test_wrong_origin_and_duplicate_ordinal_are_missing_coverage(self):
        self.stage["handoff"]["samples"] = [[5, 1], [18, 1]]
        self.stage["http"]["samples"]["lookup"][1][0] = 44
        checks, result = self.stage_result()
        self.assertFalse(any(checks.values()))
        self.assertIsNone(result["handoff_to_enqueue_ms"]["passed"])
        self.assertIsNone(result["rerank_http_ms"]["passed"])
        self.assertEqual(result["handoff_to_enqueue_ms"]["missing"], 1)
        self.assertEqual(result["rerank_http_ms"]["missing"], 2)
        self.assertEqual(len(self.last_store.missing), 2)

    def test_stale_audited_source_cannot_be_attached_to_another_window(self):
        self.gateway["audited_source_sha256"] = "9" * 64
        checks, result = self.stage_result()
        self.assertFalse(result["bound"])
        self.assertFalse(any(checks.values()))
        self.assertEqual(len(self.last_store.invalid), 1)

    def test_alternate_reranker_endpoint_is_outside_resident_scope(self):
        self.stage["http"]["reranker_authority"] = "127.0.0.1:18193"
        checks, result = self.stage_result()
        self.assertFalse(checks["full_rerank_http_p99_lt_50ms"])
        self.assertTrue(checks["handoff_to_enqueue_p99_le_50ms"])
        self.assertIsNone(result["rerank_http_ms"]["passed"])

    def test_exports_original_cut_ledger_without_filling_from_neighboring_attempts(self):
        runner = Path(__file__).resolve().parents[1] / "runner"
        with patch.object(sys, "path", [str(runner), *sys.path]):
            from test_rerank_http_timing_report import PID, START_NS, WINDOW_NS, attempt, cut

            case = self.root / self.arm
            self.write(f"{self.arm}/manifest.json", dict(role="G", gateway_sha256=self.sha,
                                                           start_unix=WINDOW_NS // 10**9))
            self.write(f"{self.arm}/native-result.json", dict(returncode=0, error=None, cleanup_alive=[]))
            self.write(f"{self.arm}/analysis.json", dict(native_summary=dict(is_complete=True, was_cancelled=False),
                                                            counts=dict(requests=1, native_raw_records=1,
                                                                        native_metric_records=1)))
            config = case / "gateway.yaml"
            config.write_text("cache: {l3: {reranker: {endpoint: 'http://127.0.0.1:18192/rerank'}}}", encoding="utf-8")
            cut(case, "before", 7, 4)
            cut(case, "after", 8, 4)
            marker = dict(msg="rerank_http_timing_start", version=1, pid=PID,
                          process_start_time_seconds=START_NS // 10**9)
            attempts = [marker, attempt(7, elapsed=200_000_000), attempt(8), attempt(9, elapsed=200_000_000)]
            (case / "gateway.log").write_text("".join(json.dumps(row) + "\n" for row in attempts), encoding="utf-8")
            witness = dict(pid=PID, timing_env_enabled=True, process_start_time_seconds=str(START_NS // 10**9),
                           gateway_config_sha256=stages._hash(config))
            exported = stages._export_http(case, self.sha, witness)
        self.assertTrue(all(exported["coverage"].values()))
        self.assertEqual(exported["samples"], dict(lookup=[[8, 40_000_000, "completed", 2_000_000]], background=[]))
        self.assertEqual(set(exported["cut_files_sha256"]), stages.CUT_FILES)
        evaluated = stages._audit_http(exported, exported["native_bindings"], True)
        self.assertTrue(evaluated["passed"])

    def first_pass(self, windows):
        self.write(stages.FIRST_PASS_FILE, dict(schema="routecache.resident-c64.first-pass.v1", gateway_sha256=self.sha,
                                                exporter_sha256=self.exporter_sha, windows=windows))
        return stages.audit_first_pass(self.store(), self.sha)

    def first_pass_window(self):
        return dict(arm="separate-full-window", namespace="isolated-1", candidate_sha256=self.sha,
                    workload_sha256=INPUT_HASHES, seed_protocol=PROTOCOLS["historical"],
                    residents_sha256="5" * 64, normalized_config_sha256="4" * 64, policy_sha256=None,
                    start_ns=100, end_ns=199, requests=20000, semantic_requests=10000, correct_l3=3950, seed_correct=64,
                    points_after_prime=64, new_reused=0, failed=0, truncated=0, metering_errors=0, l3_lookup_missing=0,
                    l3_hit_ms=dict(n=3950, p50=40, p99=60), l3_nonhit_ms=dict(n=6050, p50=50, p99=80),
                    sources={name: "7" * 64 for name in stages.FIRST_PASS_SOURCES},
                    checks={key: True for key in stages.FIRST_PASS_CHECKS})

    def test_first_pass_scope_and_stability_are_reported_separately(self):
        first = self.first_pass_window()
        second = deepcopy(first)
        second.update(arm="second-full-window", namespace="isolated-2", start_ns=201, end_ns=300, correct_l3=4020,
                      l3_hit_ms=dict(n=4020, p50=40, p99=60), l3_nonhit_ms=dict(n=5980, p50=50, p99=80))
        second["sources"]["requests-audited.jsonl"] = "8" * 64
        result = self.first_pass([first, second])
        self.assertTrue(result["comparable_repeated_windows"])
        self.assertEqual(result["correct_l3_range"], [3950, 4020])
        self.assertEqual([row["observed_existing_4000_target"] for row in result["windows"]], [False, True])
        second["start_ns"] = 150
        self.assertFalse(self.first_pass([first, second])["comparable_repeated_windows"])

    def test_diagnostic_first_pass_quality_gap_and_optional_missing_scope(self):
        row = self.first_pass_window()
        row["truncated"] = 1
        self.assertEqual(self.first_pass([row])["verified_windows"], 0)
        (self.root / stages.FIRST_PASS_FILE).unlink()
        store = self.store()
        result = stages.audit_first_pass(store, self.sha)
        self.assertEqual(result["status"], "missing_or_unbound")
        self.assertEqual(store.missing, [])
        self.assertEqual(result["missing"], [stages.FIRST_PASS_FILE])


if __name__ == "__main__":
    unittest.main()
