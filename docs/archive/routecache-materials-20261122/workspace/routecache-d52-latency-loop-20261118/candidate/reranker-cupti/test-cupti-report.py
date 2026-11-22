from hashlib import sha256
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import cupti_report as report
from test_planning_defer_trial import cut
from test_rerank_http_timing_report import PID, START_NS, WINDOW_NS, attempt


BOOT = "891f72df-9d63-3b98-9d26-48804b2d1cd0"
START_MONO = 40_000_000_000
OFFSET = WINDOW_NS - START_MONO
SERVER = 303
END_MONO = START_MONO + 120_000_000


def kernel(start, end, *, queued=None, submitted=None):
    return dict(event="kernel", start_ns=START_MONO + start, end_ns=START_MONO + end,
                queued_ns=START_MONO + queued if queued is not None else None,
                submitted_ns=START_MONO + submitted if submitted is not None else None,
                device=0, stream=1, context=2, correlation=3)


def api(start, end, correlation, *, kind="driver", launch="kernel"):
    return dict(event="api", kind=kind, launch=launch, correlation=correlation, start_ns=START_MONO + start,
                end_ns=START_MONO + end, tid=404, cbid=211, result=0)


def cpu(start, end, *, kind="decode", tid=404, count=1, result=0):
    return dict(event="cpu", kind=kind, tid=tid, count=count, result=result,
                start_ns=START_MONO + start, end_ns=START_MONO + end, cpu_ns=(end - start) // 2)


class CUPTIReportTest(unittest.TestCase):
    def setUp(self):
        tmp = self.enterContext(tempfile.TemporaryDirectory())
        self.case = Path(tmp)
        self.activity = self.case / "cupti.jsonl"
        self.scope_path = self.case / "scope.json"
        config = b"cache: {l3: {reranker: {endpoint: 'http://127.0.0.1:18193/v1/rerank'}}}\n"
        (self.case / "gateway.yaml").write_bytes(config)
        self.scope = dict(schema="routecache.reranker-cupti.scope.v1", run_token="a" * 32,
                          gateway_pid=PID, server_pid=SERVER, boot_id=BOOT, time_ns="time:[1]",
                          gateway_sha256=report.GATEWAY_SHA, gateway_config_sha256=sha256(config).hexdigest(),
                          gateway_process_start_time_seconds="1.700000000E+9",
                          start_mono_ns=START_MONO, end_mono_ns=END_MONO,
                          ingress_exclusive=True, server_idle_at_start=True, server_idle_at_end=True)
        self.marker = dict(msg="rerank_http_timing_start", version=1, pid=PID,
                           process_start_time_seconds=START_NS // 1_000_000_000)
        self.header = dict(event="start", pid=SERVER, run_token=self.scope["run_token"], cupti_version=26,
                           boot_id=BOOT, time_ns="time:[1]", latency_requested=True,
                           latency_enabled=True, clock_step_guard=True)
        self.footer = dict(event="end", dropped=0, invalid=0, flushes=2, flush_errors=0, error=False, truncated=False,
                           clock_step=False, sampler_cpu_ns=38, callback_cpu_ns=49)
        self.rows = [attempt(1, start_ns=WINDOW_NS + 10_000_000, elapsed=30_000_000),
                     attempt(2, start_ns=WINDOW_NS + 70_000_000, elapsed=30_000_000)]
        self.kernels = [kernel(15_000_000, 20_000_000, queued=11_000_000, submitted=13_000_000),
                        kernel(17_000_000, 25_000_000), kernel(75_000_000, 80_000_000)]
        self.apis = []
        self.cpus = []
        self.anchors = [dict(event="clock", mono_before_ns=m - 100, cupti_ns=m, wall_ns=OFFSET + m,
                             mono_after_ns=m + 100)
                        for m in (START_MONO - 100_000_000, START_MONO, END_MONO, END_MONO + 100_000_000)]
        self.write("manifest.json", dict(gateway_sha256=report.GATEWAY_SHA, role="G",
                                         start_unix=WINDOW_NS // 1_000_000_000))
        self.write("native-result.json", dict(returncode=0, error=None, cleanup_alive=[]))
        self.write("analysis.json", dict(native_summary=dict(is_complete=True, was_cancelled=False),
                                         counts=dict(requests=2, native_raw_records=2, native_metric_records=2)))
        self.write("planning-residents.json", dict(gateway_env={"ROUTECACHE_RERANK_HTTP_TIMING": "1"}))
        cut(self.case, "before", 0, 0)
        cut(self.case, "after", 2, 0)

    def write(self, name, value):
        (self.case / name).write_text(json.dumps(value), encoding="utf-8")

    def lines(self, name, rows):
        payload = b"".join((json.dumps(row) + "\n").encode() for row in rows)
        (self.case / name).write_bytes(payload)

    def result(self):
        self.write(self.scope_path.name, self.scope)
        self.lines("gateway.log", [self.marker, *self.rows])
        self.lines(self.activity.name, [self.header, *self.anchors, *self.kernels, *self.apis, *self.cpus, self.footer])
        return report.report(self.case, self.activity, self.scope_path)

    def enable_api(self):
        self.header.update(launch_api_requested=True, launch_api_enabled=True)
        self.scope["launch_api_enabled"] = True
        self.footer["api_invalid"] = 0
        for key, row in enumerate(self.kernels, 3):
            row.update(correlation=key, graph_id=0, graph_node_id=0)
        self.apis = [api(12_000_000, 16_000_000, 3), api(13_000_000, 14_000_000, 4),
                     api(72_000_000, 74_000_000, 5, kind="runtime")]

    def enable_cpu(self):
        self.header.update(llama_cpu_requested=True, llama_cpu_enabled=True)
        self.scope["llama_cpu_enabled"] = True
        self.footer["cpu_invalid"] = 0

    def test_matches_complete_candidate_and_unions_overlapping_kernel_streams(self):
        result = self.result()
        self.assertTrue(all(result["checks"].values()))
        self.assertEqual(result["http_expected"], 2)
        self.assertEqual(result["attribution_counts"], {"isolated_http_window": 2})
        sample = result["samples"][0]
        self.assertEqual(sample["kernel_union_ns"], 10_000_000)
        self.assertEqual(sample["kernel_envelope_ns"], 10_000_000)
        self.assertEqual(sample["cuda_queued_to_submitted_ms"]["missing"], 1)
        self.assertEqual(sample["cuda_queued_to_submitted_ms"]["p99"], 2)
        self.assertEqual(result["collector_cpu_overhead"]["callback_cpu_ns"], 49)
        self.assertNotIn("cuda_launch_api", result)
        self.assertNotIn("activity_max_bytes", result)

    def test_extended_activity_cap_requires_all_three_exact_integer_witnesses(self):
        limit = 192 * 1024 * 1024
        witnesses = (self.header, self.footer, self.scope)
        for witness in witnesses:
            witness["max_bytes"] = limit
        result = self.result()
        self.assertEqual(result["activity_max_bytes"], limit)
        self.assertEqual(result["attribution_counts"], {"isolated_http_window": 2})
        for name, witness in zip(("header", "footer", "scope"), witnesses, strict=True):
            for wrong in (None, 64 * 1024 * 1024, float(limit), str(limit)):
                with self.subTest(witness=name, value=wrong):
                    witness["max_bytes"] = wrong
                    result = self.result()
                    self.assertIsNone(result["activity_max_bytes"])
                    self.assertEqual(result["integrity"]["activity_cap_unbound"], 1)
                    self.assertEqual(result["attribution_counts"], {"coverage_unproved": 2})
            del witness["max_bytes"]
            self.assertEqual(self.result()["integrity"]["activity_cap_unbound"], 1)
            witness["max_bytes"] = limit

    def test_cap_overrun_or_truncation_blocks_devices_but_keeps_complete_http(self):
        self.enable_api()
        self.enable_cpu()
        self.cpus = [cpu(11_000_000, 18_000_000)]
        for cap_mode in ("DEFAULT", "EXTENDED"):
            with self.subTest(cap_mode=cap_mode):
                if cap_mode == "EXTENDED":
                    for witness in (self.header, self.footer, self.scope):
                        witness["max_bytes"] = report.EXTENDED_ACTIVITY_MAX_BYTES
                self.result()
                read_activity = report.read_activity
                limit = getattr(report, f"{cap_mode}_ACTIVITY_MAX_BYTES")

                def sized_activity(size):
                    rows, integrity, digest, _ = read_activity(self.activity)
                    return rows, integrity, digest, size

                with patch.object(report, "read_activity", return_value=sized_activity(limit)):
                    self.assertEqual(self.result()["attribution_counts"], {"isolated_http_window": 2})
                with patch.object(report, "read_activity", return_value=sized_activity(limit + 1)):
                    result = self.result()
                    self.assertEqual(result["integrity"]["activity_exceeds_cap"], 1)
                    self.assert_devices_unproved_but_http_kept(result)

                self.footer["truncated"] = True
                result = self.result()
                self.assertTrue(result["activity_footer"]["truncated"])
                self.assert_devices_unproved_but_http_kept(result)
                self.footer["truncated"] = False

    def assert_devices_unproved_but_http_kept(self, result):
        self.assertFalse(result["checks"]["activity_integrity"])
        self.assertTrue(result["checks"]["http_and_endpoint_bound"])
        self.assertEqual(result["http_timing"]["http_ms_observed"]["n"], 2)
        self.assertEqual(result["attribution_counts"], {"coverage_unproved": 2})
        self.assertEqual(result["cuda_kernel_union_ms"]["n"], 0)
        for row in result["samples"]:
            for field in ("launch_api", "llama_cpu"):
                self.assertEqual(row[field]["status"], "http_or_device_window_unproved")

    def test_uncertain_peer_boundaries_and_precut_background_are_exclusion(self):
        # The pre-cut background attempt must block attribution just like an in-cut one.
        self.rows.append(attempt(1, lane="background", start_ns=WINDOW_NS + 40_000_100, elapsed=5_000_000))
        cut(self.case, "before", 0, 1)
        cut(self.case, "after", 2, 1)
        result = self.result()
        self.assertEqual(result["samples"][0]["attribution"], "overlapping_http")
        self.assertEqual(result["samples"][1]["attribution"], "isolated_http_window")
        self.rows.append(attempt(1, lane="unscoped", start_ns=WINDOW_NS - 20_000_000, elapsed=40_000_000))
        result = self.result()
        self.assertFalse(result["checks"]["http_and_endpoint_bound"])
        self.assertEqual(result["attribution_counts"], {"coverage_unproved": 2})

    def test_http_deadline_blocks_following_attribution(self):
        self.rows[0]["status"] = "deadline"
        result = self.result()
        self.assertEqual(result["attribution_counts"], {"incomplete_http": 1, "possible_tail_after_incomplete_http": 1})
        self.assertEqual(result["cuda_kernel_union_ms"]["missing"], 2)

    def test_kernel_touching_uncertainty_is_retained_as_unknown(self):
        self.kernels[0] = kernel(10_000_010, 20_000_000)
        result = self.result()
        self.assertEqual(result["samples"][0]["attribution"], "kernel_crosses_http_boundary")
        self.assertEqual(result["samples"][1]["attribution"], "isolated_http_window")

    def test_optional_launch_fields_unavailable_are_missing(self):
        self.header["latency_enabled"] = False
        result = self.result()
        self.assertEqual(result["attribution_counts"], {"isolated_http_window": 2})
        self.assertEqual(result["samples"][0]["cuda_queued_to_submitted_ms"]["missing"], 2)
        self.assertIsNone(result["samples"][0]["cuda_queued_to_submitted_ms"]["p99"])

    def test_scope_identity_drops_and_clock_steps_refuse_attribution(self):
        for obj, field, value in ((self.scope, "time_ns", "time:[2]"), (self.footer, "dropped", 1),
                                  (self.footer, "clock_step", True), (self.header, "clock_step_guard", False),
                                  (self.anchors[1], "wall_ns", self.anchors[1]["wall_ns"] + 1_000_000),
                                  (self.anchors[1], "cupti_ns", self.anchors[1]["cupti_ns"] - 1000)):
            with self.subTest(field=field):
                original = obj[field]
                obj[field] = value
                result = self.result()
                obj[field] = original
                self.assertEqual(result["attribution_counts"], {"coverage_unproved": 2})

    def test_unproved_scope_bindings_refuse_attribution(self):
        for obj, field, wrong in ((self.scope, "gateway_sha256", "0" * 64),
                                  (self.scope, "gateway_config_sha256", "0" * 64),
                                  (self.scope, "gateway_process_start_time_seconds", "1700000000.000001"),
                                  (self.scope, "gateway_process_start_time_seconds", "invalid"),
                                  (self.scope, "server_idle_at_end", False),
                                  (self.header, "cupti_version", 27)):
            with self.subTest(field=field, wrong=wrong):
                original = obj[field]
                obj[field] = wrong
                self.assertEqual(self.result()["attribution_counts"], {"coverage_unproved": 2})
                del obj[field]
                self.assertEqual(self.result()["attribution_counts"], {"coverage_unproved": 2})
                obj[field] = original

        config = self.case / "gateway.yaml"
        config.write_bytes(config.read_bytes() + b"# changed after capture\n")
        self.assertFalse(self.result()["checks"]["http_and_endpoint_bound"])

    def test_no_extrapolation_or_alternative_gateway_target(self):
        self.anchors = self.anchors[:2]
        self.assertFalse(self.result()["checks"]["arm_clock_covered"])
        config = b"cache: {l3: {reranker: {endpoint: 'http://127.0.0.1:18192/v1/rerank'}}}\n"
        (self.case / "gateway.yaml").write_bytes(config)
        self.scope["gateway_config_sha256"] = sha256(config).hexdigest()
        result = self.result()
        self.assertFalse(result["checks"]["http_and_endpoint_bound"])

    def test_exact_launch_timeline_preserves_http_bounds_and_async_return(self):
        self.enable_api()
        result = self.result()
        first, second = [row["launch_api"] for row in result["samples"]]
        self.assertNotIn("llama_cpu", result)
        self.assertEqual(result["cuda_launch_api"]["status_counts"], {"matched": 2})
        self.assertEqual(first["first_launch"]["kind"], "driver")
        self.assertEqual(second["first_launch"]["kind"], "runtime")
        self.assertEqual(first["http_start_to_launch_start_ns"], {"low": 1_999_900, "high": 2_000_100})
        self.assertEqual(first["launch_duration_ns"], 4_000_000)
        self.assertEqual(first["launch_start_to_kernel_start_ns"], 3_000_000)
        self.assertEqual(first["launch_end_to_kernel_start_ns"], -1_000_000)

    def test_same_id_nested_wrappers_and_cross_boundary_are_unknown(self):
        self.enable_api()
        first = self.result()["samples"][0]
        self.assertEqual(first["launch_api"]["status"], "matched")
        self.apis.append(api(11_000_000, 16_000_000, 3, kind="runtime"))
        first = self.result()["samples"][0]
        self.assertEqual(first["launch_api"]["status"], "launch_id_ambiguous")
        self.assertEqual(first["attribution"], "isolated_http_window")
        self.apis.pop()
        self.apis[0]["start_ns"] = START_MONO + 10_000_010
        self.assertEqual(self.result()["samples"][0]["launch_api"]["status"], "launch_or_children_cross_http_boundary")

    def test_graph_children_require_exact_replay_id_and_unique_nodes(self):
        self.enable_api()
        self.kernels[0].update(graph_id=18, graph_node_id=90)
        self.kernels[1].update(correlation=3, graph_id=18, graph_node_id=91)
        self.apis.pop(1)
        self.assertEqual(self.result()["samples"][0]["launch_api"]["status"], "kernel_launch_unproved")
        self.apis[0]["launch"] = "graph"
        self.assertEqual(self.result()["samples"][0]["launch_api"]["launch_to_kernel_count"], 2)
        self.kernels[1]["graph_node_id"] = 90
        self.assertEqual(self.result()["samples"][0]["launch_api"]["status"], "graph_launch_unproved")
        self.apis[0]["correlation"] = 42
        self.assertEqual(self.result()["samples"][0]["launch_api"]["status"], "kernel_launch_id_missing")

    def test_incomplete_api_and_missing_scope_leave_device_result_readable(self):
        self.enable_api()
        del self.scope["launch_api_enabled"]
        result = self.result()
        self.assertEqual(result["samples"][0]["launch_api"]["status"], "launch_mode_unproved")
        self.scope["launch_api_enabled"] = True
        self.apis[0]["tid"] = None
        result = self.result()
        self.assertEqual(result["samples"][0]["launch_api"]["status"], "host_or_device_link_coverage_unproved")
        self.assertEqual(result["cuda_launch_api"]["invalid_rows"], 1)
        self.assertEqual(result["attribution_counts"], {"isolated_http_window": 2})
        self.apis[0]["tid"] = 404
        self.footer["dropped"] = 1
        self.assertEqual(self.result()["samples"][0]["launch_api"]["status"], "http_or_device_window_unproved")

    def test_unmatched_host_launch_and_reordered_first_kernel_are_not_guessed(self):
        self.enable_api()
        self.apis.append(api(11_000_000, 12_000_000, 42))
        self.assertEqual(self.result()["samples"][0]["launch_api"]["status"], "unmatched_host_launch_intersects_http")
        self.apis.pop()
        self.apis[1]["start_ns"] = START_MONO + 11_000_000
        self.assertEqual(self.result()["samples"][0]["launch_api"]["status"], "first_launch_and_first_kernel_differ")

    def test_cpu_calls_and_launch_are_crossed_only_on_unique_containing_decode(self):
        self.enable_api()
        self.enable_cpu()
        self.cpus = [cpu(11_000_000, 18_000_000), cpu(14_000_000, 15_000_000, kind="tokenize", tid=405,
                                                         count=-1, result=-6)]
        result = self.result()
        first, second = [row["llama_cpu"] for row in result["samples"]]
        self.assertEqual(first["wall_union_ns"], 7_000_000)
        self.assertEqual(first["thread_cpu_sum_ns"], 4_000_000)
        self.assertEqual(first["launch_decode"], dict(status="matched", decode_call_index=0,
                                                      decode_start_to_launch_start_ns=1_000_000,
                                                      launch_end_to_decode_end_ns=2_000_000))
        self.assertEqual(first["calls"][1]["result"], -6)
        self.assertEqual(second["status"], "no_visible_cpu_calls")
        self.assertEqual(result["llama_cpu"]["http_wall_union_ms"]["missing"], 1)
        self.assertEqual(result["llama_cpu"]["observed_calls"]["decode"]["wall_ms"]["n"], 1)
        self.cpus[0]["tid"] = 406
        self.assertEqual(self.result()["samples"][0]["llama_cpu"]["launch_decode"]["status"],
                         "no_same_tid_containing_decode")
        self.cpus[0]["tid"] = 404
        self.cpus.append(cpu(11_500_000, 17_000_000))
        first = self.result()["samples"][0]["llama_cpu"]
        self.assertTrue(first["same_tid_call_overlap"])
        self.assertIsNone(first["thread_cpu_sum_ns"])
        self.assertEqual(first["launch_decode"]["status"], "ambiguous_same_tid_containing_decode")

    def test_cpu_coverage_and_boundaries_leave_other_observations_intact(self):
        self.enable_api()
        self.enable_cpu()
        self.cpus = [cpu(10_000_010, 18_000_000)]
        self.assertEqual(self.result()["samples"][0]["llama_cpu"]["status"], "cpu_call_crosses_http_boundary")
        del self.scope["llama_cpu_enabled"]
        self.assertEqual(self.result()["samples"][0]["llama_cpu"]["status"], "cpu_mode_unproved")
        self.scope["llama_cpu_enabled"] = True
        self.footer["cpu_invalid"] = 1
        result = self.result()
        self.assertEqual(result["samples"][0]["llama_cpu"]["status"], "cpu_record_coverage_unproved")
        self.assertEqual(result["samples"][0]["launch_api"]["status"], "matched")
        self.assertEqual(result["attribution_counts"], {"isolated_http_window": 2})

    def test_cpu_only_mode_can_observe_calls_without_guessing_launch_link(self):
        self.enable_cpu()
        self.cpus = [cpu(11_000_000, 18_000_000)]
        first = self.result()["samples"][0]
        self.assertNotIn("launch_api", first)
        self.assertEqual(first["llama_cpu"]["status"], "observed_in_isolated_http_window")
        self.assertEqual(first["llama_cpu"]["launch_decode"]["status"], "launch_api_unproved")


if __name__ == "__main__":
    unittest.main()
