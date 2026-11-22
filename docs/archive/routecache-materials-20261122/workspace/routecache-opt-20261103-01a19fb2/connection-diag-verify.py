"""Offline connection evidence for a closed, non-score native diagnostic pair."""
from __future__ import annotations

import argparse
from collections import Counter
import copy
import json
import math
from pathlib import Path

from independent_verify import Audit, require_closed, sha256


SCOPE = "non_score_connection_diagnostic"
NATIVE_NS = (
    "request_send_start_ns", "request_headers_sent_ns", "request_send_end_ns",
    "tcp_connect_start_ns", "tcp_connect_end_ns", "connection_reused_ns",
    "response_headers_received_ns", "response_receive_start_ns", "response_receive_end_ns",
    "connecting_ns", "sending_ns", "waiting_ns", "receiving_ns", "duration_ns",
)
SERVER_NS = (
    "gateway_accept_return_unix_ns", "gateway_accept_wait_ns", "gateway_accept_gap_ns",
    "gateway_accept_to_connctx_ns", "gateway_accept_return_to_active_ns",
    "gateway_accept_to_active_ns", "gateway_active_to_handler_ns",
)
TUPLE_FIELDS = ("local_ip", "local_port", "remote_ip", "remote_port")
PROXY_NOTE = (
    "Wallclock anchor plus server-local monotonic durations: projected epochs, not new "
    "measured epoch samples. No fixed error bound; retain wallclock resolution/skew and "
    "native perf-to-wall conversion uncertainty. No logger.ts-duration or opaque-ID parsing."
)


def analyze_connection(trace, access=None):
    """Select non-secret fields and derive signed windows; absence never becomes zero."""
    access = access or {}
    invalid = []
    row = {}
    for source, keys in ((trace, NATIVE_NS), (access, SERVER_NS)):
        for key in keys:
            value = source.get(key)
            if value is not None and (type(value) is not int or value < 0):
                invalid.append(key)
                value = None
            row[key] = value
    row["socket_tuple"] = {key: trace.get(key) for key in TUPLE_FIELDS}
    start, end = row["tcp_connect_start_ns"], row["tcp_connect_end_ns"]
    reuse = row["connection_reused_ns"]
    row["connection_kind"] = (
        "conflicting_new_and_reused" if reuse is not None and (start is not None or end is not None)
        else "new" if start is not None and end is not None
        else "partial_new" if start is not None or end is not None
        else "reused" if reuse is not None else "missing"
    )
    if start is not None and end is not None and end < start:
        invalid.append("connect_end_before_start")
    accept = row["gateway_accept_return_unix_ns"]
    headers = row["request_headers_sent_ns"]
    row["native_connection_callback_ns"] = end - start if start is not None and end is not None else None
    row["accept_minus_connect_end_ns"] = accept - end if accept is not None and end is not None else None
    row["accept_minus_connect_start_ns"] = accept - start if accept is not None and start is not None else None
    row["headers_minus_connect_end_ns"] = headers - end if headers is not None and end is not None else None
    ctx = row["gateway_accept_to_connctx_ns"]
    active, handler = row["gateway_accept_return_to_active_ns"], row["gateway_active_to_handler_ns"]
    row["connctx_epoch_proxy_ns"] = accept + ctx if accept is not None and ctx is not None else None
    row["handler_epoch_proxy_ns"] = (
        accept + active + handler if accept is not None and active is not None and handler is not None else None
    )
    row["gateway_access_found"] = bool(access)
    row["first_request_accept_observed"] = accept is not None
    row["invalid_fields"] = invalid
    return row


def kernel_queue_snapshot(snapshot):
    """Retain unavailable/null fields from the existing debug response verbatim."""
    if not isinstance(snapshot, dict):
        return None
    queue = snapshot.get("kernel_accept_queue", snapshot if "supported" in snapshot else None)
    return copy.deepcopy(queue) if isinstance(queue, dict) else None


def statistics_ns(values):
    values = sorted(value for value in values if value is not None)
    if not values:
        return {"count": 0, "min": None, "p50": None, "p90": None, "p99": None,
                "max": None, "mean": None, "negative": 0, "zero": 0, "positive": 0}
    return {"count": len(values), "min": values[0], "max": values[-1],
            "mean": sum(values) / len(values),
            **{name: values[max(0, math.ceil(len(values) * fraction) - 1)]
               for name, fraction in (("p50", .5), ("p90", .9), ("p99", .99))},
            "negative": sum(value < 0 for value in values),
            "zero": sum(value == 0 for value in values), "positive": sum(value > 0 for value in values)}


def _traces(audit, batch, arm, expected_ids):
    traces, clients, gateway_ids = {}, set(), set()
    path = batch / "artifacts/profile_export.jsonl.gz"
    for line, record in audit.lines(path):
        if not isinstance(record, dict):
            audit.bad("trace_not_object", {"arm": arm, "line": line})
            continue
        meta, trace = record.get("metadata") or {}, record.get("trace_data") or {}
        identity, client = meta.get("conversation_id"), meta.get("x_request_id")
        if meta.get("benchmark_phase", "profiling") != "profiling":
            audit.bad("unexpected_nonprofiling_trace", {"arm": arm, "line": line})
        if not identity or identity in traces or identity not in expected_ids:
            audit.bad("unexpected_duplicate_or_missing_trace_id", {"arm": arm, "line": line, "id": identity})
        if not client or client in clients:
            audit.bad("duplicate_or_missing_client_uuid", {"arm": arm, "line": line})
        clients.add(client)
        if trace.get("trace_type") != "aiohttp":
            audit.bad("native_trace_not_aiohttp", {"arm": arm, "line": line})
        headers = {str(key).lower(): value for key, value in (trace.get("response_headers") or {}).items()}
        gateway_id = headers.get("x-request-id")
        if arm == "l3":
            if not gateway_id or gateway_id in gateway_ids:
                audit.bad("duplicate_or_missing_gateway_response_id", {"line": line, "id": gateway_id})
            gateway_ids.add(gateway_id)
        if record.get("error") or trace.get("response_status_code") != 200:
            audit.bad("native_request_error_or_http_status", {"arm": arm, "id": identity,
                      "status": trace.get("response_status_code"), "has_error": bool(record.get("error"))})
        traces[identity] = {"trace": trace, "client_uuid": client, "gateway_request_id": gateway_id,
                            "trace_line": line, "cache_status": headers.get("x-cache-status")}
    if set(traces) != expected_ids:
        audit.bad("trace_plan_id_set_mismatch", {"arm": arm, "expected": len(expected_ids), "actual": len(traces)})
    return traces, gateway_ids


def _access(audit, batch, expected_ids):
    records, startup, unselected = {}, [], 0
    for line, record in audit.lines(batch / "native/gateway.stdout.log.gz", allow_banner=True):
        if not isinstance(record, dict):
            continue
        if record.get("msg") == "gateway_started":
            startup.append({"line": line, "accept_timing": record.get("accept_timing")})
        if record.get("msg") != "request":
            continue
        identity = record.get("request_id")
        if identity not in expected_ids:
            unselected += 1
            continue
        if identity in records:
            audit.bad("duplicate_gateway_access_id", identity)
        records[identity] = {key: record[key] for key in (*SERVER_NS, "cache_status", "status") if key in record}
        records[identity]["access_line"] = line
    if set(records) != expected_ids:
        audit.bad("gateway_access_id_set_mismatch", {"expected": len(expected_ids), "actual": len(records)})
    if not startup or not any(str(item.get("accept_timing", "")).startswith("on(") for item in startup):
        audit.bad("accept_timing_enabled_startup_not_observed", startup)
    return records, startup, unselected


def _summary(rows):
    fields = ("native_connection_callback_ns", "accept_minus_connect_end_ns", "accept_minus_connect_start_ns",
              "headers_minus_connect_end_ns", *SERVER_NS[1:])
    groups = {"ALL": rows, "initial1024_ordinals": [r for r in rows if r["ordinal"] < 1024],
              "later_ordinals": [r for r in rows if r["ordinal"] >= 1024]}
    return {name: {"requests": len(group), "connection_kinds": dict(Counter(r["connection_kind"] for r in group)),
                   "first_request_accepts": sum(r["first_request_accept_observed"] for r in group),
                   "new_connection_observation_coverage": {
                       field: {"observed": sum(r["connection_kind"] == "new" and r[field] is not None for r in group),
                               "missing": sum(r["connection_kind"] == "new" and r[field] is None for r in group)}
                       for field in ("gateway_accept_return_unix_ns", "gateway_accept_to_connctx_ns",
                                     "gateway_accept_return_to_active_ns", "gateway_active_to_handler_ns")},
                   "windows_ns": {field: statistics_ns(r[field] for r in group) for field in fields}}
            for name, group in groups.items()}


def _debug_receipt(audit, batch):
    path = batch / "native/debug-capture-after.json"
    if not path.is_file():
        audit.bad("debug_capture_receipt_missing", str(path))
        return None
    receipt = audit.json_file(path)
    if receipt.get("passed") is not True:
        audit.bad("debug_capture_failed", str(path))
    observations = receipt.get("observations") or {}
    for endpoint in ("accept-timing", "latency-phases"):
        record = observations.get(endpoint) or {}
        target = batch / "native" / (endpoint + "-after.json")
        if record.get("passed") is not True or record.get("http_status") != 200:
            audit.bad("debug_endpoint_capture_failed", endpoint)
        if not target.is_file():
            audit.bad("debug_response_missing", endpoint)
            continue
        try:
            same_path = Path(record.get("path", "")).resolve() == target.resolve()
        except (OSError, ValueError):
            same_path = False
        binding = audit.inputs.get(str(target.resolve()))
        if binding is None:
            audit.json_file(target)
            binding = audit.inputs[str(target.resolve())]
        if (not same_path or record.get("sha256") != binding["sha256"]
                or record.get("decoded_bytes") != binding["bytes"]):
            audit.bad("debug_response_receipt_binding_mismatch", endpoint)
    return receipt


def verify_pair(root, expected=2048):
    """Read only terminal windows, return diagnosis with complete input bindings."""
    root = Path(root).resolve(strict=True)
    if type(expected) is not int or expected < 2 or expected % 2:
        raise ValueError("Expected request count must be a positive even integer")
    batches = {arm: root / "batches" / ("connection-" + arm) for arm in ("baseline", "l3")}
    # Both closure gates precede opening ANY native export or access log.
    closures = {arm: require_closed(batch) for arm, batch in batches.items()}
    audit = Audit()
    protocol = audit.json_file(root / "protocol.json")
    planned_count = protocol.get("requests_per_arm", protocol.get("planned_requests_per_arm"))
    if protocol.get("scope") != SCOPE or planned_count != expected:
        raise ValueError("Diagnostic protocol scope/request count mismatch")
    planned, labels = [], {}
    for _, item in audit.lines(root / "requests.jsonl"):
        planned.append(item.get("session_id"))
    for _, item in audit.lines(root / "labels.jsonl"):
        identity = item.get("session_id")
        if identity in labels:
            audit.bad("duplicate_label_id", identity)
        labels[identity] = item.get("cohort")
    if len(planned) != expected or None in planned or len(set(planned)) != expected:
        audit.bad("planned_count_or_identity_mismatch", len(planned))
    if set(labels) != set(planned) or Counter(labels.values()) != {"NEW": expected // 2, "REPEAT": expected // 2}:
        audit.bad("label_identity_or_5050_mismatch", dict(Counter(labels.values())))
    for name, key in (("requests.jsonl", "workload_sha256"), ("labels.jsonl", "labels_sha256")):
        if protocol.get(key) != audit.inputs[str((root / name).resolve())]["sha256"]:
            audit.bad("protocol_input_hash_mismatch", name)
    result = {"schema": "routecache_connection_diagnostic_analysis_v1", "scope": SCOPE,
              "expected_requests_per_arm": expected, "clock_units": "integer Unix epoch ns and local durations ns",
              "proxy_note": PROXY_NOTE, "score_or_formal_acceptance": False, "arms": {}}
    for arm, batch in batches.items():
        window, _ = closures[arm]
        audit.json_file(batch / "window.json")
        audit.json_file(batch / "native/closed.json")
        if window.get("state") != "complete" or window.get("exit_code") != 0 or window.get("planned_requests") != expected:
            audit.bad("window_failed_or_count_mismatch", {"arm": arm, "state": window.get("state")})
        traces, gateway_ids = _traces(audit, batch, arm, set(planned))
        access, startup, unselected = _access(audit, batch, gateway_ids) if arm == "l3" else ({}, [], None)
        rows = []
        for ordinal, identity in enumerate(planned):
            item = traces.get(identity, {})
            logged = access.get(item.get("gateway_request_id"))
            row = analyze_connection(item.get("trace", {}), logged)
            row.update(ordinal=ordinal, session_id=identity, cohort=labels.get(identity),
                       client_uuid=item.get("client_uuid"), gateway_request_id=item.get("gateway_request_id"),
                       trace_line=item.get("trace_line"), access_line=logged.get("access_line") if logged else None,
                       cache_status=item.get("cache_status"))
            if row["invalid_fields"] or row["connection_kind"] == "conflicting_new_and_reused":
                audit.bad("invalid_connection_timing", {"arm": arm, "id": identity, "fields": row["invalid_fields"]})
            if arm == "l3" and row["connection_kind"] in ("new", "partial_new") and row["gateway_accept_return_unix_ns"] is None:
                audit.bad("new_connection_accept_epoch_missing", identity)
            rows.append(row)
        debug_path = batch / "native/accept-timing-after.json"
        debug = audit.json_file(debug_path) if debug_path.is_file() else None
        queue = kernel_queue_snapshot(debug)
        if queue is not None and queue.get("supported") is False and any(queue.get(key) is not None for key in ("max", "last")):
            audit.bad("unsupported_kernel_queue_has_nonnull_values", arm)
        phase_path = batch / "native/latency-phases-after.json"
        if phase_path.is_file():
            audit.json_file(phase_path)  # Binding only; aggregated phases are not connection timestamps.
        receipt = _debug_receipt(audit, batch) if arm == "l3" else None
        result["arms"][arm] = {"summary": _summary(rows), "rows": rows, "gateway_startup": startup,
                               "unselected_gateway_requests": unselected,
                               "kernel_accept_queue": queue, "accept_debug_snapshot_present": debug is not None,
                               "debug_capture_receipt": receipt}
    audit.unchanged()
    for path, binding in audit.inputs.items():
        try:
            if sha256(path) != binding.get("sha256"):
                audit.bad("input_changed_during_verification", path)
        except OSError as error:
            audit.bad("input_changed_during_verification", {"path": path, "error": str(error)})
    gateway_rows = result["arms"]["l3"]["rows"]
    late_callback = [r for r in gateway_rows if r["accept_minus_connect_end_ns"] is not None
                     and r["accept_minus_connect_end_ns"] <= -100_000_000]
    after_accept = [r for r in gateway_rows if r["gateway_accept_return_to_active_ns"] is not None
                    and r["gateway_accept_return_to_active_ns"] >= 100_000_000]
    result["interpretation"] = {
        "B_compatible_accept_at_least100ms_before_client_connect_end": len(late_callback),
        "A_compatible_post_accept_to_active_at_least100ms": len(after_accept),
        "A": "Accept gaps/waits and post-Accept composites can locate server delay but do not prove kernel backlog, handshake or Go scheduling cause.",
        "B": "An early Accept versus late connection-end callback is compatible with client resumption delay; without independent kernel and event-loop/tokenizer events it cannot prove callback/tokenizer backpressure.",
        "counterexamples": ["Clock skew/conversion and server scheduling can affect signed differences.",
                            "Accept-to-active includes delayed client bytes, read/parse and scheduling.",
                            "Early HIT overlap alone is temporal correlation; A and B may coexist.",
                            "500ms timing bands are not proof of SYN retransmission or backlog exhaustion."],
        "unmeasured": ["kernel handshake/completion/retransmission timestamps", "Windows accept queue depth",
                       "client event-loop/tokenizer stalls", "pure connection-goroutine scheduling wait"],
        "root_cause": "unresolved; diagnostic proxies only",
    }
    result.update(passed=not audit.issues, issues=dict(audit.issues), examples=dict(audit.examples), inputs=audit.inputs)
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, required=True)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    result = verify_pair(args.root)
    if args.output:
        with args.output.open("x", encoding="utf-8") as stream:
            json.dump(result, stream, ensure_ascii=False, indent=2)
            stream.write("\n")
        print(json.dumps({"passed": result["passed"], "issues": result["issues"], "output": str(args.output)}))
    else:
        print(json.dumps(result, ensure_ascii=False))
    raise SystemExit(0 if result["passed"] else 1)
