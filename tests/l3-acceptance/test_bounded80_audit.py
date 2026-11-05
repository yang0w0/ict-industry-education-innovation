"""Synthetic, pure-memory audit counterexamples; no network or native seeding."""
import base64
import copy
import json
import gzip
import unittest
from unittest.mock import patch

import bounded80_audit as C


def key(arm="C", phase="formal", i=1, intent="S1"):
    return dict(run_id="synthetic-audit", arm=arm, phase=phase,
                stage_trace_index=i, original_trace_i=None if phase == "source" else i,
                intent_id=intent)


def event(text=None, finish=None, usage=None, **metadata):
    item = dict(id="mock-synthetic-1", object="chat.completion.chunk", created=100,
                model="mock", choices=[dict(index=0, delta={} if text is None else {"content": text},
                                            finish_reason=finish)], **metadata)
    if usage is not None:
        item["usage"] = usage
    return b"data: " + json.dumps(item, ensure_ascii=False).encode("utf-8") + b"\n\n"


USAGE = dict(prompt_tokens=3, completion_tokens=2, total_tokens=5)


def sse():
    return event("完整答案") + event(finish="stop", usage=USAGE) + b"data: [DONE]\n\n"


def source_fixture():
    body = C.parse_sse(sse())["body"]
    scopes = {name: "synthetic-"+name for name in C.SCOPES}
    payload = dict(scopes, profile_identity_version="v2", entry_kind="routecache_semantic",
                   stored_at=100, expires_at=86500,
                   question="synthetic question", evidence="", session="", content_type="application/json", slots={},
                   value=base64.b64encode(C.canonical(body)).decode("ascii"))
    point = dict(id="12345678-1234-1234-1234-123456789abc", payload=payload,
                 vector=[1.0]+[0.0]*511)
    producer = key(phase="source")
    version = dict(point=point, producer_key=producer, completed_ns=10,
                   read_start_ns=20, read_end_ns=30)
    row = dict(identity=key(), original_row=dict(kind="semantic_rewrite"))
    freeze = dict(identity=row["identity"], forward_ns=40, wall_ns=101000000000,
                  version_ids=["v1"], completed_prefix=[producer])
    completed = {C.identity(producer): dict(success=True, cache_status="MISS",
                                          observed_terminal_ns=10, body=body)}
    return row, body, freeze, {"v1": version}, completed, scopes


def closure_fixture():
    planned, terminals, stages = [], [], []
    for arm, phase, count in C.ORDER:
        for i in range(1, count+1):
            k = key(arm, phase, i)
            planned.append(dict(identity=k))
            terminals.append(dict(identity=k, dispatch_granted=True, http_status=200,
                                  terminal_class="success"))
        stages.append(dict(arm=arm, phase=phase, exit_code=0, forced=False,
                           outputs_closed=True, finalized_received=True,
                           grant_elapsed_ns=list(range(count)), control_errors=[], active_abort=False))
    return planned, terminals, stages


def export_fixture():
    row, body, freeze, versions, completed, scopes = source_fixture()
    point = versions["v1"]["point"]
    version_id = C.sha256(C.canonical(point))
    producer = versions["v1"]["producer_key"]
    producer_tuple = C.identity(producer)
    current_tuple = C.identity(row["identity"])
    producer_key = C.canonical(list(producer_tuple)).decode("utf-8")
    current_key = C.canonical(list(current_tuple)).decode("utf-8")
    parsed = C.parse_sse(sse())
    terminal = dict(run_id="client-source-synthetic", trace_index=1, terminal_class="success",
                    complete=True, output_valid=True, failed=False, dispatch_granted=True)
    version = dict(point=point, point_id=point["id"], version_id=version_id,
                   fullvalue_sha256=C.native_point(point, freeze["wall_ns"])["value_sha256"],
                   body=body, body_sha256=parsed["body_sha256"], vector_sha256=C.sha256(C.canonical(point["vector"])),
                   producer_request_key=producer_key, producer_completed_ns=10, intent_id="S1",
                   observation_index=0, first_read_start_ns=20, first_visible_ns=30)
    observation = dict(observation_index=0, read_start_ns=20, read_end_ns=30,
                       wall_ns=freeze["wall_ns"], completed_prefix=[producer_key],
                       point_count=1, version_ids=[version_id], new_version_ids=[version_id],
                       snapshot_sha256=C.sha256(C.canonical([point])))
    freeze = dict(freeze, version_ids=[version_id], historical_version_ids=[version_id],
                  completed_prefix=[producer_key], observation_index=0)
    ledger = dict(max_points=42, scopes=scopes, versions={version_id: version}, observations=[observation],
                  completed={producer_key: dict(identity=producer, body=body, body_sha256=parsed["body_sha256"],
                      raw_sse_sha256=parsed["raw_sha256"], client_terminal=terminal, proxy_upstream_complete_ns=5,
                      completed_ns=10, cache_status="MISS")},
                  request_freezes={current_key: freeze, producer_key: dict(identity=producer, forward_ns=1,
                      wall_ns=freeze["wall_ns"], version_ids=[], historical_version_ids=[],
                      completed_prefix=[], observation_index=-1)})
    outputs = {producer_tuple: dict(parsed=parsed, client_terminal=terminal, client_run_id=terminal["run_id"],
                   cache_status="MISS", cache_layer="", observation=dict(upstream_started_monotonic_ns=1,
                                                                           upstream_complete_monotonic_ns=5)),
               current_tuple: dict(parsed=parsed, cache_status="HIT", cache_layer="L3",
                                   observation=dict(upstream_started_monotonic_ns=40))}
    planned = [dict(identity=producer, original_row=dict(kind="source_capture")), row]
    return ledger, planned, outputs


class TestFrozenIdentity(unittest.TestCase):
    def test_phase_indices_do_not_alias(self):
        self.assertNotEqual(C.identity(key(phase="warmup")), C.identity(key()))

    def test_source_original_index_must_be_null(self):
        item = key(phase="source")
        item["original_trace_i"] = 1
        with self.assertRaises(C.AuditError):
            C.identity(item)

    def test_duplicate_and_nonfinite_json_rejected(self):
        for raw in (b'{"a":1,"a":2}', b'{"a":NaN}', b'{"a":1e10000}'):
            with self.subTest(raw=raw), self.assertRaises(C.AuditError):
                C.strict_json(raw)

    def test_exact_two_switches(self):
        a = dict(cache=dict(enabled=False, l3=dict(enabled=False, ttl=86400)))
        c = copy.deepcopy(a)
        c["cache"]["enabled"] = c["cache"]["l3"]["enabled"] = True
        self.assertEqual(len(C.verify_templates(a, c)), 2)
        c["cache"]["l3"]["ttl"] = 86401
        with self.assertRaises(C.AuditError):
            C.verify_templates(a, c)

    def test_actual_config_only_literal_replacements(self):
        template = {"endpoint": "http://HOSTPORT", "ttl": 86400}
        actual = {"endpoint": "http://127.0.0.1:12345", "ttl": 86400}
        C.verify_materialized(template, actual, {"HOSTPORT": "127.0.0.1:12345"})
        actual["ttl"] = 86401
        with self.assertRaises(C.AuditError):
            C.verify_materialized(template, actual, {"HOSTPORT": "127.0.0.1:12345"})


class TestRawSSE(unittest.TestCase):
    def test_complete_utf8_crlf_and_http_id(self):
        result = C.parse_sse(sse().replace(b"\n", b"\r\n"))
        self.assertEqual(result["body"]["choices"][0]["message"]["content"], "完整答案")
        self.assertEqual(result["body"]["id"], "mock-synthetic-1")
        self.assertEqual(result["content_events"], 1)
        self.assertEqual(result["usage"], USAGE)

    def test_bom_and_null_metadata_preserved(self):
        raw = b"\xef\xbb\xbf"+event("answer", system_fingerprint=None)+event(finish="stop", usage=USAGE)+b"data: [DONE]\n\n"
        body = C.parse_sse(raw)["body"]
        self.assertIn("system_fingerprint", body)
        self.assertIsNone(body["system_fingerprint"])

    def test_missing_done_is_incomplete_200(self):
        with self.assertRaises(C.AuditError):
            C.parse_sse(sse().split(b"data: [DONE]")[0])

    def test_unterminated_event_rejected(self):
        with self.assertRaises(C.AuditError):
            C.parse_sse(sse().rstrip(b"\n"))

    def test_missing_usage_rejected(self):
        with self.assertRaises(C.AuditError):
            C.parse_sse(event("answer")+event(finish="stop")+b"data: [DONE]\n\n")

    def test_usage_before_finish_rejected(self):
        with self.assertRaises(C.AuditError):
            C.parse_sse(event("answer", usage=USAGE)+event(finish="stop")+b"data: [DONE]\n\n")

    def test_usage_conservation_and_bool_rejected(self):
        for usage in (dict(USAGE, total_tokens=8), dict(USAGE, prompt_tokens=True)):
            with self.subTest(usage=usage), self.assertRaises(C.AuditError):
                C.parse_sse(event("answer")+event(finish="stop", usage=usage)+b"data: [DONE]\n\n")

    def test_post_finish_and_post_done_rejected(self):
        for raw in (event("answer")+event(finish="stop", usage=USAGE)+event("late")+b"data: [DONE]\n\n",
                    sse()+event("late")):
            with self.subTest(raw=raw), self.assertRaises(C.AuditError):
                C.parse_sse(raw)

    def test_metadata_conflict_rejected(self):
        raw = sse().replace(b'"created": 100', b'"created": 101', 1)
        with self.assertRaises(C.AuditError):
            C.parse_sse(raw)

    def test_full_metadata_not_silently_dropped(self):
        raw = event("answer", system_fingerprint="fingerprint")+event(finish="stop", usage=USAGE)+b"data: [DONE]\n\n"
        self.assertEqual(C.parse_sse(raw)["body"]["system_fingerprint"], "fingerprint")

    def test_utf8_corruption_rejected(self):
        with self.assertRaises(C.AuditError):
            C.parse_sse(sse().replace("完整".encode("utf-8"), b"\xff"))


class TestIndependentSources(unittest.TestCase):
    def test_causally_completed_opaque_source(self):
        args = source_fixture()
        version, opaque_id, producer = C.check_reuse(*args)
        self.assertEqual(version, "v1")
        self.assertEqual(opaque_id, args[3]["v1"]["point"]["id"])
        self.assertEqual(producer[-1], "S1")

    def test_future_or_current_cannot_backfill(self):
        for current in (False, True):
            args = list(source_fixture())
            if current:
                args[3]["v1"]["producer_key"] = args[0]["identity"]
                args[2]["completed_prefix"] = [args[0]["identity"]]
            else:
                args[3]["v1"]["read_end_ns"] = 41
            with self.subTest(current=current), self.assertRaises(C.AuditError):
                C.check_reuse(*args)

    def test_producer_must_complete_before_read_started(self):
        args = list(source_fixture())
        args[3]["v1"]["read_start_ns"] = 9
        with self.assertRaises(C.AuditError):
            C.check_reuse(*args)

    def test_native_full_usage_must_match_producer(self):
        args = list(source_fixture())
        body = copy.deepcopy(args[1])
        body["usage"] = dict(prompt_tokens=4, completion_tokens=2, total_tokens=6)
        args[3]["v1"]["point"]["payload"]["value"] = base64.b64encode(C.canonical(body)).decode("ascii")
        with self.assertRaises(C.AuditError):
            C.check_reuse(*args)

    def test_novel_any_cache_reuse_rejected(self):
        args = list(source_fixture())
        args[0]["original_row"]["kind"] = "novel"
        with self.assertRaises(C.AuditError):
            C.check_reuse(*args)

    def test_expired_or_invalid_marker_or_nan_vector(self):
        args = source_fixture()
        original = args[3]["v1"]["point"]
        points = [copy.deepcopy(original) for _ in range(3)]
        points[0]["payload"]["stored_at"] = -86399
        points[0]["payload"]["expires_at"] = 1
        points[1]["payload"]["profile_identity_version"] = None
        points[2]["vector"][0] = float("nan")
        for point in points:
            with self.subTest(point=point["payload"]["profile_identity_version"]), self.assertRaises(C.AuditError):
                C.native_point(point, 101000000000)

    def test_same_id_two_current_versions_rejected(self):
        args = list(source_fixture())
        args[3]["v2"] = copy.deepcopy(args[3]["v1"])
        args[2]["version_ids"].append("v2")
        with self.assertRaises(C.AuditError):
            C.check_reuse(*args)

    def test_historical_exact_is_separate_from_current_l3(self):
        args = list(source_fixture())
        args[2]["version_ids"] = []
        args[2]["historical_version_ids"] = ["v1"]
        with self.assertRaises(C.AuditError):
            C.check_reuse(*args)
        self.assertEqual(C.check_reuse(*args, historical_exact=True)[0], "v1")

    def test_historical_exact_still_rejects_future_observation(self):
        args = list(source_fixture())
        args[2]["historical_version_ids"] = ["v1"]
        args[3]["v1"]["read_end_ns"] = 41
        with self.assertRaises(C.AuditError):
            C.check_reuse(*args, historical_exact=True)

    def test_full_export_rebuilt_without_producer_verdict(self):
        report = C.source_evidence(*export_fixture())
        self.assertEqual(report["versions"], 1)
        self.assertEqual(report["independently_bound_reuse"][0]["cache_layer"], "L3")

    def test_export_body_or_snapshot_hash_corruption(self):
        for corrupt_body in (True, False):
            args = list(export_fixture())
            if corrupt_body:
                next(iter(args[0]["completed"].values()))["body"] = {"forged": True}
            else:
                args[0]["observations"][0]["snapshot_sha256"] = "bad"
            with self.subTest(corrupt_body=corrupt_body), self.assertRaises(C.AuditError):
                C.source_evidence(*args)


class TestRawClientMetrics(unittest.TestCase):
    def fixture(self):
        return dict(first_frame_observed="true", first_frame_elapsed_ns="1000000",
                    ttft_ms="1.25",
                    first_content_observed="true", first_content_elapsed_ns="2000000",
                    first_response_byte_observed="true", first_response_byte_elapsed_ns="500000",
                    last_content_elapsed_ns="4000000", total_elapsed_ns="6000000",
                    dispatch_lag_ns="3000000", completion_tokens="2", client_tpot_state="valid",
                    client_tpot_valid_ms="2")

    def test_client_timing_uses_raw_request_ns_not_proxy(self):
        result = C.client_metrics(self.fixture())
        self.assertEqual(result["reported_ttft_ms"], 1.25)
        self.assertEqual(result["client_first_frame_ms"], 1)
        self.assertEqual(result["client_first_visible_ttft_ms"], 2)
        self.assertEqual(result["client_duration_ms"], 6)
        self.assertEqual(result["client_lateness_ms"], 3)
        self.assertEqual(result["client_tpot_ms"], 2)

    def test_missing_observation_not_zero_filled(self):
        row = self.fixture()
        row.update(first_response_byte_observed="false", first_response_byte_elapsed_ns="")
        self.assertIsNone(C.client_metrics(row)["client_first_response_byte_ms"])
        row["first_response_byte_elapsed_ns"] = "0"
        with self.assertRaises(C.AuditError):
            C.client_metrics(row)

    def test_proxy_complete_does_not_change_cancelled_client_status(self):
        record = dict(identity=key(), dispatch_granted=True, terminal_class="drain_cancelled",
                      http_status=0, cache_status="", client_duration_ms=10000)
        report = C.summarize([record])["C/formal"]
        self.assertEqual(report["terminal_counts"], {"drain_cancelled": 1})
        self.assertEqual(report["metrics_success_only"]["client_duration_ms"]["n"], 0)
        self.assertEqual(report["metrics_all_observed"]["client_duration_ms"]["n"], 1)


class TestStatisticsAndClosure(unittest.TestCase):
    def test_32_nearest_rank_p99_is_max(self):
        self.assertEqual(C.distribution(list(range(1, 33)))["p99"], 32)
        self.assertIsNone(C.distribution([])["p99"])

    def test_failures_keep_denominator_and_merged_separate(self):
        rows = []
        for i, status in enumerate(("MISS", "HIT", "MERGED"), 1):
            rows.append(dict(identity=key(i=i), dispatch_granted=True, http_status=200,
                             terminal_class="success", cache_status=status,
                             client_duration_ms=10*i, client_content_window_ms=i))
        rows.append(dict(identity=key(i=4), dispatch_granted=True, http_status=500,
                         terminal_class="http_error", client_lateness_ms=12))
        summary = C.summarize(rows)["C/formal"]
        self.assertEqual(summary["planned"], 4)
        self.assertEqual(summary["terminal_counts"], {"success": 3, "http_error": 1})
        self.assertEqual(summary["delivery"]["MISS_generation_delivery"]["n"], 1)
        self.assertEqual(summary["delivery"]["HIT_MERGED_delivery"]["n"], 2)
        self.assertEqual(summary["dispatch_lateness_all_observed"]["n"], 1)

    def test_disabled_and_cache_error_keep_native_client_status(self):
        rows = [dict(identity=key(arm="A", i=i), dispatch_granted=True, http_status=200,
                     terminal_class="success", cache_status=status, client_content_window_ms=4)
                for i, status in enumerate(("DISABLED", "ERROR"), 1)]
        report = C.summarize(rows)["A/formal"]
        self.assertEqual(report["terminal_counts"], {"success": 2})
        self.assertEqual(report["cache_status_counts_all"], {"DISABLED": 1, "ERROR": 1})
        self.assertEqual(report["delivery"]["DISABLED_generation_delivery"]["n"], 1)
        self.assertEqual(report["delivery"]["MISS_generation_delivery"]["n"], 0)

    def test_closed_80_all_stages(self):
        self.assertEqual(C.verify_closure(*closure_fixture()), {"success": 80})

    def test_duplicate_terminal_and_unknown_rejected(self):
        for duplicate in (True, False):
            args = list(closure_fixture())
            if duplicate:
                args[1][-1]["identity"] = args[1][0]["identity"]
            else:
                args[1][-1]["terminal_class"] = "unknown"
            with self.subTest(duplicate=duplicate), self.assertRaises(C.AuditError):
                C.verify_closure(*args)

    def test_undispatched_not_http_error_and_cannot_pass(self):
        args = list(closure_fixture())
        args[1][-1].update(dispatch_granted=False, terminal_class="not_dispatched", http_status=None)
        self.assertEqual(C.terminal_counts(args[1])["not_dispatched"], 1)
        args[2][-1]["grant_elapsed_ns"].pop()
        with self.assertRaises(C.AuditError):
            C.verify_closure(*args)
        args[1][-1]["http_status"] = 503
        with self.assertRaises(C.AuditError):
            C.terminal_counts(args[1])

    def test_exit_output_abort_and_stop_boundaries(self):
        failures = [("exit_code", 2), ("exit_code", 3), ("forced", True),
                    ("outputs_closed", False), ("finalized_received", False),
                    ("active_abort", True), ("dispatch_stopped_elapsed_ns", 0)]
        for field, value in failures:
            args = list(closure_fixture())
            args[2][0][field] = value
            with self.subTest(field=field, value=value), self.assertRaises(C.AuditError):
                C.verify_closure(*args)

    def test_missing_stages_not_silently_successful(self):
        args = list(closure_fixture())
        args[2] = []
        with self.assertRaises(C.AuditError):
            C.verify_closure(*args)


class TestObserverClockAndBytes(unittest.TestCase):
    def fixture(self):
        raw = sse()
        split = len(event("完整答案"))
        row = dict(pid=123, raw_sse_sha256=C.sha256(raw), raw_sse_bytes=len(raw),
                   proxy_accept_monotonic_ns=1, proxy_closed_monotonic_ns=101,
                   client_delivery_complete=True,
                   upstream_entity_read_events=[dict(monotonic_ns=10, bytes=split),
                                                dict(monotonic_ns=20, bytes=len(raw)-split)],
                   downstream_entity_write_events=[dict(start_ns=21, end_ns=22, bytes=len(raw),
                                                       sha256=C.sha256(raw))])
        return row, raw

    def test_one_content_event_has_no_fake_generation_intervals(self):
        report = C.observer_metrics(*self.fixture())
        self.assertEqual(report["observer_downstream_content_interval_ms"], [])
        self.assertEqual(report["observer_downstream_content_window_ms"], 0)
        self.assertNotIn("client_ttft_ms", report)
        self.assertIsNone(report["terminal_hold_including_release_write_ms"])

    def test_forged_raw_or_write_hash_rejected(self):
        for field in ("raw_sse_sha256", "downstream_entity_write_events"):
            row, raw = self.fixture()
            if field == "raw_sse_sha256":
                row[field] = "bad"
            else:
                row[field][0]["sha256"] = "bad"
            with self.subTest(field=field), self.assertRaises(C.AuditError):
                C.observer_metrics(row, raw)

    def test_failed_entity_retains_prefix_without_invented_complete_metric(self):
        row, raw = self.fixture()
        row["client_delivery_complete"] = False
        row["downstream_entity_write_events"] = []
        report = C.observer_metrics(row, raw)
        self.assertEqual(report["downstream_entity_bytes"], 0)
        self.assertIsNone(report["observer_downstream_content_window_ms"])


class TestInventoryDelta(unittest.TestCase):
    def fixture(self):
        def file(path, logical, allocated):
            return dict(path=path, logical_bytes=logical, allocated_bytes=allocated, st_nlink=1, attributes=32)
        base = dict(files=[file("a", 1, 4), file("b", 2, 4)], file_count=2,
                    logical_bytes=3, partial_logical_bytes=3, allocated_bytes=8, partial_allocated_bytes=8)
        delta = dict(inventory_encoding="l3_inventory_delta_v1", base_path="base.json",
                     base_sha256=C.sha256(C.canonical(base)), files_removed=["b"],
                     files_changed=[file("a", 5, 8), file("c", 7, 16)], file_count=2,
                     logical_bytes=12, partial_logical_bytes=12, allocated_bytes=24, partial_allocated_bytes=24)
        return base, delta

    def read(self, base, delta):
        values = {"base.json": C.canonical(base), "delta.json": C.canonical(delta)}
        with patch.object(C.Path, "read_bytes", autospec=True, side_effect=lambda path: values[path.name]):
            return C.read_inventory(C.Path("synthetic/delta.json"))

    def test_full_tree_sums_rebuilt_from_first_base(self):
        data = self.read(*self.fixture())
        self.assertEqual(data["logical_bytes"], 12)
        self.assertEqual([f["path"] for f in data["files"]], ["a", "c"])

    def test_base_hash_and_escape_refused(self):
        for field, value in (("base_sha256", "bad"), ("base_path", "../base.json")):
            base, delta = self.fixture()
            delta[field] = value
            with self.subTest(field=field), self.assertRaises(C.AuditError):
                self.read(base, delta)

    def test_null_total_not_zero_and_wrong_sum_refused(self):
        base, delta = self.fixture()
        delta.update(logical_bytes=None, scan_errors=["synthetic missing"])
        self.assertIsNone(self.read(base, delta)["logical_bytes"])
        delta["partial_logical_bytes"] = 0
        with self.assertRaises(C.AuditError):
            self.read(base, delta)


class TestNativeReceiptBytes(unittest.TestCase):
    def fixture(self):
        decoded = C.canonical(dict(field_name="entry_kind", field_schema="keyword"))
        raw = gzip.compress(decoded, mtime=0)
        return dict(request_body_base64=base64.b64encode(raw).decode("ascii"),
                    request_sha256=C.sha256(raw), request_headers={"Content-Encoding": "gzip"},
                    request_decoded_body_base64=base64.b64encode(decoded).decode("ascii"),
                    request_decoded_sha256=C.sha256(decoded))

    def test_raw_gzip_and_decoded_sha_both_verified(self):
        self.assertEqual(C.decoded_receipt(self.fixture(), "request")["field_schema"], "keyword")

    def test_unknown_encoding_and_corrupt_raw_hash_fail(self):
        for key, value in (("request_sha256", "bad"), ("request_headers", {"Content-Encoding": "br"})):
            row = self.fixture()
            row[key] = value
            with self.subTest(key=key), self.assertRaises(C.AuditError):
                C.decoded_receipt(row, "request")


if __name__ == "__main__":
    unittest.main()
