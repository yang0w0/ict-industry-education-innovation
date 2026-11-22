from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from long_window_summary import jsonlines, read
import planning_defer_report as defer


def observed(**rank):
    return dict(semantic_query_observed=True, semantic_observation={"rerank": rank})


class DeferReportTest(unittest.TestCase):
    def test_pinned_contract(self):
        flags = defer.load_contract()
        self.assertEqual((len(flags), sum(flags)), (2000, 1953))

    def test_veto_and_planning_bypass_do_not_supply_zero_times(self):
        access = {
            0: observed(mode="mixed_veto", caller_ns=None, status=""),
            1: observed(caller_ns=None),
            2: observed(mode="new", caller_ns=40_000_000, status="completed"),
            3: observed(mode="speculative", caller_ns=20_000_000, status="deadline"),
            4: {"semantic_query_observed": True},
        }
        index, no_call, unknown = defer.caller_index(access)
        self.assertEqual((set(index), no_call, unknown), ({2, 3}, {0, 1}, {4}))
        summary = defer.caller_summary(index, no_call, unknown, 5, True)
        self.assertEqual(summary["phases_ms"]["caller"]["n"], 2)
        self.assertEqual(summary["phases_ms"]["caller"]["p50"], 30)
        self.assertEqual(summary["timeout_count"], 1)
        self.assertIsNone(summary["caller_p99_lt_50ms"]["passed"])
        self.assertEqual(summary["speculative_apply_ms"]["n"], 1)

    def test_pair_uses_witnessed_modes_real_counters_and_strict_latency(self):
        from test_planning_policy_trial import PlanningPolicyTrialTest, lines, write

        with TemporaryDirectory() as temp:
            root = Path(temp)
            off, on = root / "off", root / "on"
            for flag, case, ns in (("0", off, 40_000_000), ("1", on, 50_000_000)):
                PlanningPolicyTrialTest().arm(case, defer.POLICY, {0})
                manifest = read(case / "manifest.json")
                manifest["gateway_sha256"] = defer.DEFER_GATEWAY
                write(case / "manifest.json", manifest)
                receipt = read(case / "planning-residents.json")
                receipt["gateway_env"] = {defer.DEFER_ENV: flag, defer.POLICY_ENV: defer.POLICY, defer.EVIDENCE_ENV: None}
                write(case / "planning-residents.json", receipt)
                events = list(jsonlines(case / "gateway.log"))
                for event in events:
                    event.update(observed())
                events[1].update(observed(caller_ns=ns, mode="new", status="completed", remaining_ns=5_000_000))
                events[2].update(observed(caller_ns=ns, mode="speculative", status="completed"))
                lines(case / "gateway.log", events)
            labels = [dict(payload_sha256=row["payload_sha256"], kind=row["kind"])
                      for row in jsonlines(off / "requests-audited.jsonl")]
            with patch.dict(defer.STAGES, {"short": (64, 60)}), patch.object(defer, "load_contract", return_value=[True, True] + [False] * 62):
                result = defer.report(off, on, labels, {"off": {"attempts": 6}, "on": {"attempts": 3}})
                self.assertTrue(result["off"]["rerank_caller"]["caller_p99_lt_50ms"]["passed"])
                self.assertFalse(result["on"]["rerank_caller"]["caller_p99_lt_50ms"]["passed"])
                self.assertEqual(result["common_callers"]["common_caller_sessions"], 2)
                self.assertEqual((result["retained"], result["regressed"], result["rerank_http_attempts_change"]), (1, 0, -3))
                outcomes = result["on"]["observed_source_and_fallback"]
                self.assertEqual(outcomes["by_contract"]["planning_contract"]["observed_ordinary_callers_without_planning_hit"], 1)
                self.assertEqual(outcomes["by_contract"]["outside_planning_contract"]["observed_speculative_callers"], 1)
                self.assertIsNone(outcomes["strict_source_proof"])
                receipt = read(on / "planning-residents.json")
                receipt["gateway_env"][defer.DEFER_ENV] = "0"
                write(on / "planning-residents.json", receipt)
                bad = defer.report(off, on, labels, {"off": {"attempts": 6}, "on": {"attempts": 3}})
                self.assertIsNone(bad["common_callers"])
                self.assertIsNone(bad["rerank_http_attempts_change"])

    def test_ubatch_50ms_crossing_requires_completed_physical_worker_coverage(self):
        from test_planning_policy_trial import lines, write

        with TemporaryDirectory() as temp:
            a, b = (Path(temp) / name for name in ("ubatch-512", "ubatch-1024"))
            events = {}
            count = 104
            for case, ns in ((a, 50_000_000), (b, 49_999_999)):
                case.mkdir()
                write(case / "planning-residents.json", {"gateway_env": {
                    defer.DEFER_ENV: "1", defer.POLICY_ENV: defer.POLICY, defer.EVIDENCE_ENV: None}})
                audited = [dict(session_num=i, request_id=str(i)) for i in range(count)]
                lines(case / "requests-audited.jsonl", audited)
                events[case] = [dict(msg="request", request_id=str(i), **observed()) for i in range(count)]
                for event in events[case][:100]:
                    event.update(observed(mode="new", status="completed", caller_ns=ns, work_ns=ns,
                                          rpc_started=True, rpc_done=True))
                events[case][100].update(observed(mode="speculative", status="completed", caller_ns=1))
                events[case][101].update(observed(mode="join", status="completed", caller_ns=2, work_ns=ns,
                                                  rpc_started=True, rpc_done=True))
                lines(case / "gateway.log", events[case])

            actual_binary = defer.DEFER_GATEWAY

            def arm_report(*_):
                arm = dict(checks=dict(count_limited_c64=True, same_first_traversal=True, complete_native=True,
                                       gateway_access_complete=True), semantic_requests=count, input_sha256=defer.INPUT,
                           gateway_sha256=actual_binary, residents_sha256="residents",
                           normalized_config_sha256="config", seed_protocol="historical", points_after_prime=64)
                return arm, set(), set(), {0: 11}

            def run(*, verified=True, **options):
                with patch.dict(defer.STAGES, {"short": (count, 60)}), \
                     patch.object(defer, "arm_report", side_effect=arm_report), \
                     patch.object(defer, "load_contract", return_value=[True] * count):
                    return defer.ubatch_report(a, b, [], {"off": cuts.copy(), "on": cuts.copy()},
                                              execution_verified=verified, **options)

            cuts = dict(attempts=102, lookup=101, background=1, status="observed",
                        same_gateway_process=True, memo_idle_at_both_cuts=True)
            result = run()
            self.assertEqual(result["arm_ubatch"], {"A": 512, "B": 1024})
            self.assertTrue(result["caller_50ms"]["crossed"])
            self.assertEqual(result["common_worker_sessions"], 100)
            self.assertEqual(set(result["common_origin_tpot_ms"]), {"A", "B"})
            self.assertEqual(result["A"]["rerank_caller"]["at_or_above_50ms"], 100)
            self.assertEqual(result["B"]["rerank_caller"]["at_or_above_50ms"], 0)
            self.assertEqual(result["A"]["rerank_caller"]["speculative_apply_ms"]["n"], 1)
            self.assertEqual(result["A"]["rerank_worker_ms"]["n"], 100)
            self.assertEqual(result["A"]["rerank_worker_ms"]["missing"], 1)
            self.assertIsNone(run(verified=False)["caller_50ms"]["crossed"])
            cuts["memo_idle_at_both_cuts"] = False
            incomplete = run()
            self.assertIsNone(incomplete["A"]["rerank_worker_ms"]["missing"])
            self.assertIsNone(incomplete["caller_50ms"]["crossed"])
            cuts["memo_idle_at_both_cuts"] = True
            events[b][0]["semantic_observation"]["rerank"]["rpc_done"] = False
            lines(b / "gateway.log", events[b])
            sparse = run()
            self.assertEqual(sparse["B"]["rerank_worker_ms"]["n"], 99)
            self.assertIsNone(sparse["caller_50ms"]["crossed"])
            self.assertIsNone(sparse["B"]["rerank_caller"]["caller_p99_lt_50ms"]["passed"])

            actual_binary = "56cb0e819d2dafc1834caa7f9442694544d6c25636871f0d728689d488b9aba6"
            options = {"observe_http": True, "binary_sha": actual_binary}
            for case in (a, b):
                receipt = read(case / "planning-residents.json")
                receipt["gateway_env"][defer.TIMING_ENV] = "1"
                write(case / "planning-residents.json", receipt)
            result = run(**options)
            self.assertTrue(result["checks"]["matched_fixed_scope"])
            self.assertTrue(result["caller_50ms"]["crossed"])
            self.assertEqual(result["caller_50ms"]["minimum_callers_per_arm"], 100)
            self.assertTrue(result["B"]["rerank_caller_coverage_verified"])
            self.assertEqual(result["B"]["rerank_worker_ms"]["n"], 99)
            self.assertFalse(run(observe_http=True)["checks"]["matched_fixed_scope"])
            receipt["gateway_env"][defer.TIMING_ENV] = "0"
            write(b / "planning-residents.json", receipt)
            wrong_witness = run(**options)
            self.assertFalse(wrong_witness["B"]["checks"]["gateway_env_verified"])
            self.assertIsNone(wrong_witness["caller_50ms"]["crossed"])
            receipt["gateway_env"][defer.TIMING_ENV] = "1"
            write(b / "planning-residents.json", receipt)
            for event in events[b][99:102]:
                event.update(observed())
            lines(b / "gateway.log", events[b])
            sparse_callers = run(**options)
            self.assertFalse(sparse_callers["B"]["rerank_caller_coverage_verified"])
            self.assertIsNone(sparse_callers["caller_50ms"]["crossed"])

    def test_no_speculation_preserves_fallback_and_checks_disabled_arm(self):
        from test_planning_policy_trial import lines, write

        with TemporaryDirectory() as temp:
            a, b = (Path(temp) / side for side in ("off", "on"))
            count, binary = 102, "a" * 64
            events = {}
            for case, flag, latency in ((a, "0", 60_000_000), (b, "1", 40_000_000)):
                case.mkdir()
                env = {defer.DEFER_ENV: "1", defer.POLICY_ENV: defer.POLICY, defer.EVIDENCE_ENV: None,
                       defer.TIMING_ENV: "1", defer.NO_SPEC_ENV: flag}
                write(case / "planning-residents.json", {"gateway_env": env})
                lines(case / "requests-audited.jsonl", [dict(session_num=i, request_id=str(i)) for i in range(count)])
                events[case] = [dict(msg="request", request_id=str(i), **observed()) for i in range(count)]
                for event in events[case][:100]:
                    event.update(observed(mode="new", status="completed", caller_ns=latency))
                events[case][0].update(observed(mode="direct", status="completed", caller_ns=latency, work_ns=latency,
                                                rpc_started=True, rpc_done=True))
            events[a][99].update(observed(mode="speculative", status="completed", caller_ns=750_000_000))
            for case in (a, b):
                lines(case / "gateway.log", events[case])

            def arm_report(case, *_):
                arm = dict(checks=dict(count_limited_c64=True, same_first_traversal=True, complete_native=True,
                                       gateway_access_complete=True), semantic_requests=count, input_sha256=defer.INPUT,
                           gateway_sha256=binary, residents_sha256="residents", normalized_config_sha256="config",
                           seed_protocol="historical", points_after_prime=64, ttft_ms={"p99": 300},
                           origin_tpot_ms={"p99": 30})
                hits, origins = ({100}, {0: 20, 1: 30}) if case == a else ({100, 101}, {0: 19})
                return arm, hits, set(), origins

            cuts = {side: dict(attempts=100, lookup=100, background=0, status="observed",
                               same_gateway_process=True, memo_idle_at_both_cuts=True,
                               speculation_stage_delta={"speculation_started": started, "speculation_reused": 0,
                                                        "speculation_discarded": started})
                    for side, started in (("off", 1), ("on", 0))}
            with (
                patch.dict(defer.STAGES, {"short": (count, 60)}),
                patch.object(defer, "arm_report", side_effect=arm_report),
                patch.object(defer, "load_contract", return_value=[True] * count),
            ):
                def run():
                    return defer.no_speculation_report(a, b, [], cuts, binary_sha=binary, execution_verified=True)

                result = run()
                self.assertEqual(result["arm_no_speculation"], {"A": False, "B": True})
                self.assertTrue(result["checks"]["speculation_disabled"])
                self.assertTrue(result["caller_50ms"]["crossed"])
                self.assertEqual(result["B"]["rerank_worker_ms"]["n"], 1)
                self.assertEqual(result["A"]["rerank_caller"]["speculative_apply_ms"]["p99"], 750)
                fallback = result["B"]["observed_source_and_fallback"]["by_contract"]["all"]
                self.assertEqual(fallback["observed_ordinary_callers_without_planning_hit"], 100)
                self.assertEqual((result["retained"], result["added"], result["net"]), (1, 1, 1))
                self.assertEqual(result["A"]["ttft_ms"]["p99"], 300)
                self.assertEqual(result["B"]["origin_tpot_ms"]["p99"], 30)
                self.assertEqual(result["common_origin_tpot_ms"]["A"]["n"], 1)
                self.assertEqual(result["common_origin_tpot_ms"]["B"]["p99"], 19)

                cuts["on"]["speculation_stage_delta"]["speculation_started"] = 1
                self.assertFalse(run()["checks"]["speculation_disabled"])
                cuts["on"]["speculation_stage_delta"]["speculation_started"] = 0
                cuts["on"]["speculation_stage_delta"]["speculation_discarded"] = 1
                self.assertFalse(run()["checks"]["speculation_disabled"])
                cuts["on"]["speculation_stage_delta"]["speculation_discarded"] = 0
                events[b][99].update(observed(mode="speculative", status="completed", caller_ns=1))
                lines(b / "gateway.log", events[b])
                self.assertFalse(run()["checks"]["speculation_disabled"])
                events[b][99].update(observed(mode="new", status="completed", caller_ns=1))
                lines(b / "gateway.log", events[b])
                receipt = read(b / "planning-residents.json")
                receipt["gateway_env"][defer.NO_SPEC_ENV] = "0"
                write(b / "planning-residents.json", receipt)
                wrong_mode = run()
                self.assertFalse(wrong_mode["B"]["checks"]["gateway_env_verified"])
                self.assertIsNone(wrong_mode["caller_50ms"]["crossed"])
                receipt["gateway_env"][defer.NO_SPEC_ENV] = "1"
                write(b / "planning-residents.json", receipt)
                cuts["on"] = {"attempts": None, "status": "unmeasured"}
                missing_cut = run()
                self.assertFalse(missing_cut["checks"]["speculation_disabled"])
                self.assertIsNone(missing_cut["B"]["rerank_caller"]["caller_p99_lt_50ms"]["passed"])


if __name__ == "__main__":
    unittest.main()
