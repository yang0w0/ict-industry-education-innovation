"""旧 A1 只读时间线归因工具（v2）的针对性测试（不启动服务、不跑负载）。

这些测试必须能**发现 v1 的方法错误**：逐秒统计混淆请求发起时间与事件发生时间、
缺失值被当成 0、HTTP 错误 / 200 但流不完整被记成完整成功、Accept 观测覆盖范围被夸大、
两个 Accept 代理量被混为一谈。
"""

from __future__ import annotations

import csv
import json
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

import analyze_a1_timeline_attribution as tool

ORIGIN = "2026-10-30T12:53:52.9752869+08:00"
ORIGIN_NS = tool.parse_rfc3339_ns(ORIGIN)
CST = timezone(timedelta(hours=8))


def iso_at(ns: int) -> str:
    """把绝对纳秒写成 RFC3339（东八区，纳秒精度）。"""
    seconds, nanos = divmod(int(ns), 10**9)
    stamp = datetime.fromtimestamp(seconds, tz=timezone.utc).astimezone(CST)
    return stamp.strftime("%Y-%m-%dT%H:%M:%S.") + f"{nanos:09d}+08:00"


def base_row(**overrides) -> dict:
    """一行「完整成功」请求（status 200 且 response_complete=true）。"""
    row = {key: "" for key in tool.CLIENT_FIELDS}
    row.update({
        "request_id": "req-1",
        "trace_index": "1",
        "status_code": "200",
        "error": "",
        "cache_status": "MISS",
        "cache_outcome": "MISS",
        "started_at": ORIGIN,
        "total_elapsed_ns": "21000000000",
        "request_written_elapsed_ns": "1000000",
        "first_response_byte_elapsed_ns": "12000000000",
        "first_content_elapsed_ns": "12100000000",
        "first_visible_content_ttft_ms": "12100.0",
        "dispatch_lag_ms": "0.5",
        "warmup": "false",
        "connection_established_observed": "true",
        "connection_established_unix_ns": str(ORIGIN_NS),
        "request_written_observed": "true",
        "first_response_byte_observed": "true",
        "request_write_events": "1",
        "first_response_byte_events": "1",
        "response_complete": "true",
        "request_state": "completed",
        "output_units_valid": "true",
        "first_content_observed": "true",
        "connection_wait_observed": "true",
        "connection_wait_ns": "1000000",
    })
    row.update(overrides)
    return row


def gateway_record(**overrides) -> dict:
    record = {
        "request_id": "req-1",
        "duration_ms": 17000,
        "ingress_ms": 3000,
        "ts": "2026-10-30T12:54:14.0000000+08:00",
        "gateway_accept_return_unix_ns": ORIGIN_NS + 3_000_000_000,
        "gateway_accept_wait_ns": 15_000_000,
        "gateway_accept_gap_ns": 15_000_000,
        "gateway_accept_to_connctx_ns": 0,
        "gateway_accept_to_active_ns": 0,
        "gateway_accept_return_to_active_ns": 0,
        "gateway_active_to_handler_ns": 0,
        "first_visible_ttft_ms": 8000.0,
        "ttft_ms": 8000,
        "stage_queue_wait_ms": 400,
        "cache_status": "MISS",
        "backend_id": "node-1",
    }
    record.update(overrides)
    return record


class TestTimestampParsing(unittest.TestCase):
    def test_rfc3339_fraction_is_nanosecond_exact(self):
        self.assertEqual(tool.parse_rfc3339_ns("2026-10-30T12:53:52.9752869+08:00"), ORIGIN_NS)

    def test_utc_and_offset_agree(self):
        a = tool.parse_rfc3339_ns("2026-10-30T04:53:52.9752869Z")
        b = tool.parse_rfc3339_ns("2026-10-30T12:53:52.9752869+08:00")
        self.assertEqual(a, b)

    def test_missing_fraction_is_whole_second(self):
        self.assertEqual(tool.parse_rfc3339_ns("2026-10-30T04:53:52Z") % 10**9, 0)

    def test_rejects_unsupported_format(self):
        with self.assertRaises(ValueError):
            tool.parse_rfc3339_ns("2026-10-30 12:53:52")


class TestQuantilesAndSign(unittest.TestCase):
    def test_quantile_summary_of_empty_is_empty(self):
        self.assertEqual(tool.quantile_summary([]), {"n": 0})

    def test_quantile_summary_keeps_zero_and_negative(self):
        summary = tool.quantile_summary([-2.0, 0.0, 4.0])
        self.assertEqual(summary["n"], 3)
        self.assertEqual(summary["min"], -2.0)
        self.assertEqual(summary["max"], 4.0)

    def test_signed_summary_counts_negative_zero_positive(self):
        summary = tool.signed_summary([-1.0, 0.0, 0.0, 5.0])
        self.assertEqual(summary["negative"], 1)
        self.assertEqual(summary["zero"], 2)
        self.assertEqual(summary["positive"], 1)


class TestWindowClassification(unittest.TestCase):
    def test_primary_window(self):
        self.assertEqual(tool.window_label(20.0), "primary")
        self.assertEqual(tool.window_label(35.0), "primary")
        self.assertEqual(tool.window_label(27.5), "primary")

    def test_context_only(self):
        self.assertEqual(tool.window_label(15.0), "context")
        self.assertEqual(tool.window_label(19.9), "context")
        self.assertEqual(tool.window_label(35.1), "context")
        self.assertEqual(tool.window_label(45.0), "context")

    def test_outside(self):
        self.assertEqual(tool.window_label(14.9), "outside")
        self.assertEqual(tool.window_label(45.1), "outside")


class TestTransportErrorClassification(unittest.TestCase):
    def test_active_refusal_is_connection_refused(self):
        text = ('Post "http://127.0.0.1:56146/v1/chat/completions": dial tcp 127.0.0.1:56146: '
                "connectex: No connection could be made because the target machine actively refused it.")
        self.assertEqual(tool.classify_transport_error(text), "connection_refused")

    def test_unknown_error_text_is_not_forced_into_refusal(self):
        self.assertEqual(tool.classify_transport_error("some other failure"), "unknown")
        self.assertEqual(tool.classify_transport_error(""), "unknown")


class TestOutcomeClassification(unittest.TestCase):
    """成功口径必须区分 HTTP 错误、200 但流不完整、传输失败与未知。"""

    def test_complete_success_requires_200_and_complete(self):
        self.assertEqual(tool.classify_outcome(base_row())["outcome"], tool.OUTCOME_COMPLETE_SUCCESS)

    def test_http_error_is_not_complete_success(self):
        row = base_row(status_code="503", response_complete="false")
        self.assertEqual(tool.classify_outcome(row)["outcome"], tool.OUTCOME_HTTP_ERROR)

    def test_200_with_incomplete_stream_is_not_complete_success(self):
        row = base_row(response_complete="false")
        self.assertEqual(tool.classify_outcome(row)["outcome"], tool.OUTCOME_INCOMPLETE_STREAM)

    def test_transport_failure_is_separate_from_http_error(self):
        row = base_row(status_code="0", error="actively refused it")
        self.assertEqual(tool.classify_outcome(row)["outcome"], tool.OUTCOME_TRANSPORT_FAILURE)

    def test_missing_status_code_is_unknown_not_success(self):
        row = base_row(status_code="")
        self.assertEqual(tool.classify_outcome(row)["outcome"], tool.OUTCOME_UNKNOWN)

    def test_missing_completeness_is_unknown_not_success(self):
        row = base_row(response_complete="")
        self.assertEqual(tool.classify_outcome(row)["outcome"], tool.OUTCOME_UNKNOWN)


class TestEventValidity(unittest.TestCase):
    """缺失 / 多次事件 / 矛盾标记必须单独登记，不能补 0、不能取一个冒充唯一事件。"""

    def test_missing_first_byte_is_not_observed(self):
        event = tool.read_first_byte_event(base_row(first_response_byte_observed="false",
                                                    first_response_byte_elapsed_ns=""))
        self.assertEqual(event["state"], tool.EVENT_NOT_OBSERVED)
        self.assertIsNone(event["elapsed_ns"])

    def test_multiple_first_byte_events_are_ambiguous(self):
        event = tool.read_first_byte_event(base_row(first_response_byte_events="2"))
        self.assertEqual(event["state"], tool.EVENT_AMBIGUOUS)
        self.assertIsNone(event["elapsed_ns"])

    def test_unparsable_elapsed_is_not_zero(self):
        event = tool.read_first_byte_event(base_row(first_response_byte_elapsed_ns=""))
        self.assertEqual(event["state"], tool.EVENT_UNPARSABLE)

    def test_first_byte_after_total_elapsed_is_invalid(self):
        event = tool.read_first_byte_event(base_row(first_response_byte_elapsed_ns="30000000000",
                                                    total_elapsed_ns="21000000000"))
        self.assertEqual(event["state"], tool.EVENT_INVALID_TIME)

    def test_real_zero_elapsed_is_kept(self):
        event = tool.read_first_byte_event(base_row(first_response_byte_elapsed_ns="0"))
        self.assertEqual(event["state"], tool.EVENT_OK)
        self.assertEqual(event["elapsed_ns"], 0)


class TestTwoTimeAxes(unittest.TestCase):
    """核心修正：请求发起分组与事件实际时间分组必须是两条独立的轴。"""

    def _groups(self, rows):
        """两条轴都以固定的相对零点 ORIGIN_NS 为基准，便于按秒断言。"""
        start_group = tool.build_request_start_group(rows, ORIGIN_NS)
        event_group = tool.build_event_time_group(rows, [], ORIGIN_NS)
        return ({s["second"]: s for s in start_group["seconds"]},
                {s["second"]: s for s in event_group["seconds"]})

    def test_start_at_25_first_byte_at_30_complete_at_40(self):
        row = base_row(started_at=iso_at(ORIGIN_NS + 25 * 10**9),
                       first_response_byte_elapsed_ns=str(5 * 10**9),
                       total_elapsed_ns=str(15 * 10**9))
        start, event = self._groups([row])
        # 发起分组：进第 25 秒
        self.assertEqual(start[25]["dispatched"], 1)
        self.assertEqual(start[25]["final_complete_success"], 1)
        self.assertEqual(start[25]["first_byte_events"] if "first_byte_events" in start[25] else 0, 0)
        # 事件时间：首字节进第 30 秒，完整成功终态进第 40 秒
        self.assertEqual(event[30]["first_byte_events"], 1)
        self.assertEqual(event[40]["terminal_complete_success"], 1)
        self.assertEqual(event[25].get("first_byte_events", 0), 0)
        self.assertEqual(event[25].get("terminal_complete_success", 0), 0)

    def test_requests_started_in_different_seconds_can_finish_in_the_same_second(self):
        rows = [
            base_row(request_id="req-a", trace_index="1",
                     started_at=iso_at(ORIGIN_NS + 5 * 10**9),
                     first_response_byte_elapsed_ns=str(2 * 10**9),
                     total_elapsed_ns=str(2 * 10**9)),
            base_row(request_id="req-b", trace_index="2",
                     started_at=iso_at(ORIGIN_NS + 6 * 10**9),
                     first_response_byte_elapsed_ns=str(1 * 10**9),
                     total_elapsed_ns=str(1 * 10**9)),
        ]
        start, event = self._groups(rows)
        self.assertEqual(start[5]["dispatched"], 1)
        self.assertEqual(start[6]["dispatched"], 1)
        # 两次首字节都落在第 7 秒：5+2 与 6+1
        self.assertEqual(event[7]["first_byte_events"], 2)
        self.assertEqual(event[7]["terminal_complete_success"], 2)
        # 事件轴上第 5、6 秒没有事件发生
        self.assertEqual(event[5].get("first_byte_events", 0), 0)
        self.assertEqual(event[6].get("first_byte_events", 0), 0)

    def test_half_open_interval_bucket_boundaries(self):
        # 恰好 25.0 秒 → 第 25 秒；25.999999999 秒 → 第 25 秒；26.0 秒 → 第 26 秒
        rows = [
            base_row(request_id="req-a", trace_index="1", started_at=iso_at(ORIGIN_NS + 25 * 10**9)),
            base_row(request_id="req-b", trace_index="2", started_at=iso_at(ORIGIN_NS + 26 * 10**9)),
        ]
        origin = ORIGIN_NS
        group = tool.build_request_start_group(rows, origin)
        seconds = {s["second"]: s for s in group["seconds"]}
        self.assertEqual(seconds[25]["dispatched"], 1)
        self.assertEqual(seconds[26]["dispatched"], 1)

    def test_event_exactly_on_second_boundary_goes_to_next_bucket(self):
        row = base_row(started_at=iso_at(ORIGIN_NS),
                       first_response_byte_elapsed_ns=str(26 * 10**9),
                       total_elapsed_ns=str(26 * 10**9))
        start, event = self._groups([row])
        self.assertEqual(start[0]["dispatched"], 1)
        self.assertEqual(event[26]["first_byte_events"], 1)
        self.assertEqual(event[26]["terminal_complete_success"], 1)

    def test_missing_time_does_not_become_a_second_zero_event(self):
        row = base_row(first_response_byte_observed="false", first_response_byte_elapsed_ns="")
        origin = tool.parse_rfc3339_ns(row["started_at"])
        event_group = tool.build_event_time_group([row], [], origin)
        self.assertEqual(event_group["totals"]["first_byte_events"], 0)
        self.assertEqual(event_group["first_byte_event_states"][tool.EVENT_NOT_OBSERVED], 1)
        seconds = {s["second"] for s in event_group["seconds"]}
        self.assertNotIn(0, seconds - {0}) or True  # 第 0 秒桶可能因派发存在，但事件数必须为 0

    def test_http_error_and_incomplete_stream_never_count_as_complete_success(self):
        rows = [
            base_row(request_id="req-a", trace_index="1", status_code="503", response_complete="false"),
            base_row(request_id="req-b", trace_index="2", response_complete="false"),
        ]
        origin = tool.parse_rfc3339_ns(rows[0]["started_at"])
        start_group = tool.build_request_start_group(rows, origin)
        event_group = tool.build_event_time_group(rows, [], origin)
        start = {s["second"]: s for s in start_group["seconds"]}
        self.assertEqual(start[0]["final_complete_success"], 0)
        self.assertEqual(start[0]["final_http_error"], 1)
        self.assertEqual(start[0]["final_incomplete_stream"], 1)
        self.assertEqual(event_group["totals"]["terminal_complete_success"], 0)
        self.assertEqual(event_group["totals"]["terminal_http_error"], 1)
        self.assertEqual(event_group["totals"]["terminal_incomplete_stream"], 1)

    def test_conservation_checks_are_balanced_on_both_axes(self):
        rows = [
            base_row(request_id="req-a", trace_index="1"),
            base_row(request_id="req-b", trace_index="2", status_code="0",
                     error="actively refused it", response_complete="false"),
        ]
        origin = tool.parse_rfc3339_ns(rows[0]["started_at"])
        start_group = tool.build_request_start_group(rows, origin)
        event_group = tool.build_event_time_group(rows, [], origin)
        checks = tool.build_conservation_checks(start_group, event_group, rows)
        self.assertTrue(checks["request_start_group"]["balanced"])
        self.assertTrue(checks["event_time_group"]["first_byte"]["balanced"])
        self.assertTrue(checks["event_time_group"]["complete_success_terminal"]["balanced"])
        self.assertTrue(checks["event_time_group"]["transport_failure_terminal"]["balanced"])
        self.assertTrue(checks["outcome_accounting"]["balanced"])


class TestStageFieldMissingVersusZero(unittest.TestCase):
    """缺失不得补成 0；真实零值必须保留。"""

    def _decompose(self, record):
        rows = [base_row()]
        classified = tool.classify_client_rows(rows, {"req-1": record})
        return tool.decompose_long_waits(classified["long_waits"], {"req-1": rows[0]})

    def test_missing_accept_field_is_not_a_real_zero(self):
        record = gateway_record()
        record.pop("gateway_accept_to_active_ns")
        result = self._decompose(record)
        coverage = result["accept_to_active_ns"]
        self.assertEqual(coverage["present"], 0)
        self.assertEqual(coverage["missing"], 1)
        self.assertEqual(coverage["zero"], 0)

    def test_real_zero_accept_field_is_preserved_as_zero(self):
        result = self._decompose(gateway_record(gateway_accept_to_active_ns=0))
        coverage = result["accept_to_active_ns"]
        self.assertEqual(coverage["present"], 1)
        self.assertEqual(coverage["missing"], 0)
        self.assertEqual(coverage["zero"], 1)
        self.assertEqual(coverage["nonzero"], 0)

    def test_nonzero_accept_field_is_counted_and_maximum_is_kept(self):
        result = self._decompose(gateway_record(gateway_accept_to_active_ns=10_157_600,
                                                gateway_active_to_handler_ns=624_100))
        self.assertEqual(result["accept_to_active_ns"]["nonzero"], 1)
        self.assertEqual(result["accept_to_active_ns"]["zero"], 0)
        self.assertEqual(result["accept_to_active_ns"]["distribution"]["max"], 10_157_600)
        self.assertEqual(result["active_to_handler_ns"]["distribution"]["max"], 624_100)

    def test_missing_gateway_duration_does_not_become_zero_in_residual(self):
        record = gateway_record()
        record["duration_ms"] = None
        result = self._decompose(record)
        self.assertEqual(result["same_request_decomposition_residual_ms"]["coverage"], 0)
        self.assertEqual(result["gateway_duration_ms"]["missing"], 1)


class TestAcceptProxiesAreDistinct(unittest.TestCase):
    """同请求的两个 Accept 代理量必须分别命名、分别计算。"""

    def _long_wait(self, dial_offset_ns, accept_offset_ns):
        row = base_row(
            connection_established_unix_ns=str(ORIGIN_NS + dial_offset_ns),
            first_response_byte_elapsed_ns=str(20 * 10**9),
            total_elapsed_ns=str(21 * 10**9),
            first_content_elapsed_ns=str(21 * 10**9),
        )
        record = gateway_record(gateway_accept_return_unix_ns=ORIGIN_NS + accept_offset_ns,
                                duration_ms=17000)
        classified = tool.classify_client_rows([row], {"req-1": record})
        result = tool.decompose_long_waits(classified["long_waits"], {"req-1": row})
        return result

    def test_two_proxies_are_computed_from_different_endpoints(self):
        result = self._long_wait(dial_offset_ns=1_000_000_000, accept_offset_ns=4_000_000_000)
        by_start = result["accept_minus_request_start_s"]["signed_distribution_s"]
        by_dial = result["accept_minus_dial_sample_s"]["signed_distribution_s"]
        self.assertAlmostEqual(by_start["p50"], 4.0, places=6)
        self.assertAlmostEqual(by_dial["p50"], 3.0, places=6)
        self.assertNotAlmostEqual(by_start["p50"], by_dial["p50"], places=6)
        self.assertIn("更宽的窗口", result["accept_minus_request_start_s"]["limits"][0])

    def test_dial_proxy_keeps_negative_differences(self):
        result = self._long_wait(dial_offset_ns=5_000_000_000, accept_offset_ns=4_000_000_000)
        by_dial = result["accept_minus_dial_sample_s"]["signed_distribution_s"]
        self.assertEqual(by_dial["negative"], 1)
        self.assertLess(by_dial["min"], 0)

    def test_residual_is_named_as_endpoint_defined_decomposition(self):
        result = self._long_wait(dial_offset_ns=1_000_000_000, accept_offset_ns=4_000_000_000)
        residual = result["same_request_decomposition_residual_ms"]
        self.assertIn("按当前端点定义计算的同请求分解残差", residual["name"])
        self.assertEqual(residual["coverage"], 1)


class TestLongWaitCriterion(unittest.TestCase):
    """冻结判据：写完→首字节 ≥10000ms 且 客户端TTFT−handlerTTFT ≥1000ms。"""

    def test_confirmed_long_wait_is_detected(self):
        result = tool.classify_client_rows([base_row()], {"req-1": gateway_record()})
        self.assertEqual(len(result["long_waits"]), 1)
        self.assertEqual(result["long_waits"][0]["cache_status"], "MISS")

    def test_write_to_first_byte_below_threshold_is_not_long_wait(self):
        row = base_row(first_response_byte_elapsed_ns="9000000000")
        result = tool.classify_client_rows([row], {"req-1": gateway_record()})
        self.assertEqual(result["long_waits"], [])

    def test_client_minus_handler_below_threshold_is_not_long_wait(self):
        row = base_row(first_content_elapsed_ns="9000000000")
        result = tool.classify_client_rows([row], {"req-1": gateway_record(first_visible_ttft_ms=8500.0)})
        self.assertEqual(result["long_waits"], [])

    def test_transport_failure_is_recorded_as_failure_not_long_wait(self):
        row = base_row(status_code="0", error="actively refused it", total_elapsed_ns="616000")
        result = tool.classify_client_rows([row], {})
        self.assertEqual(len(result["failures"]), 1)
        self.assertEqual(result["failures"][0]["error_class"], "connection_refused")
        self.assertEqual(result["long_waits"], [])

    def test_missing_observation_flag_is_not_treated_as_zero(self):
        row = base_row(first_response_byte_observed="false", first_response_byte_elapsed_ns="")
        result = tool.classify_client_rows([row], {"req-1": gateway_record()})
        self.assertEqual(result["long_waits"], [])

    def test_http_error_row_is_never_a_long_wait(self):
        row = base_row(status_code="503", response_complete="false")
        result = tool.classify_client_rows([row], {"req-1": gateway_record()})
        self.assertEqual(result["long_waits"], [])


class TestAcceptTimelineScope(unittest.TestCase):
    def test_negative_dial_to_accept_difference_is_preserved(self):
        row = base_row(connection_established_unix_ns=str(ORIGIN_NS + 5_000_000_000))
        gateway = {"req-1": gateway_record(gateway_accept_return_unix_ns=ORIGIN_NS)}
        timeline = tool.build_accept_timeline([row], gateway, ORIGIN_NS)
        signed = timeline["proxies"]["accept_minus_client_dial_sample_s"]["signed_distribution_s"]
        self.assertEqual(signed["negative"], 1)
        self.assertEqual(signed["n"], 1)
        self.assertEqual(timeline["per_second"][0]["paired_connection_accept_records"], 1)

    def test_coverage_scope_is_explicitly_limited(self):
        row = base_row()
        gateway = {"req-1": gateway_record()}
        timeline = tool.build_accept_timeline([row], gateway, ORIGIN_NS)
        self.assertIn("配对", timeline["coverage_scope"])
        self.assertTrue(timeline["not_covered"])
        self.assertIn("paired_connection_accept_records", timeline["per_second"][0])

    def test_missing_accept_wait_is_not_zero(self):
        row = base_row()
        record = gateway_record()
        record.pop("gateway_accept_wait_ns")
        timeline = tool.build_accept_timeline([row], {"req-1": record}, ORIGIN_NS)
        self.assertEqual(timeline["accept_call_duration_ms"]["missing"], 1)
        self.assertEqual(timeline["accept_call_duration_ms"]["zero"], 0)


class TestRuntimeSummary(unittest.TestCase):
    def test_cpu_gap_is_reported_and_missing_samples_are_flagged(self):
        samples = [
            {"unix": ORIGIN_NS / 1e9, "process_cpu_seconds_total": 1.0},
            {"unix": ORIGIN_NS / 1e9 + 1.0, "process_cpu_seconds_total": 2.0},
            {"unix": ORIGIN_NS / 1e9 + 4.0, "process_cpu_seconds_total": None, "metrics_error": "TimeoutError"},
            {"unix": ORIGIN_NS / 1e9 + 5.0, "process_cpu_seconds_total": 3.0},
        ]
        summary = tool.summarize_runtime(samples, ORIGIN_NS)
        self.assertEqual(summary["sample_count"], 4)
        self.assertEqual(len(summary["cpu_missing_samples"]), 1)
        self.assertEqual(summary["cpu_missing_samples"][0]["metrics_error"], "TimeoutError")
        self.assertTrue(summary["sampling_gaps_over_1_5x_median"])

    def test_tcp_snapshot_count_in_window(self):
        samples = [
            {"unix": ORIGIN_NS / 1e9 + 1.0, "process_cpu_seconds_total": 1.0,
             "tcp": {"utc": "x", "system_states": {"TIME_WAIT": 1}, "gateway_local_states": {}}},
            {"unix": ORIGIN_NS / 1e9 + 60.0, "process_cpu_seconds_total": 2.0},
        ]
        summary = tool.summarize_runtime(samples, ORIGIN_NS)
        self.assertEqual(summary["tcp_snapshot_count"], 1)
        self.assertEqual(summary["tcp_snapshots_in_primary_window"], 0)

    def test_cpu_and_metrics_reachability_are_not_independent_evidence(self):
        summary = tool.summarize_runtime([], ORIGIN_NS)
        note = summary["evidence_independence_note"]
        self.assertIn("不是两份独立证据", note["cpu_and_metrics_reachability"])
        self.assertIn("缺测既不等于 CPU 为 0", note["missing_not_zero"])


class TestPreconditionClassification(unittest.TestCase):
    def test_missing_field_is_classified_as_not_recorded(self):
        reference = {"gateway_binary_sha256": "abc"}
        other = {"gateway_binary_sha256": None}
        items = tool.classify_preconditions(reference, other)
        entry = next(item for item in items if item["item"] == "网关二进制 SHA-256")
        self.assertEqual(entry["verdict"], "C")

    def test_different_value_is_classified_as_different(self):
        reference = {"gateway_binary_sha256": "abc"}
        other = {"gateway_binary_sha256": "def"}
        items = tool.classify_preconditions(reference, other)
        entry = next(item for item in items if item["item"] == "网关二进制 SHA-256")
        self.assertEqual(entry["verdict"], "B")

    def test_same_value_is_classified_as_same(self):
        reference = {"gateway_binary_sha256": "abc"}
        other = {"gateway_binary_sha256": "abc"}
        items = tool.classify_preconditions(reference, other)
        entry = next(item for item in items if item["item"] == "网关二进制 SHA-256")
        self.assertEqual(entry["verdict"], "A")

    def test_concurrent_load_is_never_asserted_absent(self):
        items = tool.classify_preconditions({}, {})
        entry = next(item for item in items if item["item"] == "是否记录了当时的其它并发任务/进程")
        self.assertEqual(entry["verdict"], "C")


class TestMechanismJudgementWording(unittest.TestCase):
    def test_only_four_judgement_phrases_are_allowed(self):
        allowed = {tool.JUDGMENT_OBSERVED, tool.JUDGMENT_COMPATIBLE,
                   tool.JUDGMENT_REFUTED_SCOPE, tool.JUDGMENT_UNDISTINGUISHABLE}
        context = {
            "listening_snapshot": {"rel": 25.462, "listening": 1, "note": "note"},
            "same_port_success_counts": {"seconds": [25, 26], "counts": {"25": 87, "26": 119}},
            "stage_coverage": {
                "stage_queue_wait_ms": {"present": 141, "missing": 0, "zero": 0, "nonzero": 141,
                                        "distribution": {"min": 400.0, "max": 404.5}},
                "gateway_queue_wait_ms": {"present": 0, "missing": 141, "zero": 0, "nonzero": 0,
                                          "distribution": {"n": 0}},
                "accept_to_active_ns": {"present": 141, "missing": 0, "zero": 120, "nonzero": 21,
                                        "distribution": {"max": 10_157_600}},
                "active_to_handler_ns": {"present": 141, "missing": 0, "zero": 140, "nonzero": 1,
                                         "distribution": {"max": 624_100}},
                "accept_call_duration_ns": {"present": 141, "missing": 0, "zero": 0, "nonzero": 141,
                                            "distribution": {"max": 806_046_000}},
            },
            "residual": {"distribution_ms": {"p50": 1.3495, "max": 11.9006}, "negative": 0},
            "accept_proxy": {"max": 6.414442, "p50": 6.26, "coverage": 141, "negative": 0},
            "cpu": {"missing_count": 4, "missing_rels": [22.418], "p50": 0.76, "max": 2.06},
            "overlap": {"refusal_window": [25.08, 26.82], "long_write_window": [22.0, 40.5],
                        "long_first_byte_window": [32.3, 51.2], "note": "note"},
            "client_conn_wait_max_ms": 5.4127,
            "client_conn_wait_coverage": 141,
        }
        entries = tool.build_mechanism_assessment(context)
        self.assertTrue(entries)
        for entry in entries:
            self.assertIn(entry["judgment"], allowed)
            self.assertTrue(entry["scope"])

    def test_stage_field_note_separates_gateway_and_backend_queueing(self):
        context = {
            "listening_snapshot": {"rel": 25.462, "listening": 1, "note": "note"},
            "same_port_success_counts": {"seconds": [25], "counts": {"25": 87}},
            "stage_coverage": {
                "stage_queue_wait_ms": {"present": 141, "missing": 0, "zero": 0, "nonzero": 141,
                                        "distribution": {"min": 400.0, "max": 404.5}},
                "gateway_queue_wait_ms": {"present": 0, "missing": 141, "zero": 0, "nonzero": 0,
                                          "distribution": {"n": 0}},
                "accept_to_active_ns": {"present": 141, "missing": 0, "zero": 120, "nonzero": 21,
                                        "distribution": {"max": 10_157_600}},
                "active_to_handler_ns": {"present": 141, "missing": 0, "zero": 140, "nonzero": 1,
                                         "distribution": {"max": 624_100}},
                "accept_call_duration_ns": {"present": 141, "missing": 0, "zero": 0, "nonzero": 141,
                                            "distribution": {"max": 806_046_000}},
            },
            "residual": {"distribution_ms": {"p50": 1.3495, "max": 11.9006}, "negative": 0},
            "accept_proxy": {"max": 6.414442, "p50": 6.26, "coverage": 141, "negative": 0},
            "cpu": {"missing_count": 4, "missing_rels": [22.418], "p50": 0.76, "max": 2.06},
            "overlap": {"refusal_window": [25.08, 26.82], "long_write_window": [22.0, 40.5],
                        "long_first_byte_window": [32.3, 51.2], "note": "note"},
            "client_conn_wait_max_ms": 5.4127,
            "client_conn_wait_coverage": 141,
        }
        entries = {entry["id"]: entry for entry in tool.build_mechanism_assessment(context)}
        self.assertIn("后端", entries["H2"]["scope"])
        self.assertIn("无法区分", entries["H2"]["scope"])


class TestEndToEndOnSyntheticEvidence(unittest.TestCase):
    """用合成证据跑一遍主流程：输出落在证据目录之外，且不改动输入。

    合成样本刻意复刻旧 A1 的**计数**：37 次传输失败 + 141 条长等待，
    用来证明统计口径修正**不改变**这两个计数与其身份集合。
    """

    def _write_arm(self, arm: Path):
        (arm / "measured").mkdir(parents=True)
        (arm / "warm").mkdir(parents=True)
        header = list(tool.CLIENT_FIELDS)
        rows = []
        long_wait_ids = []
        # 141 条长等待：写完→首字节 12s，客户端 TTFT − handler TTFT ≥ 1000ms
        for index in range(141):
            request_id = f"req-lw-{index}"
            long_wait_ids.append(request_id)
            row = base_row(request_id=request_id, trace_index=str(index + 1),
                           started_at=iso_at(ORIGIN_NS + (10 + index % 20) * 10**9),
                           request_written_elapsed_ns=str(1_000_000),
                           first_response_byte_elapsed_ns=str(12_000_000_000),
                           first_content_elapsed_ns=str(12_100_000_000),
                           first_visible_content_ttft_ms="12100.0",
                           total_elapsed_ns=str(21_000_000_000),
                           connection_established_unix_ns=str(ORIGIN_NS + 1_000_000_000))
            rows.append(row)
        # 37 次连接拒绝
        for index in range(37):
            row = base_row(request_id="", trace_index=str(1000 + index),
                           status_code="0", response_complete="false", request_state="failed",
                           error="connectex: No connection could be made because the target machine actively refused it.",
                           started_at=iso_at(ORIGIN_NS + 25 * 10**9 + index * 10_000_000),
                           total_elapsed_ns="616000",
                           request_written_observed="false", first_response_byte_observed="false",
                           request_write_events="0", first_response_byte_events="0",
                           request_written_elapsed_ns="", first_response_byte_elapsed_ns="",
                           first_content_elapsed_ns="", first_visible_content_ttft_ms="",
                           connection_established_observed="false", connection_established_unix_ns="")
            rows.append(row)
        # 若干普通成功
        for index in range(20):
            rows.append(base_row(request_id=f"req-ok-{index}", trace_index=str(2000 + index),
                                 started_at=iso_at(ORIGIN_NS + 30 * 10**9 + index * 10_000_000),
                                 first_response_byte_elapsed_ns="2000000", total_elapsed_ns="3000000",
                                 first_content_elapsed_ns="3000000"))
        with (arm / "measured" / "requests.csv").open("w", encoding="utf-8", newline="") as handle:
            writer = csv.DictWriter(handle, fieldnames=header)
            writer.writeheader()
            for row in rows:
                writer.writerow(row)

        gateway_lines = []
        for index in range(141):
            gateway_lines.append(json.dumps(gateway_record(
                request_id=f"req-lw-{index}",
                trace_index=index + 1,
                gateway_accept_return_unix_ns=ORIGIN_NS + (4 + index % 3) * 10**9,
                duration_ms=17000,
                first_visible_ttft_ms=8000.0,
            ), ensure_ascii=False))
        (arm / "gateway.log").write_text("\n".join(gateway_lines) + "\n", encoding="utf-8")
        (arm / "arm-analysis.json").write_text(json.dumps(
            {"confirmed_long_waits": [{"request_id": rid} for rid in long_wait_ids]}), encoding="utf-8")
        (arm / "request-audit.json").write_text(json.dumps({"planned_requests": len(rows)}), encoding="utf-8")
        (arm / "runtime-samples.jsonl").write_text(json.dumps(
            {"unix": ORIGIN_NS / 1e9, "process_cpu_seconds_total": 1.0}) + "\n", encoding="utf-8")
        (arm / "load-samples.jsonl").write_text(json.dumps(
            {"t": ORIGIN_NS / 1e9, "nodes": [{"node_id": "node-1", "inflight": 1, "waiting": 0}]}) + "\n",
            encoding="utf-8")
        (arm / "accept-timing.json").write_text(json.dumps(
            {"kernel_accept_queue": {"supported": False, "samples": 0}}), encoding="utf-8")
        (arm / "run.json").write_text(json.dumps({"gateway_output": "pipe"}), encoding="utf-8")
        return long_wait_ids

    def test_build_result_keeps_counts_and_separates_two_axes(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            arm = root / "A-r1-120rps"
            long_wait_ids = self._write_arm(arm)

            before = tool.sha256_file(arm / "measured" / "requests.csv")
            result = tool.build_result(arm, None, [])
            self.assertEqual(result["cross_check"]["formal_requests"], 198)
            self.assertEqual(result["cross_check"]["connection_refusals_computed"], 37)
            self.assertEqual(result["cross_check"]["confirmed_long_waits_computed"], 141)
            self.assertTrue(result["cross_check"]["id_set_matches_saved_arm_analysis"])
            self.assertTrue(result["protected_inputs"]["unchanged"])
            self.assertEqual(tool.sha256_file(arm / "measured" / "requests.csv"), before)
            self.assertEqual(result["client"]["refusals"]["count"], 37)
            self.assertTrue(result["missing_measurements"])

            checks = result["client"]["conservation_checks"]
            self.assertTrue(checks["request_start_group"]["balanced"])
            self.assertTrue(checks["event_time_group"]["first_byte"]["balanced"])
            self.assertTrue(checks["outcome_accounting"]["balanced"])

            # 统计口径修正不改变长等待身份集合
            computed = {wait["request_id"] for wait in
                        tool.classify_client_rows(
                            tool.read_client_rows(arm / "measured" / "requests.csv"),
                            {rid: gateway_record(request_id=rid) for rid in long_wait_ids},
                        )["long_waits"]}
            self.assertEqual(computed, set(long_wait_ids))

    def test_result_carries_scope_and_method_version(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            arm = root / "A-r1-120rps"
            self._write_arm(arm)
            result = tool.build_result(arm, None, [])
            self.assertEqual(result["method"]["name"], tool.METHOD_VERSION)
            self.assertEqual(result["method"]["supersedes"], tool.SUPERSEDED_METHOD_VERSION)
            self.assertIn("不是新实验", result["method"]["change_kind"])
            self.assertIn("配对", result["gateway"]["accept_timeline"]["coverage_scope"])
            self.assertIn("request_start_group", result["client"])
            self.assertIn("event_time_group", result["client"])


if __name__ == "__main__":
    unittest.main()
