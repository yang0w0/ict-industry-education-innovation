from hashlib import sha256
import json
from pathlib import Path
import tempfile
import unittest

import four_timestamp_report as ts1
from test_planning_defer_trial import cut
from test_rerank_http_timing_report import PID, START_NS, WINDOW_NS, attempt


BASE = 40_000_000_000
TOKEN = "ab" * 16
BOOT = "891f72df-9d63-3b98-9d26-48804b2d1cd0"
GATEWAY = "d" * 64
OWNER = {"pid": 303, "boot_id": BOOT, "time_ns": "time:[1]"}


def stamp(ms):
    return BASE + ms * 1_000_000


def service(event, ms, *, tid=432, **fields):
    return dict(event=event, tid=tid, mono_ns=stamp(ms), **fields)


def request(event, ms, lane, **fields):
    return service(event, ms, lane=lane, ordinal=1, **fields)


def bounds(event, batch, start, end, cpu_start, cpu_end, **fields):
    return dict(event=event, batch_id=batch, tid=432, start_ns=stamp(start), end_ns=stamp(end),
                cpu_start_ns=cpu_start * 1_000_000, cpu_end_ns=cpu_end * 1_000_000, **fields)


def api(batch, start, end, cpu_start, cpu_end, correlation, api_name, api_class="launch"):
    return bounds("ts1_api", batch, start, end, cpu_start, cpu_end, correlation=correlation,
                  kind="runtime", api=api_name, result=0, **{"class": api_class})


def kernel(correlation, start, end, queued, submit, graph=0, node=0):
    return dict(event="kernel", correlation=correlation, start_ns=stamp(start), end_ns=stamp(end),
                queued_ns=stamp(queued), submitted_ns=stamp(submit), graph_id=graph, graph_node_id=node,
                device=0, context=1, stream=2)


class FourTimestampReportTest(unittest.TestCase):
    def setUp(self):
        self.case = Path(self.enterContext(tempfile.TemporaryDirectory()))
        config = b"cache: {l3: {reranker: {endpoint: 'http://127.0.0.1:18193/v1/rerank'}}}\n"
        (self.case / "gateway.yaml").write_bytes(config)
        self.scope = dict(schema=ts1.SCHEMA, run_token=TOKEN, gateway_pid=PID, server_pid=OWNER["pid"],
                          boot_id=BOOT, time_ns=OWNER["time_ns"], gateway_sha256=GATEWAY,
                          gateway_config_sha256=sha256(config).hexdigest(),
                          gateway_process_start_time_seconds=str(START_NS // 1_000_000_000),
                          start_mono_ns=stamp(0), end_mono_ns=stamp(95), max_bytes=ts1.CAP_CUPTI, server_max_bytes=ts1.CAP_SERVER,
                          instrumented_server_sha256="e" * 64, ingress_exclusive=True,
                          server_idle_at_start=True, server_idle_at_end=True)
        self.server_start = dict(event="start", version=1, scope=TOKEN, max_bytes=ts1.CAP_SERVER, correlation_bridge=True, **OWNER)
        self.server_end = dict(event="end", version=1, scope=TOKEN, pid=OWNER["pid"], max_bytes=ts1.CAP_SERVER,
                               dropped=0, error=False, truncated=False)
        self.cupti_start = dict(event="start", run_token=TOKEN, cupti_version=26, clock_step_guard=True,
                                ts1_requested=True, ts1_enabled=True, latency_enabled=True, max_bytes=ts1.CAP_CUPTI, **OWNER)
        self.cupti_end = dict(event="end", max_bytes=ts1.CAP_CUPTI, dropped=0, invalid=0, ts1_invalid=0,
                              flush_errors=0, error=False, truncated=False, clock_step=False)
        self.gateway = [dict(msg="rerank_http_timing_start", version=1, pid=PID,
                             process_start_time_seconds=START_NS // 1_000_000_000),
                        dict(msg="rerank_ts1_start", version=1, pid=PID, scope=TOKEN),
                        attempt(1, start_ns=WINDOW_NS + 2_000_000, elapsed=49_000_000),
                        attempt(1, lane="background", start_ns=WINDOW_NS + 9_000_000, elapsed=43_000_000)]
        self.anchors = [dict(event="clock", mono_before_ns=stamp(m) - 80, cupti_ns=stamp(m),
                             wall_ns=WINDOW_NS + m * 1_000_000, mono_after_ns=stamp(m) + 80) for m in (-2, 40, 100)]
        self.batch_launches = [bounds("ts1_batch", 9, 3, 26, 1, 13, api_count=3),
                               bounds("ts1_batch", 10, 29, 46, 13, 26, api_count=1)]
        self.apis = [api(9, 6, 9, 2, 5, 800, "cudaLaunchKernel"),
                     api(9, 11, 22, 6, 10, 801, "cudaStreamSynchronize", "sync"),
                     api(9, 13, 20, 7, 9, 802, "cuEventSynchronize", "sync"),
                     api(10, 32, 39, 15, 19, 803, "cudaGraphLaunch")]
        self.kernels = [kernel(800, 10, 21, 7, 8), kernel(803, 37, 41, 33, 35, 19, 20),
                        kernel(803, 39, 42, 34, 35, 19, 21)]
        self.phases = []
        self.server = [service("batch_start", 4, batch=9, tokens=465, complete=True, correlation=True,
                               members=[dict(task=99, slot=0, tokens=465)]),
                       service("batch_end", 25, batch=9, result=0, thread_cpu_ns=11_000_000),
                       service("batch_start", 30, batch=10, tokens=8, complete=True, correlation=True,
                               members=[dict(task=101, slot=2, tokens=3), dict(task=201, slot=3, tokens=5)]),
                       service("batch_end", 45, batch=10, result=0, thread_cpu_ns=12_000_000)]
        for lane, body, enqueue, task in (("lookup", 4, 10, 101), ("background", 11, 16, 201)):
            self.server.extend([
                request("body", body, lane), request("documents", body + 1, lane, count=1),
                request("tokenize", enqueue - 1, lane, task=task, doc=0, tokens=3, start_ns=stamp(body + 1),
                        end_ns=stamp(enqueue - 1), thread_cpu_ns=1_000_000),
                request("enqueue", enqueue, lane, task=task, doc=0, active_batch=9),
                service("dequeue", 27, task=task), service("assigned", 28, task=task, slot=2 if lane == "lookup" else 3),
                service("task_terminal", 46, task=task, status="completed"),
                request("http_terminal", 49, lane, status="completed", status_code=200),
            ])
        self.write("manifest.json", dict(gateway_sha256=GATEWAY, role="G", start_unix=WINDOW_NS // 1_000_000_000))
        self.write("native-result.json", dict(returncode=0, error=None, cleanup_alive=[]))
        self.write("analysis.json", dict(native_summary=dict(is_complete=True, was_cancelled=False),
                                         counts=dict(requests=2, native_raw_records=2, native_metric_records=2)))
        self.write("planning-residents.json", dict(gateway_env={"ROUTECACHE_RERANK_HTTP_TIMING": "1"}))
        cut(self.case, "before", 0, 0)
        cut(self.case, "after", 1, 1)

    def write(self, name, value):
        (self.case / name).write_text(json.dumps(value), encoding="utf-8")

    def lines(self, name, rows):
        (self.case / name).write_bytes(b"".join((json.dumps(row) + "\n").encode() for row in rows))

    def result(self):
        self.write("scope.json", self.scope)
        self.lines("gateway.log", self.gateway)
        self.lines("server.jsonl", [self.server_start, *sorted(self.server, key=lambda row: row["mono_ns"]), self.server_end])
        cupti_end = dict(ts1_batch_count=len(self.batch_launches), ts1_api_count=len(self.apis)) | self.cupti_end
        compact = [{"event": "ts1_api", "v": [row[field] for field in ts1.API_FIELDS]} for row in self.apis]
        self.lines("cupti.jsonl", [self.cupti_start, *self.anchors, *self.batch_launches, *compact, *self.phases,
                                  *self.kernels, cupti_end])
        return ts1.report(self.case, self.case / "server.jsonl", self.case / "cupti.jsonl", self.case / "scope.json")

    def repaired(self):
        self.scope["collector_revision"] = 2
        self.server_end.update(dict.fromkeys((*ts1.SERVER_DROP_FIELDS, *ts1.SERVER_CPU_FIELDS.values()), 0))
        for row in self.server:
            if row["event"] in ts1.SERVER_CPU_FIELDS:
                row["thread_cpu_status"] = "observed"
        self.cupti_start.update(ts1.CUPTI_ACTIVITY_CONFIG)
        self.cupti_end["ts1_activity"] = dict.fromkeys((*ts1.CUPTI_ACTIVITY_ERRORS, *ts1.CUPTI_ACTIVITY_COUNTS), 0) | {
            "host_peak": 3, "host_requests": 4, "host_completed": 4, "normal_flushes": 1, "normal_flush_max_ns": 25,
        }

    def host_phases(self):
        self.repaired()
        self.scope.update(host_phase_revision=1, host_phase_abi_sha256=ts1.HOST_PHASE_ABI_SHA256)
        self.cupti_start.update(ts1_host_phase_version=1, ts1_host_phase_requested=True,
                                ts1_host_phase_supported=True, ts1_host_phase_enabled=True, ts1_host_phase_reset=False)
        for phase, start, end, cpu_start, cpu_end in (("graph_build", 4, 14, 1, 8), ("graph_alloc", 8, 10, 4, 6),
                                                       ("input_binding", 22, 23, 10, 11),
                                                       ("graph_compute_async", 16, 24, 8, 12)):
            row = bounds("ts1_host_phase", 9, start, end, cpu_start, cpu_end, phase=phase)
            self.phases.append({"event": "ts1_host_phase", "v": [row[field] for field in ts1.HOST_PHASE_FIELDS]})
        self.cupti_end.update(ts1_host_phase_count=len(self.phases), ts1_host_phase_invalid=0, ts1_host_phase_cpu_missing=0)
        self.batch_launches[0]["host_phase_count"] = len(self.phases)
        self.batch_launches[1]["host_phase_count"] = 0

    def test_overlapping_lookup_and_background_join_same_batch_by_exact_ids(self):
        result = self.result()
        self.assertTrue(all(result["checks"].values()), result)
        for row in result["requests"]:
            self.assertEqual(row["ordinal"], 1)
            self.assertEqual(row["first_batch_id"], 10)
            self.assertEqual(row["first_submitted_ns"], stamp(35))
            self.assertEqual(row["first_kernel_ns"], stamp(37))
            self.assertEqual(row["first_kernel_correlation"], 803)
            self.assertEqual(row["first_kernel_submitted_to_start_ns"], 2_000_000)
            self.assertEqual(row["tasks"][0]["blocking_batch"]["batch_id"], 9)
        lookup = result["requests"][0]
        self.assertEqual(lookup["body_to_enqueue_ns"], 6_000_000)
        self.assertEqual(lookup["enqueue_to_first_batch_ns"], 20_000_000)
        self.assertEqual(lookup["tasks"][0]["blocking_batch"]["lower_bound_ns"], 15_000_000)
        self.assertEqual(len(lookup["tasks"][0]["tokenize"]), 1)
        prior = result["blocking_batches"][9]["cuda_split"]
        self.assertEqual(prior["cuda_sync_observed"], dict(calls=2, wall_union_ns=11_000_000, thread_cpu_union_ns=4_000_000))
        self.assertEqual(prior["unclassified_thread_cpu_ns"], 4_000_000)
        self.assertEqual(prior["unclassified_wall_ns"], 7_000_000)
        self.assertEqual(prior["submitted_to_kernel_observed_union_ns"], 2_000_000)
        self.assertEqual(prior["queued_to_submitted_observed_union_ns"], 1_000_000)

    def test_no_submitted_timestamp_does_not_substitute_api_return(self):
        self.kernels[1]["submitted_ns"] = None
        sample = self.result()["requests"][0]
        self.assertEqual(sample["first_kernel_ns"], stamp(37))
        self.assertIsNone(sample["first_submitted_ns"])
        self.assertIsNone(sample["first_kernel_submitted_to_start_ns"])

    def test_graph_prepare_union_keeps_nested_work_and_kernel_correlation_distinct(self):
        self.apis += [api(9, 10, 16, 5, 8, 800, "cudaGraphInstantiate", "graph_prepare"),
                      api(9, 12, 15, 7, 8, 804, "cudaGraphExecUpdate", "graph_prepare")]
        self.batch_launches[0]["api_count"] += 2
        prior = self.result()["blocking_batches"][9]["cuda_split"]
        self.assertEqual(prior["cuda_graph_prepare_observed"],
                         dict(calls=2, wall_union_ns=6_000_000, thread_cpu_union_ns=3_000_000))
        self.assertEqual(prior["cuda_host_union"],
                         dict(calls=5, wall_union_ns=15_000_000, thread_cpu_union_ns=8_000_000))
        self.assertEqual(prior["unclassified_thread_cpu_ns"], 3_000_000)
        self.assertEqual(prior["unclassified_wall_ns"], 6_000_000)
        self.assertEqual(prior["first_kernel_correlation"], 800)

    def test_ambiguous_graph_correlation_keeps_service_chronology(self):
        self.apis.append(api(10, 33, 37, 16, 18, 803, "cuGraphLaunch"))
        self.batch_launches[1]["api_count"] += 1
        result = self.result()
        sample = result["requests"][0]
        self.assertEqual(sample["first_batch_id"], 10)
        self.assertIsNone(sample["first_kernel_ns"])
        self.assertEqual(result["integrity"]["cuda_join"]["unbound_kernel_rows"], 2)

    def test_nested_runtime_driver_pairs_use_the_same_exact_launch(self):
        self.repaired()
        self.apis += [api(9, 7, 8, 3, 4, 800, "cuLaunchKernel") | {"kind": "driver"},
                      api(10, 33, 38, 16, 18, 803, "cuGraphLaunch") | {"kind": "driver"}]
        for row in self.batch_launches:
            row["api_count"] += 1
        result = self.result()
        self.assertTrue(all(result["checks"].values()))
        self.assertEqual(result["coverage"]["first_submitted_ns"], dict(observed=2, expected=2))
        self.assertEqual(result["integrity"]["cuda_join"]["nested_launch_correlations"], 2)
        self.assertEqual(result["integrity"]["cuda_join"]["nested_launch_kernel_rows"], 3)
        self.assertEqual(result["blocking_batches"][9]["cuda_split"]["cuda_launch_api_observed"],
                         dict(calls=2, wall_union_ns=3_000_000, thread_cpu_union_ns=3_000_000))

    def test_non_nested_or_different_driver_operations_remain_ambiguous(self):
        self.repaired()
        self.batch_launches[1]["api_count"] += 1
        self.apis.append(api(10, 30, 38, 16, 18, 803, "cuGraphLaunch") | {"kind": "driver"})
        result = self.result()
        self.assertIsNone(result["requests"][0]["submitted_kernel_example"])
        self.apis[-1].update(start_ns=stamp(33), api="cuLaunchKernel")
        result = self.result()
        self.assertIsNone(result["requests"][0]["submitted_kernel_example"])

    def test_invalid_cuda_trace_does_not_erase_server_or_http_witness(self):
        self.cupti_end["truncated"] = True
        result = self.result()
        self.assertTrue(result["http"]["full_attempt_coverage"])
        self.assertFalse(result["checks"]["cupti_trace_bound"])
        self.assertEqual(result["coverage"]["batch_start_ns"], dict(observed=2, expected=2))
        self.assertEqual(result["coverage"]["first_submitted_ns"], dict(observed=0, expected=2))
        self.assertIsNone(result["blocking_batches"][9]["cuda_split"])

    def test_uncounted_api_cannot_support_a_complete_sync_union(self):
        self.batch_launches[0]["api_count"] += 1
        result = self.result()
        self.assertEqual(result["coverage"]["blocking_batch_cuda_split"], dict(observed=0, expected=1))

    def test_forged_footer_population_preserves_http_and_rejects_cuda(self):
        self.cupti_end["ts1_api_count"] = 1000
        result = self.result()
        self.assertTrue(result["checks"]["server_trace_bound"])
        self.assertFalse(result["checks"]["cupti_trace_bound"])
        self.assertEqual(result["integrity"]["cupti"]["mismatched_footer_counts"], 1)
        self.assertFalse(result["formal_acceptance"])

    def test_incomplete_task_paths_are_unknown_and_cancellation_is_retained(self):
        next(row for row in self.server if row["event"] == "documents" and row["lane"] == "lookup")["count"] = 2
        next(row for row in self.server if row["event"] == "http_terminal" and row["lane"] == "lookup").update(status="canceled", status_code=499)
        self.gateway[2]["status"] = "canceled"
        first, second = self.result()["requests"]
        self.assertEqual(first["status"], "enqueue_unproved")
        self.assertEqual(first["http_status"], "canceled")
        self.assertEqual(first["server_terminal"]["status"], "canceled")
        self.assertEqual(second["first_batch_id"], 10)

    def test_nearby_batch_without_explicit_queue_witness_is_never_a_blocker(self):
        next(row for row in self.server if row["event"] == "enqueue" and row["lane"] == "lookup")["active_batch"] = 0
        result = self.result()
        self.assertNotIn("blocking_batch", result["requests"][0]["tasks"][0])
        self.assertEqual(result["requests"][1]["tasks"][0]["blocking_batch"]["batch_id"], 9)

    def test_dequeue_and_slot_membership_are_checked(self):
        next(row for row in self.server if row["event"] == "dequeue" and row["task"] == 101)["mono_ns"] = stamp(24)
        next(row for row in self.server if row["event"] == "assigned" and row["task"] == 201)["slot"] = 7
        first, second = self.result()["requests"]
        self.assertEqual(first["first_batch_id"], 10)
        self.assertNotIn("blocking_batch", first["tasks"][0])
        self.assertEqual(second["status"], "batch_unproved")

    def test_unpaired_batch_retains_enqueue_but_no_first_batch_guess(self):
        self.server = [row for row in self.server if not (row["event"] == "batch_end" and row["batch"] == 9)]
        result = self.result()
        self.assertTrue(result["integrity"]["server_unpaired_batches"])
        self.assertEqual(result["coverage"]["enqueue_ns"], dict(observed=2, expected=2))
        self.assertEqual(result["coverage"]["batch_start_ns"], dict(observed=0, expected=2))

    def test_repaired_unavailable_cpu_keeps_decode_wall_and_device_correlation(self):
        self.repaired()
        for row in self.server:
            if row["event"] in ts1.SERVER_CPU_FIELDS:
                row.update(thread_cpu_status="exceeds_wall", thread_cpu_ns=None)
                self.server_end[ts1.SERVER_CPU_FIELDS[row["event"]]] += 1
        # Brackets and callbacks sample an independent CPU clock. A one-ns excess
        # invalidates the affected CPU union without invalidating wall or ownership.
        self.batch_launches[0]["cpu_end_ns"] = 24_000_001
        self.apis[1]["cpu_end_ns"] = 17_000_001
        result = self.result()
        self.assertTrue(all(result["checks"].values()))
        self.assertEqual(result["coverage"]["first_submitted_ns"], dict(observed=2, expected=2))
        self.assertEqual(result["coverage"]["blocking_batch_thread_cpu"], dict(observed=0, expected=1))
        self.assertEqual(result["integrity"]["cuda_join"]["wrapper_cpu_unobserved"], 1)
        self.assertEqual(result["integrity"]["cuda_join"]["api_cpu_unobserved"], 1)
        prior = result["blocking_batches"][9]
        self.assertEqual(prior["wall_ns"], 21_000_000)
        self.assertIsNone(prior["cpu_ns"])
        self.assertEqual(prior["cuda_split"]["cuda_sync_observed"],
                         dict(calls=2, wall_union_ns=11_000_000, thread_cpu_union_ns=None))
        self.assertEqual(prior["cuda_split"]["unclassified_wall_ns"], 7_000_000)
        self.assertIsNone(prior["cuda_split"]["unclassified_thread_cpu_ns"])
        self.assertIsNone(result["requests"][0]["tasks"][0]["tokenize"][0]["thread_cpu_ns"])

    def test_repaired_reports_require_bound_scope_and_both_diagnostic_witnesses(self):
        self.repaired()
        del self.scope["collector_revision"]
        result = self.result()
        self.assertTrue(result["checks"]["gateway_bound"])
        self.assertFalse(result["checks"]["server_trace_bound"])
        self.assertFalse(result["checks"]["cupti_trace_bound"])
        self.assertEqual(result["integrity"]["server"]["collector_revision_unbound"], 1)
        self.scope["collector_revision"] = 2
        del self.server_end["batch_cpu_missing"]
        result = self.result()
        self.assertFalse(result["checks"]["server_trace_bound"])
        self.assertEqual(result["integrity"]["server"]["server_diagnostics_incomplete"], 1)

    def test_repaired_footer_cpu_counts_and_status_are_audited(self):
        self.repaired()
        self.server_end["batch_cpu_missing"] = 1
        result = self.result()
        self.assertFalse(result["checks"]["server_trace_bound"])
        self.assertEqual(result["integrity"]["server"]["server_cpu_counts_mismatch"], 1)
        self.server_end["batch_cpu_missing"] = 0
        self.server[1]["thread_cpu_ns"] = 22_000_000
        result = self.result()
        self.assertFalse(result["checks"]["server_trace_bound"])
        self.assertEqual(result["integrity"]["server"]["invalid_server_cpu_observation"], 1)

    def test_repaired_loss_and_orphaned_cuda_structure_fail_closed(self):
        self.repaired()
        self.cupti_end["ts1_activity"]["host_rejected"] = 1
        result = self.result()
        self.assertTrue(result["checks"]["server_trace_bound"])
        self.assertFalse(result["checks"]["cupti_trace_bound"])
        self.assertEqual(result["integrity"]["cupti"]["cupti_activity_loss"], 1)
        self.cupti_end["ts1_activity"]["host_rejected"] = 0
        self.batch_launches.pop()
        result = self.result()
        self.assertFalse(result["checks"]["cupti_trace_bound"])
        self.assertEqual(result["integrity"]["cupti"]["missing_batch_wrappers"], 1)
        self.assertEqual(result["coverage"]["batch_start_ns"], dict(observed=2, expected=2))
        self.assertEqual(result["coverage"]["first_submitted_ns"], dict(observed=0, expected=2))

    def test_incomplete_warm_batch_blocks_strict_cuda_but_keeps_owned_attempt_wall(self):
        self.repaired()
        self.server += [service("batch_start", -2, batch=8, tokens=2, complete=False, correlation=True,
                                members=[]),
                        service("batch_end", -1, batch=8, result=0, thread_cpu_ns=None, thread_cpu_status="unavailable")]
        self.server_end["batch_cpu_missing"] = 1
        self.batch_launches.append(bounds("ts1_batch", 8, -2, -1, 1, 2, api_count=0))
        result = self.result()
        self.assertFalse(result["checks"]["server_trace_bound"])
        self.assertFalse(result["checks"]["cupti_trace_bound"])
        self.assertEqual(result["integrity"]["server"]["incomplete_server_batch_membership"], 1)
        self.assertEqual(result["coverage"]["batch_start_ns"], dict(observed=2, expected=2))
        self.server[-2]["mono_ns"], self.server[-1]["mono_ns"] = stamp(20), stamp(21)
        result = self.result()
        self.assertEqual(result["coverage"]["batch_start_ns"], dict(observed=0, expected=2))
        self.assertEqual(result["coverage"]["enqueue_ns"], dict(observed=2, expected=2))

    def test_individual_real_kernel_submission_survives_unproven_first_submission(self):
        self.repaired()
        self.kernels.append(kernel(900, 60, 65, 55, 56, 71, 15) | {"submitted_ns": None})
        result = self.result()
        self.assertTrue(all(result["checks"].values()))
        sample = result["requests"][0]
        self.assertIsNone(sample["first_submitted_ns"])
        self.assertEqual(sample["submitted_rows_in_first_batch"], 2)
        self.assertEqual(sample["submitted_kernel_example"]["correlation"], 803)
        self.assertEqual(sample["submitted_kernel_example"]["submitted_to_start_ns"], 2_000_000)

    def test_host_phases_intersect_cuda_without_double_counting_residual(self):
        self.host_phases()
        result = self.result()
        self.assertTrue(all(result["checks"].values()))
        prior = result["blocking_batches"][9]["cuda_split"]
        self.assertEqual(prior["host_phases_observed"]["graph_build"],
                         dict(calls=1, wall_union_ns=10_000_000, thread_cpu_union_ns=7_000_000))
        self.assertEqual(prior["host_phase_union"], dict(calls=4, wall_union_ns=18_000_000, thread_cpu_union_ns=11_000_000))
        self.assertEqual(prior["host_phase_cuda_overlap"]["all"]["all"],
                         dict(wall_intersection_ns=12_000_000, thread_cpu_intersection_ns=7_000_000))
        self.assertEqual(prior["host_phase_cuda_overlap"]["launch_api"]["by_phase"]["graph_alloc"],
                         dict(wall_intersection_ns=1_000_000, thread_cpu_intersection_ns=1_000_000))
        self.assertEqual(prior["cuda_and_host_union"], dict(calls=7, wall_union_ns=20_000_000, thread_cpu_union_ns=11_000_000))
        self.assertEqual(prior["unclassified_wall_ns"], 1_000_000)
        self.assertEqual(prior["unclassified_thread_cpu_ns"], 0)
        self.assertEqual(result["host_phases"]["coverage"]["graph_build"],
                         dict(batches=1, expected_batches=2, calls=1, thread_cpu_observed_calls=1))
        self.assertEqual(result["host_phases"]["coverage"]["graph_reset"]["calls"], 0)

    def test_missing_host_phase_cpu_only_withholds_related_cpu_metrics(self):
        self.host_phases()
        self.phases[1]["v"][5:] = [None, None]
        self.cupti_end["ts1_host_phase_cpu_missing"] = 1
        result = self.result()
        self.assertTrue(all(result["checks"].values()))
        prior = result["blocking_batches"][9]["cuda_split"]
        self.assertEqual(prior["host_phases_observed"]["graph_alloc"],
                         dict(calls=1, wall_union_ns=2_000_000, thread_cpu_union_ns=None))
        self.assertIsNone(prior["host_phase_union"]["thread_cpu_union_ns"])
        self.assertIsNone(prior["host_phase_cuda_overlap"]["launch_api"]["by_phase"]["graph_alloc"]["thread_cpu_intersection_ns"])
        self.assertEqual(prior["host_phase_cuda_overlap"]["launch_api"]["by_phase"]["graph_build"]["thread_cpu_intersection_ns"],
                         3_000_000)
        self.assertEqual(prior["unclassified_wall_ns"], 1_000_000)
        self.assertIsNone(prior["unclassified_thread_cpu_ns"])
        self.assertEqual(result["coverage"]["first_submitted_ns"], dict(observed=2, expected=2))
        self.cupti_end["ts1_host_phase_cpu_missing"] = 0
        result = self.result()
        self.assertEqual(result["host_phases"]["errors"]["host_phase_cpu_count_mismatch"], 1)
        self.assertTrue(result["checks"]["cupti_trace_bound"])

    def test_mismatched_host_phase_count_or_tid_preserves_base_cuda_proof(self):
        self.host_phases()
        self.batch_launches[0]["host_phase_count"] += 1
        result = self.result()
        self.assertTrue(result["checks"]["cupti_trace_bound"])
        self.assertFalse(result["checks"]["host_phase_trace_bound"])
        self.assertEqual(result["host_phases"]["errors"]["host_phase_batch_count_mismatch"], 1)
        self.batch_launches[0]["host_phase_count"] -= 1
        self.phases[0]["v"][1] += 1
        result = self.result()
        self.assertEqual(result["host_phases"]["errors"]["host_phase_outside_owned_decode"], 1)
        self.assertEqual(result["coverage"]["first_submitted_ns"], dict(observed=2, expected=2))
        self.assertNotIn("host_phases_observed", result["blocking_batches"][9]["cuda_split"])

    def test_optional_reset_capability_and_malformed_rows_are_phase_only(self):
        self.host_phases()
        self.phases[0]["v"][2] = "graph_reset"
        result = self.result()
        self.assertEqual(result["host_phases"]["errors"]["malformed_host_phase"], 1)
        self.cupti_start["ts1_host_phase_reset"] = True
        result = self.result()
        self.assertTrue(result["checks"]["host_phase_trace_bound"])
        self.assertEqual(result["host_phases"]["coverage"]["graph_reset"]["calls"], 1)
        self.phases[0]["v"].pop()
        result = self.result()
        self.assertTrue(result["checks"]["cupti_trace_bound"])
        self.assertFalse(result["checks"]["host_phase_trace_bound"])


if __name__ == "__main__":
    unittest.main()
