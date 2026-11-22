"""Offline V3 audit of existing CLOSED CapturedV1 windows; never activates load."""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
import json
import math
from pathlib import Path

from independent_verify import Audit, decode_sse, metric, payload_digest, require_closed, sha256


SCOPE = "nonscore_miss_diagnostic"
EVENT_FIELDS = ("upstream_first_visible", "downstream_first_visible_flush_return",
                "response_terminal", "handler_finalize")
ATTEMPT_FIELDS = ("adapter_dispatch", "wrote_request_first", "wrote_request_last",
                  "wrote_request_count", "write_errors")
TERMINAL_KINDS = ("", "nonstream_write_return", "cache_response_write_return",
                  "sse_done_flush_return", "live_sse_done_flush_return")
DEPENDENCIES = ("embedding", "vector", "rerank")
SEMANTIC_REASONS = ("admission_rejected", "stage2_admission_rejected", "missing_slot", "low_margin")
DURATION_FIELDS = ("caller_ns", "gate_wait_ns", "shared_wait_ns", "work_ns", "remaining_ns")
RPC_FIELDS = ("rpc_started", "rpc_done")
MODES = ("", "direct", "memo", "new", "join", "rejected", "refresh_retry", "speculative")
STATUSES = ("", "completed", "canceled", "deadline", "failed")
GATES = ("", "not_required", "acquired", "canceled", "deadline", "error", "busy_unclassified",
         "continuation_waiting", "priority_race", "pool_full", "acquire_timeout", "retired_capacity")
SITES = ("", "entry", "workflow", "query_pool", "embedding", "vector", "rerank")
SUBGATES = tuple(sorted(set(GATES) | {"breaker_open", "min_budget", "unlimited", "capacity", "busy_unobserved"}))
SCALAR_SCHEMA = {
    "v": 1, "switch": "metrics.latency_phases.enabled", "max_attempts": 2,
    "handler_enter_unix_ns": "mandatory actual handler-start UnixNano integer>=0",
    "event": {"unix_ns": "actual event UnixNano integer>=0", "elapsed_ns": "handler-local monotonic ns integer>=0"},
    "event_null": "unobserved; measured zero remains zero; epochs are auxiliary, never projected or subtracted as causal segments",
    "gateway_observation": {"v": 1, "attempts": "null or list of at most2 attempts; preserve null",
        "attempt_fields": list(ATTEMPT_FIELDS), "attempt_events": list(ATTEMPT_FIELDS[:3]),
        "attempt_counts": "wrote_request_count/write_errors integer>=0; count0 does not prove no actual writes",
        "events": list(EVENT_FIELDS), "handler_finalize": "mandatory actual event; not handler return or EOF",
        "response_terminal_kind": list(TERMINAL_KINDS)},
    "semantic_observation": {"v": 1,
        "admission": {"site": list(SITES), "subgate": list(SUBGATES), "wait_ns": "integer>=0|null",
                      "remaining_ns": "signed integer|null"},
        "dependencies": list(DEPENDENCIES), "dependency": {"mode": list(MODES), "status": list(STATUSES),
            "gate": list(GATES), **{key: "signed integer|null" if key == "remaining_ns" else "integer>=0|null"
                                   for key in DURATION_FIELDS},
            "rpc_started": "bool|null", "rpc_done": "bool|null"},
        "null": "allowed before private lookup: exact hits/disabled/gated; no fabricated zero",
        "eligibility": {"known": "L3 HIT or semantic_reason in admission_rejected/stage2_admission_rejected/missing_slot/low_margin requires a snapshot with observed facts; admission rejection also requires site/subgate witnesses, while unobserved durations/RPC remain null",
                        "unknown": "Other paths without a snapshot remain eligible_unknown; whole-arm absence fails activation"}},
    "coverage": "Every scalar reports observed/eligible/total and eligible_unknown; request reports, not unique worker counts",
    "activation": "Whole-arm absent snapshots or v1 snapshots containing only empty/null facts fail; measured0 andFalse are observed",
    "unobserved_shared_worker": "refresh_retry keeps caller/status/gate/remaining, worker durations and RPC stay null; speculative keeps mode/status/caller only, gate empty and other durations/RPC null; missing optional segment endpoints remain eligible_unknown",
    "overlap": "caller/shared_wait/gate_wait/work may nest or overlap; new/join RPC flags describe shared work and are never summed as RPC totals",
    "forbidden": "full SemanticTrace, candidate/body/vector payloads; no opaque-ID timing or logger.ts-duration; no P99 subtraction",
}
OFFLINE_RULES = {
    "version": 3, "capture_version": 1, "new_requests": False,
    "only_exception": "cache_status=MISS and semantic_reason=missing_slot with present valid v1 snapshot and every admission/worker fact empty/null may pass the per-request any-facts gate; HIT/L3 retains its original any-facts gate",
    "interpretation": "Snapshot proves lookup observation; no separate Stage1 witness exists. Stage2 admission/component eligibility remains unknown, not false or zero.",
    "preserved": "Missing snapshot, HIT, admission rejection site/subgate, low_margin, worker truth constraints and whole-arm facts activation gates unchanged.",
}


def _shape(value, fields, path, issues):
    if not isinstance(value, dict):
        issues.append(path + ":object_required")
        return {}
    if set(value) != set(fields):
        issues.append(path + ":field_set_mismatch")
    return value


def _integer(value, path, issues, *, signed=False, nullable=True):
    if value is None and nullable:
        return None
    if type(value) is not int or (not signed and value < 0):
        issues.append(path + ":integer_required")
        return None
    return value


def _enum(value, allowed, path, issues):
    if not isinstance(value, str) or value not in allowed:
        issues.append(path + ":unknown_enum")
        return None
    return value


def _event(value, path, issues):
    if value is None:
        return None
    obj = _shape(value, ("unix_ns", "elapsed_ns"), path, issues)
    return {key: _integer(obj.get(key), path + "." + key, issues, nullable=False)
            for key in ("unix_ns", "elapsed_ns")}


def _full_trace(value):
    if isinstance(value, dict):
        if any(str(key).lower() in ("semantictrace", "semantic_trace", "l3_trace") for key in value):
            return True
        return any(_full_trace(child) for child in value.values())
    return isinstance(value, list) and any(_full_trace(child) for child in value)


def validate_gateway(access):
    """Return white-listed immutable-shape data and issue codes, never log payloads."""
    issues = []
    _integer(access.get("handler_enter_unix_ns"), "handler_enter_unix_ns", issues, nullable=False)
    if _full_trace(access):
        issues.append("full_semantic_trace_present")
    value = access.get("gateway_observation")
    if value is None:
        return None, issues + ["gateway_observation:missing"]
    obj = _shape(value, ("v", "attempts", *EVENT_FIELDS, "response_terminal_kind"), "gateway_observation", issues)
    if type(obj.get("v")) is not int or obj.get("v") != 1:
        issues.append("gateway_observation:v1_required")
    result = {"v": 1 if type(obj.get("v")) is int and obj.get("v") == 1 else None}
    attempts = obj.get("attempts")
    result["attempts"] = None
    if attempts is not None:
        if not isinstance(attempts, list) or len(attempts) > 2:
            issues.append("gateway_observation.attempts:bounded_list_required")
        else:
            result["attempts"] = []
            for index, attempt in enumerate(attempts):
                path = "gateway_observation.attempts." + str(index)
                item = _shape(attempt, ATTEMPT_FIELDS, path, issues)
                clean = {key: _event(item.get(key), path + "." + key, issues) for key in ATTEMPT_FIELDS[:3]}
                clean.update({key: _integer(item.get(key), path + "." + key, issues, nullable=False)
                              for key in ATTEMPT_FIELDS[3:]})
                if clean["adapter_dispatch"] is None:
                    issues.append(path + ":dispatch_missing")
                count, errors = clean["wrote_request_count"], clean["write_errors"]
                if count is not None and errors is not None and errors > count:
                    issues.append(path + ":errors_exceed_callbacks")
                if count == 0 and any(clean[key] is not None for key in ("wrote_request_first", "wrote_request_last")):
                    issues.append(path + ":zero_count_has_callback_event")
                if count is not None and count > 0 and any(clean[key] is None for key in ("wrote_request_first", "wrote_request_last")):
                    issues.append(path + ":callback_event_missing")
                result["attempts"].append(clean)
    result.update({key: _event(obj.get(key), "gateway_observation." + key, issues) for key in EVENT_FIELDS})
    result["response_terminal_kind"] = _enum(obj.get("response_terminal_kind"), TERMINAL_KINDS,
                                              "gateway_observation.response_terminal_kind", issues)
    if result["handler_finalize"] is None:
        issues.append("gateway_observation.handler_finalize:missing")
    if (result["response_terminal"] is None) != (result["response_terminal_kind"] == ""):
        issues.append("gateway_observation.response_terminal:kind_witness_mismatch")
    return result, issues


def validate_semantic(snapshot):
    """Absent snapshots are allowed here; verify_pair determines path eligibility."""
    if snapshot is None:
        return None, []
    issues = []
    obj = _shape(snapshot, ("v", "admission", *DEPENDENCIES), "semantic_observation", issues)
    if type(obj.get("v")) is not int or obj.get("v") != 1:
        issues.append("semantic_observation:v1_required")
    result = {"v": 1 if type(obj.get("v")) is int and obj.get("v") == 1 else None}
    adm = _shape(obj.get("admission"), ("site", "subgate", "wait_ns", "remaining_ns"), "admission", issues)
    result["admission"] = {"site": _enum(adm.get("site"), SITES, "admission.site", issues),
        "subgate": _enum(adm.get("subgate"), SUBGATES, "admission.subgate", issues),
        "wait_ns": _integer(adm.get("wait_ns"), "admission.wait_ns", issues),
        "remaining_ns": _integer(adm.get("remaining_ns"), "admission.remaining_ns", issues, signed=True)}
    for name in DEPENDENCIES:
        dep = _shape(obj.get(name), ("mode", "status", "gate", *DURATION_FIELDS, *RPC_FIELDS), name, issues)
        clean = {key: _enum(dep.get(key), allowed, name + "." + key, issues)
                 for key, allowed in (("mode", MODES), ("status", STATUSES), ("gate", GATES))}
        clean.update({key: _integer(dep.get(key), name + "." + key, issues, signed=key == "remaining_ns")
                      for key in DURATION_FIELDS})
        for key in RPC_FIELDS:
            value = dep.get(key)
            if value is not None and type(value) is not bool:
                issues.append(name + "." + key + ":bool_or_null_required")
                value = None
            clean[key] = value
        started, done = clean["rpc_started"], clean["rpc_done"]
        if (started is None) != (done is None) or (done is True and started is False):
            issues.append(name + ":rpc_observation_inconsistent")
        if clean["mode"] == "memo" and (started is not False or done is not False):
            issues.append(name + ":memo_rpc_flags_must_be_false")
        if clean["mode"] in ("speculative", "refresh_retry") and (started is not None or done is not None):
            issues.append(name + ":unobserved_shared_worker_rpc_flags_must_be_null")
        if clean["mode"] in ("speculative", "refresh_retry"):
            unknown = ("gate_wait_ns", "shared_wait_ns", "work_ns")
            if clean["mode"] == "speculative":
                unknown += ("remaining_ns",)
                if clean["gate"] != "":
                    issues.append(name + ":speculative_gate_must_be_empty")
            for key in unknown:
                if clean[key] is not None:
                    issues.append(name + ":unobserved_shared_worker_duration_must_be_null:" + key)
        result[name] = clean
    return result, issues


def semantic_eligibility(access):
    if access.get("cache_status") == "HIT" and access.get("cache_layer") == "L3":
        return "known_l3_hit"
    if access.get("semantic_reason") in SEMANTIC_REASONS:
        return "known_semantic_reason:" + access["semantic_reason"]
    return "observed_snapshot" if access.get("semantic_observation") is not None else "eligible_unknown"


def semantic_has_facts(snapshot):
    return snapshot is not None and any(value is not None and value != ""
        for name in ("admission", *DEPENDENCIES) for value in snapshot[name].values())


def _elapsed(event):
    return event.get("elapsed_ns") if isinstance(event, dict) else None


def _segments(observation, issues):
    if observation is None:
        return {"attempts": None, "handler_to_finalize_ns": None, "upstream_to_downstream_visible_ns": None,
                "downstream_visible_to_terminal_ns": None, "terminal_to_finalize_ns": None}
    def difference(end, begin, label):
        a, b = _elapsed(end), _elapsed(begin)
        if a is None or b is None:
            return None
        if a < b:
            issues.append("elapsed_order:" + label)
        return a - b
    attempts = observation["attempts"]
    local = None if attempts is None else [{
        "handler_to_dispatch_ns": _elapsed(attempt["adapter_dispatch"]),
        "dispatch_to_first_write_callback_ns": difference(attempt["wrote_request_first"], attempt["adapter_dispatch"], "dispatch_to_write"),
        "first_to_last_write_callback_ns": difference(attempt["wrote_request_last"], attempt["wrote_request_first"], "first_to_last_write")}
        for attempt in attempts]
    return {"attempts": local, "handler_to_finalize_ns": _elapsed(observation["handler_finalize"]),
        "upstream_to_downstream_visible_ns": difference(observation["downstream_first_visible_flush_return"], observation["upstream_first_visible"], "upstream_to_downstream"),
        "downstream_visible_to_terminal_ns": difference(observation["response_terminal"], observation["downstream_first_visible_flush_return"], "visible_to_terminal"),
        "terminal_to_finalize_ns": difference(observation["handler_finalize"], observation["response_terminal"], "terminal_to_finalize")}


def _stats(values):
    values = sorted(value for value in values if type(value) is int)
    return {"observed": len(values), "min": values[0] if values else None,
            "max": values[-1] if values else None, "mean": sum(values) / len(values) if values else None,
            **{label: values[math.ceil(len(values) * q) - 1] if values else None
               for label, q in (("p50", .5), ("p90", .9), ("p99", .99))}}


def _coverage(rows):
    total, table, values = len(rows), {}, defaultdict(list)
    def add(name, value, eligible=True, unknown=False):
        item = table.setdefault(name, {"observed": 0, "eligible": 0, "total": 0, "eligible_unknown": 0})
        item["total"] += 1
        observed = value is not None and value != ""
        item["eligible"] += bool(eligible or observed)
        item["eligible_unknown"] += bool(unknown and not observed)
        item["observed"] += observed
        if type(value) is int:
            values[name].append(value)
    for row in rows:
        add("handler_enter_unix_ns", row["handler_enter_unix_ns"])
        gateway, semantic = row["gateway_observation"], row["semantic_observation"]
        add("gateway_observation.v", gateway.get("v") if gateway else None)
        terminal = gateway.get("response_terminal") if gateway else None
        add("gateway.response_terminal_kind", gateway.get("response_terminal_kind") if gateway else None,
            terminal is not None, terminal is None)
        for name in EVENT_FIELDS:
            for key in ("unix_ns", "elapsed_ns"):
                event = gateway.get(name) if gateway else None
                add("gateway." + name + "." + key, event.get(key) if event else None,
                    name == "handler_finalize" or event is not None,
                    name != "handler_finalize" and event is None)
        attempts = gateway.get("attempts") if gateway else None
        for attempt in attempts or []:
            for key in ATTEMPT_FIELDS:
                value = attempt[key]
                if key in ATTEMPT_FIELDS[:3]:
                    for component in ("unix_ns", "elapsed_ns"):
                        add("attempt." + key + "." + component, value.get(component) if value else None)
                else:
                    add("attempt." + key, value)
        known = row["semantic_eligibility"] != "eligible_unknown"
        add("semantic_observation.v", semantic.get("v") if semantic else None, known, not known)
        for name, fields in (("admission", ("site", "subgate", "wait_ns", "remaining_ns")),
                             *((dep, ("mode", "status", "gate", *DURATION_FIELDS, *RPC_FIELDS)) for dep in DEPENDENCIES)):
            obj = semantic.get(name, {}) if semantic else {}
            entered = bool(obj.get("site") if name == "admission" else obj.get("mode") or obj.get("status") or obj.get("caller_ns") is not None)
            if name == "admission" and row.get("semantic_reason") in SEMANTIC_REASONS[:2]:
                entered = True
            for key in fields:
                add("semantic." + name + "." + key, obj.get(key), entered, not entered)
        segments = row["segments_ns"]
        for key, value in segments.items():
            if key != "attempts":
                mandatory = key == "handler_to_finalize_ns"
                add("segment." + key, value, mandatory or value is not None, not mandatory and value is None)
    for name, item in table.items():
        item["missing"] = item["total"] - item["observed"]
        item["unit_of_total"] = "actual_attempt_reports" if name.startswith("attempt.") else "request_reports"
        if name in values and not name.endswith("unix_ns") and not name.endswith("_count") and not name.endswith("write_errors"):
            item["distribution_ns"] = _stats(values[name])
    for key in ATTEMPT_FIELDS:
        names = ["attempt." + key + "." + component for component in ("unix_ns", "elapsed_ns")] if key in ATTEMPT_FIELDS[:3] else ["attempt." + key]
        for name in names:
            table.setdefault(name, {"observed": 0, "eligible": 0, "total": 0, "eligible_unknown": 0,
                                    "missing": 0, "unit_of_total": "actual_attempt_reports"})
    return {"requests": total, "fields": table,
            "semantic_eligibility": dict(Counter(row["semantic_eligibility"] for row in rows)),
            "note": "Eligible means helper/path entered, not guaranteed observation. Null is never zero. Shared worker reports are duplicated per request and are not additive RPC/work totals."}


def verify_pair(root, expected=8192):
    root = Path(root).resolve(strict=True)
    if type(expected) is not int or expected < 2 or expected % 2:
        raise ValueError("Expected request count must be positive and even")
    batches = {arm: root / "batches" / ("miss-" + arm) for arm in ("baseline", "l3")}
    closed = {arm: require_closed(batch) for arm, batch in batches.items()}
    audit = Audit()
    protocol = audit.json_file(root / "protocol.json")
    if protocol.get("scope") != SCOPE or protocol.get("requests_per_arm") != expected:
        raise ValueError("MISS diagnostic protocol scope/count mismatch")
    if protocol.get("scalar_marker_schema") != SCALAR_SCHEMA:
        audit.bad("frozen_scalar_schema_mismatch")
    planned, labels = {}, {}
    for number, record in audit.lines(root / "requests.jsonl"):
        identity = record.get("session_id")
        if not identity or identity in planned:
            audit.bad("duplicate_or_missing_planned_id", number)
        planned[identity] = {"ordinal": number - 1, "payload_sha256": payload_digest(record.get("payload") or {})}
    for _, record in audit.lines(root / "labels.jsonl"):
        identity = record.get("session_id")
        if identity in labels:
            audit.bad("duplicate_label_id", identity)
        labels[identity] = record.get("cohort")
    if len(planned) != expected or set(labels) != set(planned) or Counter(labels.values()) != {"NEW": expected // 2, "REPEAT": expected // 2}:
        audit.bad("planned_identity_count_or_ratio_mismatch")
    for name, key in (("requests.jsonl", "workload_sha256"), ("labels.jsonl", "labels_sha256")):
        if protocol.get(key) != audit.inputs[str((root / name).resolve())]["sha256"]:
            audit.bad("frozen_input_hash_mismatch", name)
    result = {"schema": "routecache_miss_scalar_analysis_v3", "scope": SCOPE, "expected_requests_per_arm": expected,
              "scalar_schema": SCALAR_SCHEMA, "offline_validation_rules": OFFLINE_RULES,
              "offline_validator_sha256": sha256(Path(__file__).resolve()),
              "score_or_formal_acceptance": False, "arms": {}}
    for arm, batch in batches.items():
        window, _ = closed[arm]
        audit.json_file(batch / "window.json")
        audit.json_file(batch / "native/closed.json")
        if window.get("state") != "complete" or window.get("exit_code") != 0 or window.get("planned_requests") != expected:
            audit.bad("window_incomplete_or_count_mismatch", arm)
        native = audit.json_file(batch / "artifacts/profile_export_aiperf.json")
        if (native.get("is_complete") is not True or native.get("was_cancelled") is not False
                or native.get("error_summary") != [] or metric(native, "request_count") != expected
                or metric(native, "completed_request_count") != expected or metric(native, "request_error_rate") != 0):
            audit.bad("native_complete_count_or_error_mismatch", arm)
        traces, trace_ids, gateway_ids = {}, set(), set()
        for line, record in audit.lines(batch / "artifacts/profile_export.jsonl.gz"):
            meta, trace = record.get("metadata") or {}, record.get("trace_data") or {}
            client, identity = meta.get("x_request_id"), meta.get("conversation_id")
            if not client or client in traces or not identity or identity in trace_ids or identity not in planned:
                audit.bad("trace_identity_missing_duplicate_or_unplanned", {"arm": arm, "line": line})
            trace_ids.add(identity)
            if meta.get("benchmark_phase", "profiling") != "profiling":
                audit.bad("unexpected_trace_phase", arm)
            headers = {str(key).lower(): value for key, value in (trace.get("response_headers") or {}).items()}
            gateway = headers.get("x-request-id")
            if arm == "l3":
                if not gateway or gateway in gateway_ids:
                    audit.bad("gateway_response_id_missing_or_duplicate", line)
                gateway_ids.add(gateway)
            traces[client] = {"id": identity, "line": line, "gateway": gateway, "status": trace.get("response_status_code"),
                              "error": bool(record.get("error")), "cache_status": headers.get("x-cache-status"),
                              "cache_layer": headers.get("x-cache-layer"), "cache_outcome": headers.get("x-cache-outcome")}
        if trace_ids != set(planned) or len(traces) != expected:
            audit.bad("trace_full_identity_set_mismatch", arm)
        access = {}
        if arm == "l3":
            for line, record in audit.lines(batch / "native/gateway.stdout.log.gz", allow_banner=True):
                if not isinstance(record, dict) or record.get("msg") != "request" or record.get("request_id") not in gateway_ids:
                    continue
                identity = record["request_id"]
                if identity in access:
                    audit.bad("duplicate_gateway_access_id", identity)
                gateway, issues = validate_gateway(record)
                semantic, semantic_issues = validate_semantic(record.get("semantic_observation"))
                eligibility = semantic_eligibility(record)
                empty_missing_slot = (record.get("cache_status") == "MISS" and record.get("semantic_reason") == "missing_slot" and semantic is not None
                                      and not semantic_issues and not semantic_has_facts(semantic))
                if semantic is None and eligibility.startswith("known_"):
                    issues.append("semantic_observation:missing_on_known_semantic_path")
                elif eligibility.startswith("known_") and not semantic_has_facts(semantic) and not empty_missing_slot:
                    issues.append("semantic_observation:no_observed_facts_on_known_semantic_path")
                if semantic is not None and record.get("semantic_reason") in SEMANTIC_REASONS[:2]:
                    if not semantic["admission"]["site"] or not semantic["admission"]["subgate"]:
                        issues.append("admission_observation:missing_rejection_site_or_subgate")
                segments = _segments(gateway, issues)
                for issue in issues + semantic_issues:
                    audit.bad("scalar_schema:" + issue, identity)
                enter = record.get("handler_enter_unix_ns")
                access[identity] = {"line": line, "handler_enter_unix_ns": enter if type(enter) is int and enter >= 0 else None,
                    "gateway_observation": gateway, "semantic_observation": semantic, "semantic_eligibility": eligibility,
                    "empty_missing_slot_snapshot_allowed": empty_missing_slot,
                    "segments_ns": segments, "schema_valid": not issues and not semantic_issues,
                    **{key: record.get(key) for key in ("status", "cache_status", "cache_layer", "cache_outcome", "semantic_reason")}}
            if set(access) != gateway_ids:
                audit.bad("gateway_access_full_identity_set_mismatch", {"expected": len(gateway_ids), "observed": len(access)})
            if not any(item["semantic_observation"] is not None for item in access.values()):
                audit.bad("semantic_observer_enabled_but_whole_arm_absent")
            elif not any(semantic_has_facts(item["semantic_observation"]) for item in access.values()):
                audit.bad("semantic_observer_snapshots_have_no_observed_facts")
        rows, seen_ids, seen_clients = [], set(), set()
        for line, record in audit.lines(batch / "artifacts/profile_export_raw.jsonl.gz"):
            meta = record.get("metadata") or {}
            client, identity = meta.get("x_request_id"), meta.get("conversation_id")
            if not client or client in seen_clients or not identity or identity in seen_ids or identity not in planned:
                audit.bad("raw_identity_missing_duplicate_or_unplanned", {"arm": arm, "line": line})
            seen_ids.add(identity)
            seen_clients.add(client)
            traced, plan = traces.get(client), planned.get(identity, {})
            if traced is None or traced["id"] != identity:
                audit.bad("raw_uuid_trace_identity_join_failed", {"arm": arm, "line": line})
                traced = {}
            if meta.get("benchmark_phase", "profiling") != "profiling":
                audit.bad("unexpected_raw_phase", arm)
            if plan.get("payload_sha256") != payload_digest(record.get("payload") or {}):
                audit.bad("raw_frozen_payload_mismatch", identity)
            decoded = decode_sse(record)
            if decoded["errors"] or traced.get("error") or traced.get("status") != record.get("status"):
                audit.bad("raw_incomplete_or_trace_status_mismatch", {"arm": arm, "line": line, "errors": decoded["errors"]})
            gateway_id = traced.get("gateway")
            logged = access.get(gateway_id) if arm == "l3" else None
            if arm == "l3" and logged is None:
                audit.bad("raw_gateway_access_join_missing", identity)
            if logged:
                for key in ("status", "cache_status", "cache_layer", "cache_outcome"):
                    if (logged.get(key) or "") != (traced.get(key) or ""):
                        audit.bad("header_access_mismatch:" + key, identity)
            row = {"ordinal": plan.get("ordinal"), "session_id": identity, "client_uuid": client,
                "gateway_request_id": gateway_id, "cohort": labels.get(identity), "raw_line": line,
                "trace_line": traced.get("line"), "log_line": logged.get("line") if logged else None,
                "native_http_status": record.get("status"), "raw_complete": not decoded["errors"],
                "client_timing": {key: decoded[key] for key in ("start_ns", "end_ns", "ttft_ms", "tpot_ms", "completion_units")}}
            if logged:
                row.update({key: logged[key] for key in ("handler_enter_unix_ns", "gateway_observation", "semantic_observation",
                    "semantic_eligibility", "empty_missing_slot_snapshot_allowed", "segments_ns", "schema_valid", "cache_status", "cache_layer", "cache_outcome", "semantic_reason")})
            rows.append(row)
        if seen_ids != set(planned) or len(rows) != expected or seen_clients != set(traces):
            audit.bad("raw_trace_full_identity_set_mismatch", arm)
        scalar_rows = [row for row in rows if "gateway_observation" in row]
        result["arms"][arm] = {"matched_rows": len(scalar_rows) if arm == "l3" else len(rows), "rows": rows,
                               "coverage": _coverage(scalar_rows) if arm == "l3" else None}
    audit.unchanged()
    for path, binding in audit.inputs.items():
        if sha256(path) != binding.get("sha256"):
            audit.bad("input_changed_during_verification", path)
    result.update(passed=not audit.issues, schema_valid=not any(key.startswith("scalar_schema:") for key in audit.issues),
                  issues=dict(audit.issues), examples=dict(audit.examples), inputs=audit.inputs,
                  unverified=["Cross-process epochs are auxiliary and never form local causal segments.",
                    "Dependency caller/gate/shared/work windows overlap; request reports do not count unique shared workers or RPCs.",
                    "Absent dispatch/visible/terminal events on replay, nonstream or early errors are not invented.",
                    "Flush/write returns do not prove client receipt; finalize is neither EOF nor handler return.",
                    "Unknown semantic eligibility remains unknown; no aggregate P99 subtraction or root-cause assertion."])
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
