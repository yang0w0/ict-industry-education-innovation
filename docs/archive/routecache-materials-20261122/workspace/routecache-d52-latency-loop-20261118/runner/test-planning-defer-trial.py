from contextlib import contextmanager
import json
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

import planning_defer_trial as trial


def cut(case, name, lookup, background, *, start="1.7e+09", flights=0):
    diag, prom = case / "diagnostics", case / "prometheus"
    diag.mkdir(exist_ok=True)
    prom.mkdir(exist_ok=True)
    payload = {"semantic_l3": {"rpc": {"lookup": {"rerank": lookup}, "background": {"rerank": background}},
               "stage": {"speculation_started": lookup + 7},
               "computation_memo": {"rerank": {"flights": flights, "waiters": 0}}}}
    paths = {"cache": diag / f"{name}-cache.json", "gateway": prom / f"{name}-gateway.prom"}
    paths["cache"].write_text(json.dumps(payload), encoding="utf-8")
    paths["gateway"].write_text(f"process_start_time_seconds {start}\n", encoding="utf-8")
    status = [dict(name=key, status=200, bytes=path.stat().st_size) for key, path in paths.items()]
    (diag / f"{name}-collection-status.json").write_text(json.dumps(status), encoding="utf-8")


class DeferShortCLITest(unittest.TestCase):
    def test_attempts_are_actual_post_prime_delta_with_lane_breakdown(self):
        with tempfile.TemporaryDirectory() as tmp:
            case = Path(tmp)
            cut(case, "before", 12, 3)
            cut(case, "after", 20, 4, start="1700000000.0")
            value = trial.http_attempts(case)
            self.assertEqual((value["attempts"], value["lookup"], value["background"]), (9, 8, 1))
            self.assertEqual(value["speculation_stage_delta"], {"speculation_started": 8})
            self.assertTrue(value["memo_idle_at_both_cuts"])
            self.assertEqual(len(value["cut_files_sha256"]), 6)

    def test_missing_bad_and_nondrained_cuts_cannot_return_total(self):
        with tempfile.TemporaryDirectory() as tmp:
            case = Path(tmp)
            self.assertIsNone(trial.http_attempts(case)["attempts"])
            cut(case, "before", 12, 0)
            cut(case, "after", 15, 0, start="1900000000")
            self.assertEqual(trial.http_attempts(case)["status"], "gateway_process_changed")
            cut(case, "after", 11, 0)
            self.assertEqual(trial.http_attempts(case)["status"], "counter_regressed")
            cut(case, "after", 15, 0, flights=1)
            value = trial.http_attempts(case)
            self.assertIsNone(value["attempts"])
            self.assertEqual(value["observed_cut_attempts"], 3)
            cut(case, "after", 15, 0)
            after = case / "diagnostics/after-cache.json"
            with after.open("a", encoding="utf-8") as stream:
                stream.write("\n")
            self.assertIsNone(trial.http_attempts(case)["attempts"])

    def test_execute_reuses_locked_short_runner_with_only_defer_changes(self):
        root = Path("latency-loop-fixture")
        with patch.object(trial.sys, "platform", "linux"), patch.object(trial, "verify_bundle") as verify, \
                patch.object(trial.planning, "run") as run:
            trial.execute(root, trial.planning.POLICY)
            verify.assert_called_once_with(root, observe_http=False)
            run.assert_called_once_with("short", trial.BINARY_SHA, None, None, root,
                                        short_arm_env={"defer-off": {trial.FLAG: "0"}, "defer-on": {trial.FLAG: "1"}},
                                        summary=trial.summarize, system_output=False)
            trial.execute(root, trial.planning.POLICY, system_output=True)
            self.assertIs(run.call_args.kwargs["system_output"], True)
            with self.assertRaisesRegex(ValueError, "reviewed policy"):
                trial.execute(root, "a" * 64)

    def test_custom_arms_share_policy_while_original_default_is_unchanged(self):
        planning = trial.planning
        self.assertEqual(planning.arm_settings("short", trial.ARMS), (
            ("defer-off", planning.POLICY, {trial.FLAG: "0"}), ("defer-on", planning.POLICY, {trial.FLAG: "1"})))
        self.assertEqual(planning.arm_settings("short"), (("policy-off", None, {}), ("policy-on", planning.POLICY, {})))
        with self.assertRaisesRegex(ValueError, "policy or evidence scope"):
            planning.arm_settings("short", {"off": {planning.POLICY_ENV: None}, "on": {trial.FLAG: "1"}})

    def test_ubatch_cli_fixes_the_gateway_policy_and_deferral(self):
        root = Path("latency-loop-fixture")
        with patch.object(trial.sys, "platform", "linux"), patch.object(trial, "verify_bundle"), \
                patch.object(trial.planning, "run") as run, patch.object(trial, "ubatch_window") as window:
            with self.assertRaisesRegex(ValueError, "--system-output"):
                trial.execute(root, trial.planning.POLICY, gpu1_ubatch=True)
            with self.assertRaisesRegex(ValueError, "--gpu1-ubatch"):
                trial.execute(root, trial.planning.POLICY, system_output=True, observe_hq=True)
            trial.execute(root, trial.planning.POLICY, system_output=True, gpu1_ubatch=True)
            run.assert_called_once_with("short", trial.BINARY_SHA, None, None, root, system_output=True,
                                        short_arm_env={"ub512": {trial.FLAG: "1"}, "ub1024": {trial.FLAG: "1"}},
                                        summary=trial.summarize_ubatch, short_reranker=window.return_value)
            window.assert_called_once_with(handoff=None)
            original_scope = run.call_args
            trial.execute(root, trial.planning.POLICY, system_output=True, gpu1_ubatch=True, observe_hq=True)
            observed_scope = run.call_args
            self.assertEqual(observed_scope.args, original_scope.args)
            self.assertEqual(observed_scope.kwargs["short_arm_env"], original_scope.kwargs["short_arm_env"])
            self.assertIs(observed_scope.kwargs["summary"].func, trial.summarize_ubatch)
            self.assertIs(observed_scope.kwargs["summary"].keywords["handoff"], window.call_args.kwargs["handoff"])

    def test_complete_http_mode_pins_both_arms_and_requires_handoff(self):
        from planning_defer_report import TIMING_ENV

        root = Path("latency-loop-fixture")
        with patch.object(trial.sys, "platform", "linux"), patch.object(trial, "verify_bundle") as verify, \
                patch.object(trial.planning, "run") as run, patch.object(trial, "ubatch_window") as window:
            with self.assertRaisesRegex(ValueError, "--observe-hq"):
                trial.execute(root, trial.planning.POLICY, system_output=True, gpu1_ubatch=True, observe_http=True)
            trial.execute(root, trial.planning.POLICY, system_output=True, gpu1_ubatch=True,
                          observe_hq=True, observe_http=True)
            verify.assert_called_once_with(root, observe_http=True)
            self.assertEqual(run.call_args.args, ("short", trial.TIMING_SHA, None, None, root))
            self.assertEqual(run.call_args.kwargs["short_arm_env"],
                             {arm: {trial.FLAG: "1", TIMING_ENV: "1"} for arm in ("ub512", "ub1024")})
            options = run.call_args.kwargs["summary"].keywords
            self.assertTrue(options["observe_http"])
            self.assertIs(options["handoff"], window.call_args.kwargs["handoff"])

    def test_no_speculation_mode_pins_resident_pair_and_both_observers(self):
        from planning_defer_report import NO_SPEC_ENV, TIMING_ENV

        root = Path("latency-loop-fixture")
        with patch.object(trial.sys, "platform", "linux"), patch.object(trial, "verify_bundle") as verify, \
                patch.object(trial.planning, "run") as run:
            for options in ({}, {"system_output": True, "gpu1_ubatch": True}):
                with self.assertRaisesRegex(ValueError, "resident 18192"):
                    trial.execute(root, trial.planning.POLICY, no_speculation_ab=True, **options)
            trial.execute(root, trial.planning.POLICY, system_output=True, no_speculation_ab=True)
            verify.assert_called_once_with(root, no_speculation_ab=True)
            args, options = run.call_args
            self.assertEqual(args, ("short", trial.NO_SPEC_SHA, None, None, root))
            self.assertNotIn("short_reranker", options)
            self.assertTrue(options["system_output"])
            self.assertEqual(options["short_arm_env"], {
                "no-spec-off": {trial.FLAG: "1", TIMING_ENV: "1", NO_SPEC_ENV: "0"},
                "no-spec-on": {trial.FLAG: "1", TIMING_ENV: "1", NO_SPEC_ENV: "1"},
            })
            self.assertIs(options["summary"].func, trial.summarize_no_speculation)
            self.assertIs(options["summary"].keywords["handoff"], options["short_handoff"])

    def test_complete_http_report_uses_both_real_cut_intervals(self):
        from test_rerank_http_timing_report import PID, START_NS, WINDOW_NS, attempt, timing

        with tempfile.TemporaryDirectory() as tmp:
            cases = [Path(tmp) / name for name in trial.UBATCHES]
            for case, elapsed in zip(cases, (50_000_000, 40_000_000), strict=True):
                case.mkdir()
                files = {
                    "manifest.json": dict(gateway_sha256=trial.TIMING_SHA, role="G",
                                          start_unix=WINDOW_NS // 1_000_000_000),
                    "native-result.json": dict(returncode=0, error=None, cleanup_alive=[]),
                    "analysis.json": dict(native_summary=dict(is_complete=True, was_cancelled=False),
                                          counts=dict(requests=2, native_raw_records=2, native_metric_records=2)),
                    "planning-residents.json": dict(gateway_env={timing.TIMING_ENV: "1"}),
                }
                for name, value in files.items():
                    (case / name).write_text(json.dumps(value), encoding="utf-8")
                cut(case, "before", 7, 4)
                cut(case, "after", 107, 5)
                marker = dict(msg=timing.START, version=1, pid=PID,
                              process_start_time_seconds=START_NS // 1_000_000_000)
                rows = [marker, *(attempt(i, elapsed=elapsed) for i in range(8, 108)),
                        attempt(5, lane="background", elapsed=elapsed, status="canceled", queued=None)]
                (case / "gateway.log").write_text("".join(json.dumps(row) + "\n" for row in rows), encoding="utf-8")
            counts = {name: trial.http_attempts(case) for name, case in zip(("off", "on"), cases, strict=True)}
            result = trial.http_observation(cases, counts, pair_verified=True)
            self.assertEqual(result["p99_lt_50ms"], {"A": False, "B": True})
            self.assertTrue(result["crossed_50ms"])
            self.assertEqual(result["B"]["admission_queue_to_submit_ms_observed"]["missing"], 1)
            self.assertIsNone(trial.http_observation(cases, counts, pair_verified=False)["crossed_50ms"])
            counts["on"]["cut_files_sha256"] = {}
            mismatch = trial.http_observation(cases, counts, pair_verified=True)
            self.assertFalse(mismatch["B"]["matches_pair_counters"])
            self.assertIsNone(mismatch["crossed_50ms"])

    def test_ubatch_windows_warm_separately_and_validate_parity_before_b(self):
        root, source = Path("/system/job"), Path("/data/resident")
        endpoint = "http://127.0.0.1:18193/reranking"
        config = {"cache": {"l3": {"reranker": {"endpoint": endpoint, "model": "ranker"}}}}
        payloads = [dict(documents=["probe"], query=str(i)) for i in range(8)]
        events, receipts = [], {}
        response = (200, b'{"results":[{"index":0,"relevance_score":0.8}]}')
        campaign = SimpleNamespace(drained=Mock(), Monitor=Mock(), request=Mock(return_value=response))
        original = (campaign.drained, campaign.Monitor)

        @contextmanager
        def clone(_campaign, *, job_root, expected_root, gpu, ubatch):
            self.assertEqual((job_root, expected_root, gpu), (root, source, 1))
            events.append(("start", ubatch))
            extra = SimpleNamespace(
                receipt=dict(executable_sha256="binary", model_sha256="weights", cpu_affinity=[0], cwd=str(root)),
                argv=["llama-server", "--port", "18193", "-ub", str(ubatch)], original={"pid": 81},
                startup={"n_batch": ubatch, "n_ubatch": ubatch}, drain=Mock(),
                verify=Mock(return_value=(None, None, dict(original_gpu_resident_models=6, extra_reranker={"port": 18193}))))
            try:
                yield extra
            finally:
                events.append(("stop", ubatch))

        def save(name, value):
            receipts[name] = value

        with patch.dict(sys.modules, {"extra_reranker": SimpleNamespace(temporary_reranker=clone)}), \
                patch("reranker_position_evidence.probe_payloads", return_value=payloads), \
                patch("reranker_position_evidence.startup", return_value={"n_ubatch": 512}):
            window = trial.ubatch_window()
            for index, (label, batch) in enumerate(trial.UBATCHES.items(), 1):
                case = trial.planning.case_path(root, label)
                with window(campaign, root, source, label, case, config, save, Mock()) as observe:
                    self.assertIsNone(observe)
                    self.assertEqual(campaign.request.call_count, index * 16)
                    self.assertEqual("reranker-ubatch-score-parity.safe.json" in receipts, batch == 1024)
                    events.append(("measure", batch))
                self.assertTrue(receipts[f"{case.name}/reranker-ubatch.safe.json"]["temporary_released"])
                self.assertEqual((campaign.drained, campaign.Monitor), original)
        self.assertEqual(events, [(action, batch) for batch in (512, 1024) for action in ("start", "measure", "stop")])
        self.assertTrue(all(call.args[0] == endpoint for call in campaign.request.call_args_list))
        self.assertTrue(receipts["reranker-ubatch-score-parity.safe.json"]["pass_"])

    def test_ubatch_summary_binds_archive_and_reports_both_limits(self):
        with tempfile.TemporaryDirectory() as tmp:
            root, capture = Path(tmp), {}
            labels = root / "inputs/main.labels.jsonl"
            labels.parent.mkdir()
            labels.write_bytes(b"labels")
            for label, batch in trial.UBATCHES.items():
                case = trial.planning.case_path(root, label)
                case.mkdir()
                receipt = dict(temporary_released=True, retained_originals=6, ubatch=batch, work_root=str(root),
                               warm_probes=8, score_probes=8, startup=dict(n_batch=batch, n_ubatch=batch),
                               temporary=dict(port=18193, gpu_index=1))
                (case / "reranker-ubatch.safe.json").write_text(json.dumps(receipt), encoding="utf-8")
                (case / "planning-handoff-capture.safe.json").write_text("{}", encoding="utf-8")
                archive = case / "planning-handoff.safe.jsonl.gz"
                archive.write_bytes(b"sealed")
                capture[case.name] = dict(path=archive, secret="key", expected_clock={},
                                          receipt=dict(archive_sha256=trial.planning.sha(archive)))
            (root / "reranker-ubatch-score-parity.safe.json").write_text('{"pass_":true}', encoding="utf-8")
            report = {label: dict(rerank_caller=dict(caller_p99_lt_50ms=dict(passed=flag)))
                      for label, flag in (("A", False), ("B", True))}
            report["checks"] = {"matched_fixed_scope": True}
            report["execution_verified"] = True
            observed = [({"handoff_to_enqueue_p99_le_50ms": {"passed": flag}}, {}, set())
                        for flag in (None, True)]
            save = Mock()
            with patch.dict(sys.modules, {"resident_primary_veto_trial": SimpleNamespace(archived_events=lambda _: [])}), \
                    patch.object(trial.planning, "LABELS", trial.planning.sha(labels)), \
                    patch("planning_defer_report.ubatch_report", return_value=report), \
                    patch("primary_veto_report.handoff_window", side_effect=observed * 2), \
                    patch("primary_veto_report.paired_handoff", return_value={"input_comparison_available": True}):
                trial.summarize_ubatch(root, [], save, handoff=capture)
                self.assertEqual(save.call_args.args[1]["handoff_observation"]["both_50ms_passed"], {"A": None, "B": True})
                with patch.object(trial, "http_observation", return_value={"p99_lt_50ms": {"A": False, "B": False}}):
                    trial.summarize_ubatch(root, [], save, handoff=capture, observe_http=True)
                combined = save.call_args.args[1]["handoff_observation"]
                self.assertEqual(combined["both_50ms_passed"], {"A": None, "B": False})
                self.assertEqual(combined["rerank_target"], "full_http_p99_lt_50ms")
                next(iter(capture.values()))["path"].write_bytes(b"changed")
                with self.assertRaisesRegex(ValueError, "sealed handoff archive changed"):
                    trial.summarize_ubatch(root, [], save, handoff=capture)


if __name__ == "__main__":
    unittest.main()
