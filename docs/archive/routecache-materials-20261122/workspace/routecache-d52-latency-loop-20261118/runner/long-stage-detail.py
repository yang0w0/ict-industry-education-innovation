"""Full-window, request-level timing evidence from private native archives."""

from collections import Counter, defaultdict
from contextlib import nullcontext
import gzip
import hashlib
import json
import math
import os
from pathlib import Path
import tempfile

from cpu_chain_report import (BACKENDS, CHAIN, PORTS, STAGES, TO_NS, describe, direct_port,
                              event_index, index_rows, is_hash, is_time, key_hash, ns_value, records)
from cpu_step_report import (HTTP_FIELDS, STEP_FIELDS, http_sample, indexes as step_indexes,
                             nonnegative, step_sample)


NS_MS = 1_000_000
NS_MINUTE = 60_000 * NS_MS
CACHE = {"HIT", "MERGED", "MISS", "BYPASS", "ERROR", "UNKNOWN", "DISABLED"}
LAYERS = {"L1", "L2", "L3", "MERGE"}
REASONS = {
    "accepted", "answer_unproved", "canceled", "dependency_error", "empty_question",
    "fence_conflict", "low_margin", "low_score", "missing_slot", "negation_conflict",
    "no_candidates", "repeat_miss", "shadow_observed", "slot_conflict", "source_evidence_changed",
    "source_singleton", "source_uncorroborated", "stage1_no_fence_entries", "stage1_no_key_overlap",
    "stage2_admission_rejected", "target_mismatch", "timeout",
}
GATEWAY_TOP = (
    "gateway_auth", "gateway_parse", "cache_exact", "cache_semantic", "queue_wait",
    "dispatch", "retry", "upstream_headers", "first_token",
)
GATEWAY_CHILDREN = ("conn_wait", "backend_queue", "prefill", "decode", "batch_wait", "prefill_interference")
SEMANTIC_CLOCKS = {
    "admission": ("wait_ns", "remaining_ns"),
    **dict.fromkeys(("embedding", "vector", "rerank"),
                    ("caller_ns", "gate_wait_ns", "shared_wait_ns", "work_ns", "remaining_ns")),
}
CLIENT_TRACE_INTERVALS = {
    "client_http_pool_wait": ("connection_pool_wait_start_ns", "connection_pool_wait_end_ns"),
    "client_http_connect": ("tcp_connect_start_ns", "tcp_connect_end_ns"),
    "client_http_dns": ("dns_lookup_start_ns", "dns_lookup_end_ns"),
    "client_http_send": ("request_send_start_ns", "request_send_end_ns"),
    "client_http_headers_write": ("request_send_start_ns", "request_headers_sent_ns"),
    "client_http_write_to_headers": ("request_send_end_ns", "response_headers_received_ns"),
    "client_http_headers_to_first_bytes": ("response_headers_received_ns", "response_receive_start_ns"),
    "client_http_receive": ("response_receive_start_ns", "response_receive_end_ns"),
}
CLIENT_TRACE_FIELDS = {k for interval in CLIENT_TRACE_INTERVALS.values() for k in interval} | {
    "error_timestamp_ns", "connection_reused_ns", "dns_cache_hit_ns",
}
GATEWAY_WALL = (
    "handler_enter_unix_ns", "cache_join_enter_unix_ns", "cache_join_wake_unix_ns",
    "cache_leader_complete_unix_ns", "cache_first_write_unix_ns",
)
GATEWAY_ELAPSED = (
    "upstream_attempt_dispatch_elapsed_ns", "first_visible_ttft_ns", "upstream_first_visible_ttft_ns",
    "semantic_overlap_lookup_start_elapsed_ns", "semantic_overlap_lookup_done_elapsed_ns",
)
GATEWAY_CALLBACKS = (
    "upstream_first_visible", "downstream_first_visible_flush_return", "response_terminal", "handler_finalize",
)
SOURCE_TIMES = ("stored_at_unix_ns", "expires_at_unix_ns", "snapshot_check_unix_ns", "eligibility_checked_at_unix_ns")


def _map(value):
    return value if isinstance(value, dict) else {}


def _list(value):
    return value if isinstance(value, list) else ()


def _id(value):
    return value if isinstance(value, str) and 0 < len(value) <= 512 else None


def _enum(value, choices):
    return value if isinstance(value, str) and value in choices else None


def _label(value, choices):
    return _enum(value.upper(), choices) if isinstance(value, str) else None


def _number(value, *, signed=False):
    return type(value) in (int, float) and math.isfinite(value) and (signed or value >= 0)


def _pick(row, keys, check):
    return {key: row[key] for key in keys if check(row.get(key))}


def _put(target, key, value):
    if value is not None:
        target[key] = value


def _span(target, key, left, right, *, unit=NS_MS):
    if _number(left) and _number(right) and right >= left:
        target[key] = (right - left) / unit


def _headers(value):
    return {key.lower(): val for key, val in _map(value).items()
            if isinstance(key, str) and key.lower() in {
                "x-request-id", "x-cache-status", "x-cache-layer", "x-backend-id",
            }}


def _stream(raw, secret):
    times, identifiers = {}, set()
    start, end = raw.get("start_perf_ns"), raw.get("end_perf_ns")
    if not is_time(start):
        return times, None, "missing_issue"
    if is_time(end) and end >= start:
        times["client_raw_return"] = end
    previous, valid_link, finish_count, done_count = start, True, 0, 0
    for frame in _list(raw.get("responses")):
        if not isinstance(frame, dict):
            valid_link = False
            continue
        packets = frame.get("packets")
        if packets is None:
            data = frame.get("text")
        else:
            data = "\n".join(packet["value"] for packet in _list(packets)
                             if isinstance(packet, dict) and packet.get("name") == "data"
                             and isinstance(packet.get("value"), str))
        if not isinstance(data, str) or not data.strip():
            continue
        at = frame.get("perf_ns")
        if not is_time(at) or at < previous or (is_time(end) and at > end):
            clocks = _pick(times, ("client_raw_return", "client_first"), is_time)
            return clocks, None, "invalid_stream_order"
        previous = at
        if data.strip() == "[DONE]":
            done_count += 1
            times["client_sse_done"] = at
            continue
        try:
            message = _map(json.loads(data))
        except ValueError:
            valid_link = False
            continue
        choices = [choice for choice in _list(message.get("choices")) if isinstance(choice, dict)]
        visible = [choice for choice in choices if _map(choice.get("delta")).get("content")]
        if visible:
            times.setdefault("client_first", at)
            times["client_last_visible"] = at
            identifier = _id(message.get("id"))
            if not identifier or not identifier.startswith("chatcmpl-") or len(visible) != 1 or (
                    type(visible[0].get("index")) is not int or visible[0]["index"] != 0):
                valid_link = False
            else:
                identifiers.add(identifier)
        if any(choice.get("index") == 0 and choice.get("finish_reason") is not None for choice in choices):
            finish_count += 1
            times["client_finish_signal"] = at
    if finish_count > 1 or times.get("client_finish_signal", previous) < times.get("client_last_visible", 0):
        times.pop("client_finish_signal", None)
    if done_count > 1 or times.get("client_sse_done", previous) < times.get("client_last_visible", 0):
        times.pop("client_sse_done", None)
    if "client_first" not in times:
        return times, None, "missing_visible"
    if not valid_link or len(identifiers) != 1:
        return times, None, "ambiguous_sse_id_or_choice"
    return times, key_hash(secret, next(iter(identifiers))), "valid_visible_id"


def _meta(row):
    return _pick(_map(row.get("metadata")), ("session_num", "x_request_id", "benchmark_phase",
                 "request_start_ns", "request_end_ns"), lambda value: type(value) in (int, str))


def _native_raw(row, secret):
    timings, external, stream_status = _stream(row, secret)
    _put(timings, "issue", row.get("start_perf_ns") if is_time(row.get("start_perf_ns")) else None)
    return dict(metadata=_meta(row), timings=timings, external=external, stream_status=stream_status,
                headers=_headers(row.get("response_headers")))


def _native_metric(row):
    trace = _map(row.get("trace_data"))
    ttft = _map(_map(row.get("metrics")).get("time_to_first_token"))
    return dict(metadata=_meta(row), port=direct_port(row),
                trace=_pick(trace, CLIENT_TRACE_FIELDS, is_time), status=trace.get("response_status_code"),
                headers=_headers(trace.get("response_headers")),
                ttft_ns=ns_value(ttft.get("value"), TO_NS.get(ttft.get("unit"))))


def _native_audit(row):
    return _pick(row, ("client_request_id", "request_id", "session_num", "start_ns", "end_ns", "status",
                       "ok", "oracle_ok", "truncated", "done", "kind", "cache_status", "cache_layer", "backend",
                       "ttft_ms", "delivery_tpot_ms", "output_tokens", "terminal_time_source"),
                 lambda value: type(value) in (str, int, float, bool))


def _source_proof(access, secret):
    diagnostic = _map(access.get("l3_diagnostic"))
    if _id(diagnostic.get("request_id")) != _id(access.get("request_id")) or not diagnostic:
        return {}
    selected = [stage for stage in _list(diagnostic.get("stages"))
                if isinstance(stage, dict) and stage.get("stage") == "source_selected"]
    if len(selected) != 1:
        return {}
    source = selected[0]
    proof = _pick(source, SOURCE_TIMES, is_time)
    proof.update(_pick(source, ("unexpired_at_snapshot", "eligibility_check_time_observed"),
                       lambda value: type(value) is bool))
    if proof.get("eligibility_check_time_observed") is not True:
        proof.pop("eligibility_checked_at_unix_ns", None)
    source_id = _id(source.get("actual_point_id"))
    if source_id:
        proof["selected_point_hmac"] = key_hash(secret, "source\0" + source_id)
    return proof


def _clock_event(value):
    value = _map(value)
    result = _pick(value, ("unix_ns",), is_time)
    if nonnegative(value.get("elapsed_ns")):
        result["elapsed_ns"] = value["elapsed_ns"]
    return result


def _access(row, secret):
    observation = _map(row.get("gateway_observation"))
    attempts = []
    for item in _list(observation.get("attempts")):
        if isinstance(item, dict):
            attempt = _pick(item, ("wrote_request_count", "write_errors"), nonnegative)
            for name in ("adapter_dispatch", "wrote_request_first", "wrote_request_last"):
                event = _clock_event(item.get(name))
                if event:
                    attempt[name] = event
            attempts.append(attempt)
    callbacks = {name: event for name in GATEWAY_CALLBACKS
                 if (event := _clock_event(observation.get(name)))}
    terminal_kind = _enum(observation.get("response_terminal_kind"),
                          {"nonstream_write_return", "sse_done_flush_return"})
    _put(callbacks, "response_terminal_kind", terminal_kind)
    semantic = _map(row.get("semantic_observation"))
    dependencies = {}
    for part, clocks in SEMANTIC_CLOCKS.items():
        entry = _map(semantic.get(part))
        item = _pick(entry, clocks, lambda value: type(value) is int)
        item.update(_pick(entry, ("rpc_started", "rpc_done"), lambda value: type(value) is bool))
        _put(item, "mode", _enum(entry.get("mode"),
                                 {"direct", "memo", "new", "join", "speculation", "rejected", "refresh_retry"}))
        _put(item, "status", _enum(entry.get("status"), {"completed", "canceled", "deadline", "failed"}))
        if item:
            dependencies[part] = item
    pools = {}
    for name in ("workflow", "workflow_pool", "rerank_pool"):
        item = _map(semantic.get(name))
        fields = _pick(item, ("active_keys", "selected_limit", "limit", "used", "continuations"), nonnegative)
        fields.update(_pick(item, ("memo_hit",), lambda value: type(value) is bool))
        if fields:
            pools[name] = fields
    flags = _pick(row, ("semantic_query_observed", "semantic_complete_lookup", "semantic_decision_complete",
                        "semantic_failure_open", "semantic_timeout", "semantic_busy_skip", "semantic_overlap_enabled",
                        "queue_wait_observed", "conn_wait_observed", "stage_timing_valid", "delivery_complete"),
                  lambda value: type(value) is bool)
    return dict(attempts=attempts, callbacks=callbacks, dependencies=dependencies, pools=pools, flags=flags,
                wall=_pick(row, GATEWAY_WALL, is_time), elapsed=_pick(row, GATEWAY_ELAPSED, nonnegative),
                phases=_pick(_map(row.get("phase_segments")), (part+"_ms" for part in GATEWAY_TOP+GATEWAY_CHILDREN),
                             _number),
                facts=_pick(row, ("cache_age_ms", "semantic_query_ms", "conn_wait_ms", "queue_wait_ms",
                                  "gateway_accept_to_active_ns", "gateway_active_to_handler_ns",
                                  "gateway_decision_started_elapsed_ms", "gateway_decision_completed_elapsed_ms"), _number),
                source=_source_proof(row, secret), retries=row.get("retries", 0),
                backend=BACKENDS.get(row.get("backend_id")) if isinstance(row.get("backend_id"), str) else None,
                status=_label(row.get("cache_status"), CACHE), layer=_label(row.get("cache_layer"), LAYERS),
                reason=_enum(row.get("semantic_reason"), REASONS),
                outcome=_enum(row.get("request_execution_selected_outcome"), {"cache", "upstream"}))


def _gateway_access(path, ids, secret):
    access, duplicates, counts = {}, set(), Counter()
    digest = hashlib.sha256()
    if not path.is_file():
        return access, duplicates, counts, None
    with path.open("rb") as stream:
        for line in stream:
            digest.update(line)
            if not line.strip():
                continue
            try:
                raw = _map(json.loads(line))
            except ValueError:
                counts["non_json_lines"] += 1
                continue
            if raw.get("msg") != "request":
                continue
            counts["request_lines"] += 1
            key = _id(raw.get("request_id"))
            if key in ids:
                if key in access:
                    duplicates.add(key)
                else:
                    access[key] = _access(raw, secret)
    counts.update(matched_ids=len(access), duplicate_ids=len(duplicates))
    return access, duplicates, counts, digest.hexdigest()


def _gateway_detail(row, access, client_clock):
    ms = row["stages_ms"]
    flags, facts = access["flags"], access["facts"]
    elapsed, wall = access["elapsed"], access["wall"]
    callbacks, attempts = access["callbacks"], access["attempts"]
    row["gateway"] = dict(elapsed_ns=elapsed, wall_ns=wall, callbacks=callbacks, attempts=attempts,
                          flags=flags, dependencies=access["dependencies"], pools=access["pools"])
    for key, value in (("semantic_reason", access["reason"]), ("selected_outcome", access["outcome"])):
        _put(row["gateway"], key, value)
    retries = access["retries"]
    if nonnegative(retries):
        row["gateway"]["retries"] = retries
    if access["source"]:
        row["cache_source"] = source = access["source"]
        _span(ms, "cache_selected_ttl_ms", source.get("stored_at_unix_ns"), source.get("expires_at_unix_ns"))
        expires, checked = source.get("expires_at_unix_ns"), source.get("snapshot_check_unix_ns")
        if is_time(expires) and is_time(checked):
            ms["cache_ttl_remaining_at_snapshot_ms"] = (expires - checked) / NS_MS
    for name, value in access["phases"].items():
        ms["gateway_phase_" + name] = value
    for name in ("gateway_accept_to_active_ns", "gateway_active_to_handler_ns"):
        if name in facts:
            ms[name[:-3] + "_ms"] = facts[name] / NS_MS
    if "cache_age_ms" in facts:
        ms["cache_age_ms"] = facts["cache_age_ms"]
    for field, flag in (("semantic_query_ms", "semantic_query_observed"), ("conn_wait_ms", "conn_wait_observed"),
                        ("queue_wait_ms", "queue_wait_observed")):
        if flags.get(flag) is True and field in facts:
            ms["gateway_" + field] = facts[field]
    _span(ms, "gateway_route_decision_ms", facts.get("gateway_decision_started_elapsed_ms"),
          facts.get("gateway_decision_completed_elapsed_ms"), unit=1)
    _span(ms, "cache_join_wait_ms", wall.get("cache_join_enter_unix_ns"), wall.get("cache_join_wake_unix_ns"))
    _span(ms, "cache_handler_to_first_write_wall_ms", wall.get("handler_enter_unix_ns"),
          wall.get("cache_first_write_unix_ns"))
    if client_clock:
        _span(ms, "client_wall_issue_to_gateway_handler_ms", row["wall_ns"].get("client_issue"),
              wall.get("handler_enter_unix_ns"))
    final = attempts[-1] if attempts else {}
    dispatch = elapsed.get("upstream_attempt_dispatch_elapsed_ns")
    attempt_dispatch = _map(final.get("adapter_dispatch")).get("elapsed_ns")
    if dispatch is None:
        dispatch = attempt_dispatch
    elif attempt_dispatch is not None and attempt_dispatch != dispatch:
        row["gateway"]["adapter_dispatch_clock_conflict"] = True
        final = {}
    _span(ms, "gateway_handler_to_last_dispatch_ms", 0, dispatch)
    _span(ms, "gateway_handler_to_first_visible_ms", 0, elapsed.get("first_visible_ttft_ns"))
    upstream_visible = elapsed.get("upstream_first_visible_ttft_ns")
    _span(ms, "gateway_last_dispatch_to_upstream_visible_ms", 0, upstream_visible)
    first_write = _map(final.get("wrote_request_first")).get("elapsed_ns")
    last_write = _map(final.get("wrote_request_last")).get("elapsed_ns")
    _span(ms, "gateway_last_dispatch_to_first_write_ms", dispatch, first_write)
    _span(ms, "gateway_last_dispatch_to_last_write_ms", dispatch, last_write)
    headers = ms.get("gateway_phase_upstream_headers_ms")
    if dispatch is not None and headers is not None:
        returned = dispatch + round(headers * NS_MS)
        elapsed["derived_adapter_return_from_phase_ns"] = returned
        _span(ms, "gateway_last_write_to_adapter_return_ms", last_write, returned)
    node_times = {name: _map(callbacks.get(name)).get("elapsed_ns") for name in GATEWAY_CALLBACKS}
    _span(ms, "gateway_handler_to_upstream_visible_callback_ms", 0, node_times["upstream_first_visible"])
    _span(ms, "gateway_handler_to_downstream_first_flush_ms", 0, node_times["downstream_first_visible_flush_return"])
    _span(ms, "gateway_upstream_visible_to_downstream_flush_ms", node_times["upstream_first_visible"],
          node_times["downstream_first_visible_flush_return"])
    _span(ms, "gateway_handler_to_response_terminal_ms", 0, node_times["response_terminal"])
    _span(ms, "gateway_downstream_flush_to_response_terminal_ms", node_times["downstream_first_visible_flush_return"],
          node_times["response_terminal"])
    _span(ms, "gateway_response_terminal_to_finalize_ms", node_times["response_terminal"], node_times["handler_finalize"])
    _span(ms, "gateway_handler_to_finalize_ms", 0, node_times["handler_finalize"])
    for part, item in access["dependencies"].items():
        for field in SEMANTIC_CLOCKS[part]:
            value = item.get(field)
            if _number(value, signed=field == "remaining_ns"):
                ms[f"semantic_{part}_{field[:-3]}_ms"] = value / NS_MS


def _event_groups(events, clock):
    hashes = hashlib.sha256()
    anchors, counts = defaultdict(list), Counter()
    for item in events:
        hashes.update(json.dumps(item, sort_keys=True, separators=(",", ":")).encode() + b"\n")
        kind = item.get("event")
        if isinstance(kind, str):
            counts[kind if kind in {*STAGES, "anchor", "engine_terminal", "engine_handoff", "http_body", "step_mismatch",
                                    "step_schedule", "step_submit", "step_worker_enter", "step_worker_return",
                                    "step_return", "step_first_accept"} else "unknown"] += 1
        if kind == "anchor":
            anchors[item.get("port"), item.get("pid")].append(item)
    same_ns = {key for key, rows in anchors.items()
               if key[0] in PORTS and is_time(key[1]) and clock.get("boot") and clock.get("time_ns_id")
               and all(item.get("process") == "engine" and item.get("boot") == clock["boot"]
                       and item.get("time_ns_id") == clock["time_ns_id"]
                       and is_time(item.get("at")) and nonnegative(item.get("perf_bracket_ns")) for item in rows)}
    terminals = defaultdict(list)
    for item in events:
        if item.get("event") != "engine_terminal":
            continue
        port, pid, external, internal = (item.get(key) for key in ("port", "pid", "external", "internal"))
        if (port, pid) not in same_ns or not is_hash(external) or not is_hash(internal) or not is_time(item.get("at")):
            counts["invalid_terminal_event"] += 1
            continue
        terminals[port, internal, external].append(item)
    chain = event_index((item for item in events if (item.get("port"), item.get("pid")) in same_ns
                         and item.get("event") in (*STAGES, "anchor")), clock)
    steps = step_indexes(events, clock)
    external_ports = defaultdict(set)
    for port, external in chain[1]:
        external_ports[external].add(port)
    return chain, steps, terminals, external_ports, dict(counts), hashes.hexdigest()


def _step_clocks(chain, step_index):
    schedules, accepts, batches, _, _, _ = step_index
    port, internal = chain["port"], chain["internal"]
    end = accepts[port, internal][0]
    matching = sorted((item for item in schedules[port, internal]
                       if item["step"] <= end["step"] and item["at"] <= end["at"]), key=lambda item: item["step"])
    out = []
    for item in matching:
        clocks = {"schedule_return_ns": item["at"]}
        if is_time(item.get("schedule_begin_at")) and item["schedule_begin_at"] <= item["at"]:
            clocks["schedule_begin_ns"] = item["schedule_begin_at"]
        step = item["step"]
        batch = (port, item["pid"], step)
        for stage in batches[batch]:
            clocks[stage["event"] + "_ns"] = stage["at"]
        if step == end["step"]:
            clocks["scheduler_first_accept_ns"] = end["at"]
        counts = _pick(item, ("request_tokens", "prompt_cursor", "prompt_tokens", "prefill_rows", "decode_rows",
                             "step_prefill_rows", "step_decode_rows", "draft_tokens"), nonnegative)
        out.append(dict(step=step, first_positive=item.get("first_positive") == 1,
                        first_accept_step=step == end["step"], monotonic_ns=clocks, counts=counts))
    return out


def _engine_http(chain, events, clock):
    if clock:
        return http_sample(chain, events)
    body = [row for row in events if row["event"] == "http_body"]
    handoff = [row for row in events if row["event"] == "engine_handoff"]
    if not body or not handoff:
        return "missing_http_or_handoff", None
    if len(body) != 1 or len(handoff) != 1 or handoff[0]["internal"] != chain["internal"]:
        return "ambiguous_http_or_handoff", None
    received, sent, queued = body[0]["at"], handoff[0]["at"], chain["enqueue"]
    if not received <= sent <= queued:
        return "nonmonotonic_http_chain", None
    return "engine_only_clock", dict(body_to_engine_handoff_ns=sent-received, engine_handoff_to_Q_ns=queued-sent)


def _engine_detail(row, port, raw, metric, gateway, occurrence, groups, clock):
    if row["group"] != "origin":
        return "not_origin"
    if type(port) is not int or port not in PORTS:
        return "missing_or_conflicting_engine_backend"
    if row["role"] == "G" and (not gateway or type(gateway["retries"]) is not int or gateway["retries"] != 0):
        return "missing_clean_gateway_attempt"
    if not raw or not metric:
        return "missing_raw_or_metric"
    own, other = raw["metadata"], metric["metadata"]
    if any(not is_time(own.get(name)) or own[name] != other.get(name)
           for name in ("request_start_ns", "request_end_ns")) or own["request_start_ns"] > own["request_end_ns"]:
        return "native_clock_metadata_mismatch"
    external = raw["external"]
    if not external:
        return raw["stream_status"]
    chain_index, step_index, terminals, external_ports, _, _ = groups
    by_int, by_ext, link_out, link_in, _, _ = chain_index
    key = (port, external)
    linked = link_in.get(key, ())
    if len(linked) > 1 or occurrence[external] != 1 or len(external_ports[external]) > 1:
        return "ambiguous_external_link"
    if not linked:
        return "missing_internal_external_link"
    internal = next(iter(linked))
    int_key = (port, internal)
    if len(link_out[int_key]) != 1:
        return "ambiguous_internal_link"
    stage_rows = defaultdict(list)
    for item in dict(by_int[int_key] + by_ext[key]).values():
        stage_rows[item["event"]].append(item["at"])
    stage_counts = {stage: len(stage_rows[stage]) for stage in STAGES}
    related = {stage: stage_rows[stage][0] for stage in STAGES if stage_counts[stage] == 1}
    row["engine"] = engine = dict(port=port, stage_counts=stage_counts, monotonic_ns=related)
    ms = row["stages_ms"]
    for name, left, right in (("engine_enqueue_to_schedule_ms", "enqueue", "schedule"),
                              ("engine_schedule_to_core_first_ms", "schedule", "core_first"),
                              ("engine_core_first_to_sse_first_ms", "core_first", "sse_first")):
        _span(ms, name, related.get(left), related.get(right))
    terminal = terminals.get((port, internal, external), ())
    engine["terminal_events"] = len(terminal)
    if len(terminal) == 1:
        end = terminal[0]
        related["engine_terminal"] = end["at"]
        last = end.get("last_core_at")
        if is_time(last) and related.get("core_first", last) <= last <= end["at"]:
            related["last_core_output"] = last
        _span(ms, "engine_core_first_to_last_output_ms", related.get("core_first"), related.get("last_core_output"))
        _span(ms, "engine_last_output_to_terminal_ms", related.get("last_core_output"), related.get("engine_terminal"))
        _span(ms, "engine_core_first_to_terminal_ms", related.get("core_first"), related.get("engine_terminal"))
    target_chain = dict(port=port, internal=internal, external=external, **raw["timings"], **related)
    mono = [target_chain[part] for part in CHAIN if part in target_chain and (part in STAGES or clock)]
    ordered = all(a <= b for a, b in zip(mono, mono[1:]))
    if clock and ordered:
        _span(ms, "client_issue_to_engine_enqueue_ms", target_chain.get("issue"), related.get("enqueue"))
        for name, left, right in (("engine_sse_first_to_client_visible_ms", "sse_first", "client_first"),
                                  ("engine_terminal_to_client_done_ms", "engine_terminal", "client_sse_done"),
                                  ("engine_last_output_to_client_last_visible_ms", "last_core_output", "client_last_visible")):
            _span(ms, name, target_chain.get(left), target_chain.get(right))
    schedules, accepts, batches, invalid, http, _ = step_index
    if "enqueue" in target_chain and "issue" in target_chain:
        http_rows = http.get((port, external), ())
        engine["http_status"], http_values = _engine_http(target_chain, http_rows, clock)
        if http_values:
            for event in http_rows:
                related[event["event"]] = event["at"]
            ms.update({"http_" + name[:-3] + "_ms": value / NS_MS for name, value in http_values.items()})
    if all(stage in target_chain for stage in ("enqueue", "schedule", "core_first")):
        engine["step_status"], sample = step_sample(target_chain, schedules, accepts, batches, invalid)
        if sample:
            engine["steps_through_first_accept"] = _step_clocks(target_chain, step_index)
            engine["step_counts"] = {name: value for name, value in sample.items() if not name.endswith("_ns")}
            ms.update({"engine_step_" + name[:-3] + "_ms": value / NS_MS for name, value in sample.items()
                       if name.endswith("_ns")})
    if clock and row["role"] == "G" and is_time(target_chain.get("issue")):
        bridge = own["request_start_ns"] - target_chain["issue"]
        timeline = row.get("gateway", {})
        attempts = timeline.get("attempts") or []
        write = _map(attempts[0].get("wrote_request_last")).get("unix_ns") if len(attempts) == 1 else None
        body = related.get("http_body")
        if is_time(write) and is_time(body):
            ms["gateway_write_to_engine_http_body_signed_ms"] = (body - (write - bridge)) / NS_MS
        handler = _map(timeline.get("wall_ns")).get("handler_enter_unix_ns")
        response = _map(timeline.get("elapsed_ns")).get("derived_adapter_return_from_phase_ns")
        queued = related.get("enqueue")
        if is_time(handler) and nonnegative(response) and is_time(queued):
            ms["gateway_adapter_return_minus_engine_enqueue_ms"] = (handler + response - bridge - queued) / NS_MS
    if not clock:
        return "client_engine_clock_unverified"
    if not ordered:
        return "nonmonotonic_client_engine_chain"
    if not all(stage in target_chain for stage in CHAIN):
        return "partial_chain"
    return "complete_chain"


def _aligned(values):
    known = {value for value in values if value is not None}
    return next(iter(known)) if len(known) == 1 else None, len(known) > 1


def _client_detail(row, raw, metric, audit):
    timings, wall, ms = row["monotonic_ns"], row["wall_ns"], row["stages_ms"]
    if raw:
        timings.update(raw["timings"])
        row["native_stream_status"] = raw["stream_status"]
    for name, field in (("client_issue", "request_start_ns"), ("client_terminal", "request_end_ns")):
        value = raw.get("metadata", {}).get(field) if raw else None
        if is_time(value):
            wall[name] = value
    for name, field in (("audited_issue", "start_ns"), ("audited_terminal", "end_ns")):
        if is_time(audit.get(field)):
            wall[name] = audit[field]
    for name, source in (("client_audited_ttft_ms", "ttft_ms"), ("client_origin_delivery_tpot_ms", "delivery_tpot_ms")):
        if _number(audit.get(source)) and (source != "delivery_tpot_ms" or row["group"] == "origin"):
            ms[name] = audit[source]
    if metric and metric["ttft_ns"] is not None:
        ms["client_native_metric_ttft_ms"] = metric["ttft_ns"] / NS_MS
    intervals = {
        "client_native_visible_ttft": ("issue", "client_first"),
        "client_visible_decode": ("client_first", "client_last_visible"),
        "client_last_visible_to_finish_signal": ("client_last_visible", "client_finish_signal"),
        "client_last_visible_to_sse_done": ("client_last_visible", "client_sse_done"),
        "client_sse_done_to_raw_return": ("client_sse_done", "client_raw_return"),
        "client_issue_to_raw_return": ("issue", "client_raw_return"),
    }
    for name, (left, right) in intervals.items():
        if name == "client_visible_decode" and timings.get(left) == timings.get(right):
            continue
        _span(ms, name + "_ms", timings.get(left), timings.get(right))
    _span(ms, "client_audited_issue_to_terminal_ms", wall.get("audited_issue"), wall.get("audited_terminal"))
    if metric:
        wall["client_http"] = trace = metric["trace"]
        for name, (left, right) in CLIENT_TRACE_INTERVALS.items():
            _span(ms, name + "_ms", trace.get(left), trace.get(right))
    row["quality"] = _pick(audit, ("ok", "oracle_ok", "truncated", "done"), lambda value: type(value) is bool)
    _put(row, "input_kind", _enum(audit.get("kind"), {"semantic", "new", "unknown"}))
    _put(row, "terminal_time_source", _enum(audit.get("terminal_time_source"), {"native_http_trace", "native_record"}))
    status = audit.get("status") if nonnegative(audit.get("status")) else (metric or {}).get("status")
    if type(status) is int and 100 <= status <= 599:
        row["http_status"] = status
    if nonnegative(audit.get("output_tokens")):
        row["native_output_token_count"] = audit["output_tokens"]


def _case_indexes(case, secret):
    artifacts = case / "native" / "artifacts"
    filenames = {
        "raw": sorted(artifacts.rglob("profile_export_raw.jsonl")) or sorted(artifacts.rglob("raw_records_*.jsonl")),
        "metrics": sorted(artifacts.rglob("profile_export.jsonl")),
        "audit": [case / "requests-audited.jsonl"] if (case / "requests-audited.jsonl").is_file() else [],
    }
    projections = {"raw": lambda row: _native_raw(row, secret), "metrics": _native_metric, "audit": _native_audit}
    indexes, coverage, hashes = {}, {}, {}
    for name, paths in filenames.items():
        digest = hashlib.sha256()
        counts = Counter()
        native = name != "audit"

        def profiling_rows():
            for raw in records(paths, digest):
                if not isinstance(raw, dict):
                    counts["invalid_object"] += 1
                elif native and _map(raw.get("metadata")).get("benchmark_phase") != "profiling":
                    if _map(raw.get("metadata")).get("benchmark_phase") == "warmup":
                        counts["warmup_rows"] += 1
                    else:
                        counts["unknown_phase_rows"] += 1
                else:
                    counts["scope_rows"] += 1
                    yield projections[name](raw)

        rows, duplicates, unkeyed = index_rows(profiling_rows(), "x_request_id" if native else "client_request_id", native=native)
        indexes[name] = (rows, duplicates)
        coverage[name] = dict(files=len(paths), unique_keys=len(rows), duplicate_keys=len(duplicates),
                              unkeyed=unkeyed, **dict(counts))
        hashes[name] = digest.hexdigest() if paths else None
    return indexes, coverage, hashes


def _request_ids(raw, metric, audited):
    def original(field):
        return _id((field or {}).get("headers", {}).get("x-request-id"))
    return _aligned((_id((audited or {}).get("request_id")), original(raw), original(metric)))


def _req_labels(row, raw, metric, audit, access):
    raw_headers, metric_headers = (raw or {}).get("headers", {}), (metric or {}).get("headers", {})
    status, conflict = _aligned((_label(audit.get("cache_status"), CACHE), access.get("status"),
                                _label(raw_headers.get("x-cache-status"), CACHE),
                                _label(metric_headers.get("x-cache-status"), CACHE)))
    layer, layer_conflict = _aligned((_label(audit.get("cache_layer"), LAYERS), access.get("layer"),
                                     _label(raw_headers.get("x-cache-layer"), LAYERS),
                                     _label(metric_headers.get("x-cache-layer"), LAYERS)))
    row["group"] = ("origin" if row["role"] == "D" else status if status in {"HIT", "MERGED"}
                    else "origin" if status in {"MISS", "BYPASS", "DISABLED"} or
                    (not conflict and access.get("outcome") == "upstream") else "unresolved")
    _put(row, "cache_status", status)
    _put(row, "cache_layer", layer)
    if conflict:
        row["coverage"]["cache_status_conflict"] = True
    if layer_conflict:
        row["coverage"]["cache_layer_conflict"] = True
    if row["role"] == "D":
        return (metric or {}).get("port")
    backend, backend_conflict = _aligned((
        access.get("backend"), *(BACKENDS.get(value) for value in (audit.get("backend"), raw_headers.get("x-backend-id"),
                                                                    metric_headers.get("x-backend-id")) if isinstance(value, str)),
    ))
    if backend_conflict:
        row["coverage"]["gateway_backend_conflict"] = True
    return backend


def _make_rows(indexes, role, case, secret, groups, clock):
    (raw, raw_dup), (metrics, met_dup), (audit, audit_dup) = (indexes[name] for name in ("raw", "metrics", "audit"))
    keys = dict.fromkeys((*raw, *metrics, *audit))
    request_ids = {
        key: _request_ids(raw.get(key) if key not in raw_dup else None,
                          metrics.get(key) if key not in met_dup else None,
                          audit.get(key) if key not in audit_dup else None)
        for key in keys
    }
    gateway_counts = Counter(value for value, conflict in request_ids.values() if value and not conflict)
    gateway, gateway_dup, access_counts, digest = ({}, set(), {}, None)
    if role == "G":
        gateway, gateway_dup, access_counts, digest = _gateway_access(case / "gateway.log", gateway_counts, secret)
    rows, engine_inputs, occurrence = [], [], Counter()
    for key in keys:
        raw_item = raw.get(key) if key not in raw_dup else None
        metric = metrics.get(key) if key not in met_dup else None
        audited = audit.get(key, {}) if key not in audit_dup else {}
        gateway_id, id_conflict = request_ids[key]
        unambiguous = not id_conflict and gateway_counts[gateway_id] == 1 and gateway_id not in gateway_dup
        access = gateway.get(gateway_id, {}) if unambiguous else {}
        session, client = key
        row = dict(request_hmac=key_hash(secret, "request\0" + json.dumps((session, client), separators=(",", ":"))),
                   role=role, session_number=session, stages_ms={}, monotonic_ns={}, wall_ns={},
                   coverage=dict(raw=raw_item is not None, metric=metric is not None,
                                 audit=bool(audited), raw_duplicate=key in raw_dup,
                                 metric_duplicate=key in met_dup, audit_duplicate=key in audit_dup))
        if role == "G":
            row["coverage"].update(gateway_access=bool(access), gateway_id_ambiguous=bool(
                id_conflict or (gateway_id and (gateway_id in gateway_dup or gateway_counts[gateway_id] != 1))))
        port = _req_labels(row, raw_item, metric, audited, access)
        _put(row, "engine_port", port)
        _client_detail(row, raw_item, metric, audited)
        if access:
            _gateway_detail(row, access, clock)
        if raw_item and raw_item["external"] and row["group"] not in {"HIT", "MERGED"}:
            occurrence[raw_item["external"]] += 1
        engine_inputs.append((row, port, raw_item, metric, access))
        rows.append(row)
    for row, port, raw_item, metric, access in engine_inputs:
        row["coverage"]["engine_status"] = _engine_detail(row, port, raw_item, metric, access, occurrence, groups, clock)
    return rows, access_counts, digest


def _stage_specs():
    stages = {}

    def add(names, scope, applicable):
        stages.update({name + "_ms": dict(scope=scope, applicability=applicable) for name in names.split()})

    add("client_audited_ttft client_native_metric_ttft client_native_visible_ttft", "client_first_content", "success")
    add("client_issue_to_raw_return client_audited_issue_to_terminal", "client_completion", "all")
    add("client_visible_decode client_last_visible_to_finish_signal client_last_visible_to_sse_done "
        "client_sse_done_to_raw_return", "client_stream", "success")
    add("client_origin_delivery_tpot", "client_stream", "origin_success")
    add("client_http_send client_http_headers_write client_http_write_to_headers client_http_headers_to_first_bytes "
        "client_http_receive", "client_transport_overlapping", "success")
    add("client_http_pool_wait client_http_connect client_http_dns", "client_transport_overlapping", "native_conditional")
    add("gateway_phase_gateway_auth gateway_phase_gateway_parse gateway_phase_cache_exact",
        "gateway_phase_top", "gateway")
    add("gateway_phase_cache_semantic", "gateway_phase_top", "semantic_serial")
    add("gateway_phase_queue_wait", "gateway_phase_top", "gateway_queue")
    add("gateway_phase_dispatch gateway_phase_upstream_headers gateway_phase_first_token", "gateway_phase_top", "gateway_adapter")
    add("gateway_phase_retry", "gateway_phase_top", "gateway_retry")
    add("gateway_phase_conn_wait gateway_phase_backend_queue gateway_phase_prefill", "gateway_headers_nested", "gateway_adapter")
    add("gateway_phase_decode gateway_phase_batch_wait gateway_phase_prefill_interference", "gateway_decode_nested", "gateway_adapter")
    add("gateway_conn_wait", "gateway_headers_nested", "gateway_adapter")
    add("gateway_queue_wait", "gateway_queue_observation", "gateway_queue")
    add("gateway_semantic_query", "gateway_semantic_caller_may_overlap", "semantic")
    add("gateway_accept_to_active gateway_active_to_handler client_wall_issue_to_gateway_handler "
        "gateway_handler_to_first_visible gateway_handler_to_finalize", "gateway_clock_overlapping", "gateway")
    add("gateway_route_decision gateway_handler_to_last_dispatch gateway_last_dispatch_to_upstream_visible "
        "gateway_last_dispatch_to_first_write gateway_last_dispatch_to_last_write gateway_last_write_to_adapter_return "
        "gateway_handler_to_upstream_visible_callback gateway_handler_to_downstream_first_flush "
        "gateway_upstream_visible_to_downstream_flush gateway_handler_to_response_terminal "
        "gateway_downstream_flush_to_response_terminal gateway_response_terminal_to_finalize", "gateway_clock_overlapping", "gateway_adapter")
    add("cache_age cache_handler_to_first_write_wall", "cache_delivery", "cache_reuse")
    add("cache_join_wait", "cache_delivery", "merge")
    add("cache_selected_ttl cache_ttl_remaining_at_snapshot", "cache_source_evidence", "l3_hit")
    for part, clocks in SEMANTIC_CLOCKS.items():
        for clock in clocks:
            add(f"semantic_{part}_{clock[:-3]}", "semantic_nested", "semantic_" + part)
    add("client_issue_to_engine_enqueue engine_sse_first_to_client_visible engine_terminal_to_client_done "
        "engine_last_output_to_client_last_visible", "client_engine_monotonic", "origin")
    add("gateway_write_to_engine_http_body_signed gateway_adapter_return_minus_engine_enqueue",
        "gateway_engine_wall_bridge_signed", "gateway_origin")
    add("engine_enqueue_to_schedule engine_schedule_to_core_first engine_core_first_to_sse_first "
        "engine_core_first_to_last_output engine_last_output_to_terminal engine_core_first_to_terminal",
        "engine_cpu_boundaries", "origin")
    for name in HTTP_FIELDS:
        add("http_" + name[:-3], "engine_http_intake", "origin")
    for name in STEP_FIELDS:
        if name.endswith("_ns"):
            add("engine_step_" + name[:-3], "engine_host_step_overlapping", "origin")
    return stages


def _applicable(row, rule):
    group, role = row["group"], row["role"]
    quality, gateway = row["quality"], row.get("gateway", {})
    flags = gateway.get("flags", {})
    if rule == "all":
        return True
    if rule in ("success", "origin_success"):
        return False if rule == "origin_success" and group != "origin" else quality.get("ok")
    if rule == "origin":
        return True if group == "origin" else False if group != "unresolved" else None
    if rule == "native_conditional":
        return None
    if role == "D":
        return False
    if rule == "gateway":
        return True
    if rule == "gateway_origin":
        return True if group == "origin" else False if group != "unresolved" else None
    if rule == "cache_reuse":
        return group in {"HIT", "MERGED"} if group != "unresolved" else None
    if rule == "merge":
        return group == "MERGED" if group != "unresolved" else None
    if rule == "l3_hit":
        return row["cache_layer"] == "L3" if group == "HIT" and "cache_layer" in row else None if group == "HIT" else False
    if rule == "gateway_adapter":
        return True if group == "origin" or gateway.get("attempts") else False if group in {"HIT", "MERGED"} and gateway else None
    if rule == "gateway_retry":
        return bool(gateway["retries"]) if "retries" in gateway else None
    if rule == "gateway_queue":
        return flags.get("queue_wait_observed") if "queue_wait_observed" in flags else None
    if rule == "semantic":
        return flags.get("semantic_query_observed")
    if rule == "semantic_serial":
        if flags.get("semantic_overlap_enabled") is True:
            return False
        return flags.get("semantic_query_observed")
    if rule.startswith("semantic_"):
        part = rule[len("semantic_"):]
        dependency = gateway.get("dependencies", {}).get(part)
        return True if dependency else False if flags.get("semantic_query_observed") is False else None
    return None


def _distribution(values, applies, population):
    out = describe(values, applies)
    out.update(applicable=applies, observed=out["n"], requests=population)
    return out


def _distribution_for(rows, name, rule):
    values, missing, unknown = [], 0, 0
    for row in rows:
        value = row["stages_ms"].get(name)
        if value is not None:
            values.append(value)
            continue
        applies = _applicable(row, rule)
        missing += applies is True
        unknown += applies is None
    out = _distribution(values, len(values)+missing, len(rows))
    out.update(unknown_applicability=unknown, not_applicable=len(rows)-out["applicable"]-unknown)
    return out


def _group_summary(rows, specs, *, complete=True):
    quality = Counter("correct" if row["quality"].get("oracle_ok") is True else "wrong" if
                      row["quality"].get("oracle_ok") is False else "unmeasured" for row in rows)
    status = Counter("success" if row["quality"].get("ok") is True else "failed" if
                     row["quality"].get("ok") is False else "unmeasured" for row in rows)
    engine = [row.get("engine", {}) for row in rows if row["group"] == "origin"]
    sources = [row.get("cache_source", {}) for row in rows if row["group"] == "HIT" and row.get("cache_layer") == "L3"]
    observed = Counter(name for row in rows for name in row["stages_ms"])
    summary = dict(requests=len(rows), transport=dict(status), oracle=dict(quality),
                   labels=dict(Counter(row["group"] for row in rows)),
                   engine_chain_status=dict(Counter(row["coverage"]["engine_status"] for row in rows)),
                   engine_step_status=dict(Counter(row.get("step_status", "missing") for row in engine)),
                   engine_http_status=dict(Counter(row.get("http_status", "missing") for row in engine)),
                   cache_source_proof=dict(l3_hits=len(sources), source_snapshot=sum(bool(row) for row in sources),
                                           source_key_observed=sum("selected_point_hmac" in row for row in sources),
                                           snapshot_unexpired_observed=sum("unexpired_at_snapshot" in row for row in sources),
                                           snapshot_unexpired=sum(row.get("unexpired_at_snapshot") is True for row in sources),
                                           eligibility_check_observed=sum(row.get("eligibility_check_time_observed") is True
                                                                          for row in sources)))
    if complete:
        summary["stages_ms"] = {name: _distribution_for(rows, name, spec["applicability"])
                                for name, spec in specs.items()}
        summary["step_counts"] = {
            field: _distribution([item["step_counts"][field] for item in engine if field in item.get("step_counts", {})],
                                 len(engine), len(rows))
            for field in STEP_FIELDS if not field.endswith("_ns")
        }
    else:
        summary["observed_stage_counts"] = dict(observed)
        summary["stages_ms"] = {name: _distribution_for(rows, name, specs[name]["applicability"]) for name in
                                ("client_audited_ttft_ms", "client_origin_delivery_tpot_ms")}
    return summary


def _cohorts(rows, expected_seconds, specs):
    indexed = [(i, row) for i, row in enumerate(rows) if "issue" in row["monotonic_ns"]]
    indexed.sort(key=lambda item: (item[1]["monotonic_ns"]["issue"], item[0]))
    order = [row for _, row in indexed]
    first = order[0]["monotonic_ns"]["issue"] if order else None
    by_minute = defaultdict(list)
    for rank, row in enumerate(order, 1):
        at = row["monotonic_ns"]["issue"]
        row.update(issue_rank=rank, issue_phase="first64" if rank <= 64 else "later",
                   nominal_minute=(at-first)//NS_MINUTE+1)
        row["issue_within_nominal_window"] = at-first < expected_seconds*1000*NS_MS
        by_minute[row["nominal_minute"], row["issue_within_nominal_window"]].append(row)
    groups = dict(all=rows, first64=order[:64], later=order[64:],
                  unknown_issue=[row for row in rows if "issue_rank" not in row])
    tail = [row for row in rows if row["quality"].get("ok") is True and "client_audited_ttft_ms" in row["stages_ms"]]
    tail.sort(key=lambda row: (-row["stages_ms"]["client_audited_ttft_ms"], row.get("issue_rank", math.inf), row["session_number"]))
    groups["slowest1pct"] = tail[:math.ceil(len(tail)/100)]
    for row in groups["slowest1pct"]:
        row["slowest1pct_audited_ttft"] = True
    outcome_names = ("HIT", "MERGED", "origin", "unresolved")
    aggregates = {}
    for label, cohort in groups.items():
        by_group = {name: [row for row in cohort if row["group"] == name] for name in outcome_names}
        aggregates[label] = {**_group_summary(cohort, specs),
                             "by_outcome": {name: _group_summary(members, specs) for name, members in by_group.items()},
                             "by_cache_layer": {name: _group_summary([row for row in cohort if row["group"] in {"HIT", "MERGED"}
                                                                      and row.get("cache_layer", "missing") == name], specs)
                                                for name in sorted(LAYERS|{"missing"})}}
    minutes = [dict(minute=minute, within_nominal_window=in_window, **_group_summary(members, specs, complete=False))
               for (minute, in_window), members in sorted(by_minute.items())]
    ordered_rows = order + groups["unknown_issue"]
    end = order[-1]["monotonic_ns"]["issue"] if order else None
    return ordered_rows, aggregates, minutes, first, end, len(tail)


def _write_private(output, rows):
    path = Path(output)
    digest = hashlib.sha256()
    with tempfile.NamedTemporaryFile(dir=path.parent, prefix=".stage-detail-", delete=False) as stream:
        draft = Path(stream.name)
        try:
            writer = (gzip.GzipFile(filename="",fileobj=stream,mode="wb",compresslevel=3,mtime=0)
                      if path.suffix == ".gz" else nullcontext(stream))
            with writer as output:
                for row in rows:
                    line = json.dumps(row, separators=(",", ":"), allow_nan=False).encode() + b"\n"
                    digest.update(line)
                    output.write(line)
            stream.close()
            os.replace(draft, path)
        finally:
            draft.unlink(missing_ok=True)
    return digest.hexdigest()


def summarize(case, role, events, *, secret, expected_clock, output, expected_seconds=600):
    """Read complete native window artifacts and write only redacted private JSONL."""
    if role not in {"D", "G"} or len(bytes.fromhex(secret)) < 16:
        raise ValueError("Invalid long-window diagnostic configuration")
    if type(expected_seconds) is not int or expected_seconds < 1:
        raise ValueError("Invalid long-window issue duration")
    case = Path(case)
    clock = (expected_clock.get("aiperf_mono_confirmed") is True and bool(expected_clock.get("boot"))
             and bool(expected_clock.get("time_ns_id")) and nonnegative(expected_clock.get("perf_bracket_ns")))
    groups = _event_groups(list(events), expected_clock)
    indexes, source_counts, hashes = _case_indexes(case, secret)
    rows, access_counts, hashes["gateway"] = _make_rows(indexes, role, case, secret, groups, clock)
    hashes["events"] = groups[-1]
    specs = _stage_specs()
    ordered, cohorts, minutes, start, last, tail_population = _cohorts(rows, expected_seconds, specs)
    stage_names = {name for row in rows for name in row["stages_ms"]}
    if stage_names - specs.keys():
        raise ValueError("Observed stage missing coverage schema")
    output_sha = _write_private(output, ordered)
    analysis_path = case / "analysis.json"
    archived = _map(_map(json.loads(analysis_path.read_bytes())).get("counts")) if analysis_path.is_file() else {}
    prior = _pick(archived, ("requests", "native_raw_records", "native_metric_records", "successful", "failed",
                            "oracle_correct", "oracle_wrong", "oracle_unmeasured", "truncated"), nonnegative)
    key_sets = [set(content) for content, _ in indexes.values()]
    census = (bool(rows) and all(keys == key_sets[0] for keys in key_sets)
              and all(item["files"] and not any(item.get(field) for field in
                          ("duplicate_keys", "unkeyed", "unknown_phase_rows", "invalid_object")) for item in source_counts.values())
              and ("requests" not in prior or prior["requests"] == len(rows)))
    return dict(schema="routecache.d52.long-stage-detail.v1", role=role, expected_issue_seconds=expected_seconds,
                full_native_census_verified=census, keyed_rows=len(rows),
                rows_without_issue_clock=cohorts["unknown_issue"]["requests"],
                first_issue_monotonic_ns=start, last_issue_monotonic_ns=last,
                issue_span_seconds=(last-start)/1e9 if last is not None and start is not None else None,
                first64_scope="Actual native profiling start_perf_ns, artifact row order breaks ties; missing clocks stay unassigned.",
                tail_scope="Ceiling of 1 percent of successful rows with audited TTFT. Ties use verified issue order then session number.",
                tail_ranking_population=tail_population, client_clock_confirmed=clock,
                native_sources=source_counts, archived_counts=prior, source_sha256=hashes,
                gateway_access=dict(access_counts), collector_event_counts=groups[-2],
                sanitized_output=dict(rows=len(rows), sha256=output_sha),
                scopes=dict(
                    population="Union of keyed native raw, metric and audit rows across the entire profiling export including drain. Duplicate sources are individually excluded from joins.",
                    nesting="Gateway compiled top phases, semantic children, transport clocks, cache delivery and engine host steps can overlap. Raw brackets and children are not added to their parents.",
                    connection="Gateway GetConn-to-GotConn is aggregate; no independent dial or queue split. Native client dial, wait and DNS require their paired trace timestamps.",
                    headers="Gateway upstream_headers ends at adapter return, including errors. AIPerf client's response_headers_received_ns is an independently observed client boundary.",
                    terminal="Client last content, finish signal, SSE DONE and native return are independent. Engine terminal and last output are frontend CPU receipt only; physical GPU token boundary is unobserved.",
                    cache_source="Stored TTL and remaining TTL require an exact same-request source_selected diagnostic. Its snapshot timestamp is independent of actual eligibility time.",
                    missing="Missing means applicable without a measurement. Unknown applicability means control-flow or observation evidence is insufficient. Observed values establish applicability.",
                    cross_clock="Client and engine intervals require kernel monotonic corroboration. Gateway callback elapses are its local monotonic clock. Client issue to gateway handler is a wall-clock comparison.",
                ),
                stages=specs, minutes=minutes, cohorts=cohorts)
