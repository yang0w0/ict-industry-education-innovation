"""Join the owned C64 reranker attempt, task, decode batch and CUDA ledgers."""

import argparse
from bisect import bisect_left
from collections import Counter, defaultdict
from decimal import Decimal, InvalidOperation
from hashlib import sha256
import json
from pathlib import Path
import re
import sys


HERE = Path(__file__).resolve().parent
for path in (HERE.parent / "reranker-cupti", HERE.parents[1] / "runner"):
    if path.is_dir():
        sys.path.insert(0, str(path))

from cupti_report import bind_activity_cap, clock_segments, covers, endpoint_is_trial, integer, unsigned
from cpu_chain_report import describe
from rerank_http_timing_report import _cut_window, _timing_rows, _unique_object, summarize as summarize_http


SCHEMA = "routecache.reranker-ts1.scope.v1"
CAP_SERVER = 16 * 1024 * 1024
CAP_CUPTI = 192 * 1024 * 1024
LANES = {"lookup", "background"}
TERMINAL = {"completed", "canceled", "failed"}
REQUEST_EVENTS = {"body", "documents", "enqueue", "http_terminal", "tokenize"}
TASK_EVENTS = {"dequeue", "defer", "requeue", "assigned", "task_terminal"}
SERVER_EVENTS = REQUEST_EVENTS | TASK_EVENTS | {"start", "end", "batch_start", "batch_end"}
CUPTI_EVENTS = {"start", "end", "clock", "kernel", "ts1_batch", "ts1_api", "ts1_external", "ts1_host_phase", "cpu", "api"}
API_FIELDS = ("batch_id", "correlation", "tid", "kind", "api", "class", "start_ns", "end_ns", "cpu_start_ns", "cpu_end_ns", "result")
HOST_PHASE_FIELDS = ("batch_id", "tid", "phase", "start_ns", "end_ns", "cpu_start_ns", "cpu_end_ns")
HOST_PHASES = ("graph_build", "graph_alloc", "input_binding", "graph_compute_async", "graph_reset")
HOST_PHASE_CAPABILITY = ("ts1_host_phase_requested", "ts1_host_phase_supported", "ts1_host_phase_enabled",
                         "ts1_host_phase_reset")
HOST_PHASE_ABI_SHA256 = "873c395ae3bf5cd9f8cf00bc5caf02f6a3e540c449e3e20044a239a3a85c55a9"
SERVER_DROP_FIELDS = ("dropped_clock", "dropped_identity", "dropped_format", "dropped_cap", "dropped_io")
SERVER_CPU_FIELDS = {"batch_end": "batch_cpu_missing", "tokenize": "tokenize_cpu_missing"}
CPU_MISSING = {"unavailable", "reversed", "exceeds_wall"}
CUPTI_ACTIVITY_ERRORS = ("host_rejected", "host_setup_fail", "host_bad_complete", "normal_flush_errors",
                         "drop_query_errors", "record_read_errors", "kernel_bad_timestamp", "clock_sample_errors",
                         "clock_guard_errors", "format_errors", "write_errors", "lifecycle_errors", "unexpected_activity")
CUPTI_ACTIVITY_COUNTS = ("host_peak", "host_inflight", "host_requests", "host_completed", "normal_flushes",
                         "normal_flush_max_ns")
CUPTI_ACTIVITY_CONFIG = {"ts1_activity_version": 2, "ts1_host_buffer_bytes": 262144,
                         "ts1_host_buffer_slots": 128, "ts1_flush_period_ms": 500}
DRIVER_LAUNCH = {"cuLaunchKernel": "kernel", "cuLaunchKernelEx": "kernel_ex",
                 "cuLaunchCooperativeKernel": "cooperative", "cuGraphLaunch": "graph"}
RUNTIME_LAUNCH = {"cudaLaunchKernel": "kernel", "cudaLaunchKernelExC": "kernel_ex",
                  "cudaLaunchCooperativeKernel": "cooperative", "cudaGraphLaunch": "graph"}


def read_ledger(path, allowed, cap):
    records, errors, digest = defaultdict(list), Counter(), sha256()
    first = last = None
    size = 0
    try:
        with path.open("rb") as stream:
            if path.stat().st_size > cap:
                for chunk in iter(lambda: stream.read(1024 * 1024), b""):
                    digest.update(chunk)
                    size += len(chunk)
                errors["exceeds_file_cap"] += 1
                return records, errors, digest.hexdigest(), size
            for line in stream:
                digest.update(line)
                size += len(line)
                try:
                    if not line.endswith(b"\n"):
                        raise ValueError("unterminated row")
                    row = json.loads(line, object_pairs_hook=_unique_object)
                    event = row["event"]
                    if event not in allowed:
                        raise ValueError("unexpected event")
                    if event == "ts1_host_phase":
                        values = row.get("v")
                        if row.keys() == {"event", "v"} and isinstance(values, list) and len(values) == len(HOST_PHASE_FIELDS):
                            row = {"event": event} | dict(zip(HOST_PHASE_FIELDS, values, strict=True))
                        else:
                            # The identifiable phase-only row cannot compromise already proved CUDA timestamps.
                            row = {"event": event}
                    elif event == "ts1_api" and "v" in row:
                        if row.keys() != {"event", "v"} or not isinstance(row["v"], list) or len(row["v"]) != len(API_FIELDS):
                            raise ValueError("invalid compact CUDA API row")
                        row = {"event": event} | dict(zip(API_FIELDS, row["v"], strict=True))
                except (ValueError, TypeError, KeyError):
                    errors["malformed_row"] += 1
                    continue
                first = event if first is None else first
                last = event
                records[event].append(row)
    except OSError:
        errors["unreadable"] += 1
    if first != "start" or last != "end" or len(records["start"]) != 1 or len(records["end"]) != 1:
        errors["missing_or_ambiguous_envelope"] += 1
    return records, errors, digest.hexdigest(), size


def one(rows):
    return rows[0] if len(rows) == 1 else None


def gate(row, zero, false):
    return (row is not None and all(type(row.get(key)) is int and row[key] == 0 for key in zero)
            and all(row.get(key) is False for key in false))


def gateway_marker(path):
    rows, digest = [], sha256()
    try:
        with path.open("rb") as stream:
            for line in stream:
                digest.update(line)
                if b"rerank_ts1_start" not in line:
                    continue
                row = json.loads(line, object_pairs_hook=_unique_object)
                if isinstance(row, dict) and row.get("msg") == "rerank_ts1_start":
                    rows.append(row)
    except (OSError, ValueError):
        return None, None
    return one(rows), digest.hexdigest()


def gateway_bound(scope, case, http, starts, before, after, log_hash):
    marker, marker_hash = gateway_marker(case / "gateway.log")
    try:
        process_started = Decimal(scope["gateway_process_start_time_seconds"])
        return (scope.get("schema") == SCHEMA and http["full_attempt_coverage"] is True
                and http["arm"]["timing_env_enabled"] is True and log_hash == marker_hash == http["gateway_log_sha256"]
                and len(starts) == 1 and starts[0] == (scope["gateway_pid"], process_started)
                and process_started.is_finite() and process_started == before[0] == after[0]
                and marker is not None and type(marker.get("version")) is int and marker["version"] == 1
                and marker.get("pid") == scope["gateway_pid"] and marker.get("scope") == scope["run_token"]
                and all(integer(scope.get(key), 1) for key in ("gateway_pid", "server_pid", "start_mono_ns", "end_mono_ns"))
                and scope["gateway_pid"] != scope["server_pid"] and scope["start_mono_ns"] < scope["end_mono_ns"]
                and re.fullmatch(r"[a-f0-9]{32}", scope["run_token"]) is not None
                and re.fullmatch(r"[a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12}", scope["boot_id"]) is not None
                and re.fullmatch(r"time:\[[0-9]+\]", scope["time_ns"]) is not None
                and endpoint_is_trial(case, scope["gateway_config_sha256"]))
    except (KeyError, TypeError, InvalidOperation):
        return False


def owned(row, scope, token_key):
    return (row is not None and type(row.get("pid")) is int and row["pid"] == scope.get("server_pid")
            and row.get(token_key) == scope.get("run_token") and row.get("boot_id") == scope.get("boot_id")
            and row.get("time_ns") == scope.get("time_ns"))


def server_cpu(row, wall, *, status_required=False):
    status, value = row.get("thread_cpu_status"), row.get("thread_cpu_ns")
    if integer(value) and value <= wall and (status == "observed" or "thread_cpu_status" not in row and not status_required):
        return value, "observed"
    if value is None and "thread_cpu_ns" in row and isinstance(status, str) and status in CPU_MISSING:
        return None, status
    return None, None


def server_trace_integrity(records, errors, size, scope, *, require_diagnostics=False):
    header, footer = one(records["start"]), one(records["end"])
    if require_diagnostics and (type(scope.get("collector_revision")) is not int or scope["collector_revision"] != 2):
        errors["collector_revision_unbound"] += 1
    if not (owned(header, scope, "scope") and footer is not None and type(footer.get("pid")) is int
            and footer["pid"] == scope.get("server_pid") and footer.get("scope") == scope.get("run_token")
            and all(type(row.get("version")) is int and row["version"] == 1 for row in (header, footer))
            and all(type(limit) is int and limit == CAP_SERVER for limit in
                    (header.get("max_bytes"), footer.get("max_bytes"), scope.get("server_max_bytes")))
            and size <= CAP_SERVER):
        errors["server_envelope_unbound"] += 1
        return False
    if not gate(footer, ("dropped",), ("error", "truncated")):
        errors["server_footer_loss"] += 1
    fields = (*SERVER_DROP_FIELDS, *SERVER_CPU_FIELDS.values())
    if require_diagnostics or any(name in footer for name in fields):
        if (not all(integer(footer.get(name)) for name in fields)
                or sum(footer[name] for name in SERVER_DROP_FIELDS) != footer.get("dropped")):
            errors["server_diagnostics_incomplete"] += 1
        else:
            for event, name in SERVER_CPU_FIELDS.items():
                rows = records[event]
                statuses = Counter(row.get("thread_cpu_status") for row in rows
                                   if isinstance(row.get("thread_cpu_status"), str))
                missing = sum(statuses[status] for status in CPU_MISSING)
                if missing != footer[name] or missing + statuses["observed"] != len(rows):
                    errors["server_cpu_counts_mismatch"] += 1
    return not any(errors.values())


def cupti_trace_integrity(records, errors, size, scope, *, require_diagnostics=False):
    header, footer = one(records["start"]) or {}, one(records["end"]) or {}
    if require_diagnostics and (type(scope.get("collector_revision")) is not int or scope["collector_revision"] != 2):
        errors["collector_revision_unbound"] += 1
    _, cap = bind_activity_cap(header, footer, scope, size, errors)
    segments = clock_segments(records["clock"], errors)
    left, right = scope.get("start_mono_ns"), scope.get("end_mono_ns")
    if not (integer(left, 1) and integer(right, 1) and left < right and covers(segments, left, right)):
        errors["cupti_clock_scope_uncovered"] += 1
    if not (cap == CAP_CUPTI and owned(header, scope, "run_token")
            and type(header.get("cupti_version")) is int and header["cupti_version"] == 26
            and all(header.get(key) is True for key in ("clock_step_guard", "ts1_requested", "ts1_enabled", "latency_enabled"))):
        errors["cupti_envelope_unbound"] += 1
    if not gate(footer, ("dropped", "invalid", "flush_errors", "ts1_invalid"), ("error", "truncated", "clock_step")):
        errors["cupti_footer_loss"] += 1
    for key, event in (("ts1_batch_count", "ts1_batch"), ("ts1_api_count", "ts1_api")):
        if not integer(footer.get(key)) or footer[key] != len(records[event]):
            errors["mismatched_footer_counts"] += 1
    if require_diagnostics or any(key in header for key in CUPTI_ACTIVITY_CONFIG) or "ts1_activity" in footer:
        activity = footer.get("ts1_activity")
        if (any(type(header.get(key)) is not int or header[key] != value for key, value in CUPTI_ACTIVITY_CONFIG.items())
                or not isinstance(activity, dict)
                or not all(integer(activity.get(key)) for key in (*CUPTI_ACTIVITY_ERRORS, *CUPTI_ACTIVITY_COUNTS))):
            errors["cupti_activity_diagnostics_incomplete"] += 1
        elif (any(activity[key] for key in CUPTI_ACTIVITY_ERRORS) or activity["host_inflight"] != 0
              or activity["host_requests"] != activity["host_completed"]
              or not 0 < activity["host_peak"] <= min(header["ts1_host_buffer_slots"], activity["host_requests"])
              or integer(left, 1) and integer(right, 1) and right - left >= header["ts1_flush_period_ms"] * 1_000_000
              and activity["normal_flushes"] == 0):
            errors["cupti_activity_loss"] += 1
    return not any(errors.values())


def in_scope(value, scope):
    return integer(value, 1) and scope["start_mono_ns"] <= value <= scope["end_mono_ns"]


def task_key(row):
    return row.get("task")


def attempt_key(row):
    return row.get("lane"), row.get("ordinal")


def valid_attempt(key):
    return isinstance(key[0], str) and key[0] in LANES and integer(key[1], 1)


def group(rows, key):
    result = defaultdict(list)
    for row in rows:
        result[key(row)].append(row)
    return result


def nonnegative_ns(row, keys):
    return all(integer(row.get(key)) for key in keys)


def span_union(spans):
    total = end = 0
    for start, stop in sorted(spans):
        total += max(0, stop - max(start, end))
        end = max(end, stop)
    return total


def wall_cpu_union(rows):
    wall = span_union((row["start_ns"], row["end_ns"]) for row in rows)
    cpu = (span_union((row["cpu_start_ns"], row["cpu_end_ns"]) for row in rows)
           if all(row["cpu_usable"] for row in rows) else None)
    return {"calls": len(rows), "wall_union_ns": wall, "thread_cpu_union_ns": cpu}


def valid_wall_interval(row):
    return integer(row.get("start_ns"), 1) and integer(row.get("end_ns"), row["start_ns"])


def valid_cpu_interval(row):
    return (integer(row.get("cpu_start_ns"), 1) and integer(row.get("cpu_end_ns"), row["cpu_start_ns"])
            and row["cpu_end_ns"] - row["cpu_start_ns"] <= row["end_ns"] - row["start_ns"])


def server_index(records, scope, errors):
    requests, tasks, starts, ends = defaultdict(lambda: defaultdict(list)), defaultdict(lambda: defaultdict(list)), {}, {}
    for event in sorted(SERVER_EVENTS - {"start", "end"}):
        for row in records[event]:
            mono = row.get("mono_ns")
            if not integer(mono, 1) or not integer(row.get("tid"), 1):
                errors["invalid_server_clock"] += 1
                continue
            if event in REQUEST_EVENTS:
                key = attempt_key(row)
                if not valid_attempt(key):
                    errors["invalid_request_key"] += 1
                    continue
                if event == "tokenize":
                    if not integer(task_key(row)) or not valid_wall_interval(row) or not integer(row.get("tokens")):
                        errors["invalid_tokenize_interval"] += 1
                        continue
                    if server_cpu(row, row["end_ns"] - row["start_ns"])[1] is None:
                        errors["invalid_server_cpu_observation"] += 1
                        continue
                requests[key][event].append(row)
            if event in TASK_EVENTS or event == "enqueue":
                task = task_key(row)
                if not integer(task):
                    errors["invalid_task_key"] += 1
                    continue
                tasks[task][event].append(row)
            if event in {"batch_start", "batch_end"}:
                batch = row.get("batch")
                index = starts if event == "batch_start" else ends
                if not integer(batch, 1) or batch in index:
                    errors["ambiguous_batch_boundary"] += 1
                    continue
                index[batch] = row
    batches, by_task = {}, defaultdict(list)
    for batch in starts.keys() & ends.keys():
        start, end = starts[batch], ends[batch]
        members = start.get("members")
        if (not isinstance(members, list) or not all(isinstance(row, dict) and nonnegative_ns(row, ("task", "slot", "tokens"))
                                                     and row["tokens"] > 0 for row in members)):
            errors["invalid_batch_members"] += 1
            continue
        if not (start["tid"] == end["tid"] and start["mono_ns"] < end["mono_ns"]
                and integer(start.get("tokens"), 1) and type(end.get("result")) is int):
            errors["invalid_decode_interval"] += 1
            continue
        cpu, cpu_status = server_cpu(end, end["mono_ns"] - start["mono_ns"])
        if cpu_status is None:
            errors["invalid_server_cpu_observation"] += 1
            continue
        ids = {row["task"] for row in members}
        complete = (start.get("complete") is True and len(ids) == len(members) == len({row["slot"] for row in members}) and
                    sum(row["tokens"] for row in members) == start["tokens"])
        item = {"batch_id": batch, "tid": start["tid"], "start_ns": start["mono_ns"], "end_ns": end["mono_ns"],
                "wall_ns": end["mono_ns"] - start["mono_ns"],
                "tokens": start["tokens"], "members": members, "membership_complete": complete,
                "cpu_ns": cpu, "thread_cpu_status": cpu_status, "result": end["result"],
                "correlation": start.get("correlation") is True,
                "in_scope": in_scope(start["mono_ns"], scope) and in_scope(end["mono_ns"], scope)}
        batches[batch] = item
        for task in ids:
            by_task[task].append(item)
    for items in by_task.values():
        items.sort(key=lambda row: row["start_ns"])
    return requests, tasks, batches, by_task, bool(starts.keys() ^ ends.keys())


def valid_cuda_batch(row):
    return (integer(row.get("batch_id"), 1) and integer(row.get("tid"), 1) and integer(row.get("api_count"))
            and nonnegative_ns(row, ("cpu_start_ns", "cpu_end_ns")) and valid_wall_interval(row))


def valid_cuda_api(row):
    return (integer(row.get("batch_id"), 1) and unsigned(row.get("tid"), 32, 1) and unsigned(row.get("correlation"), 32, 1)
            and row.get("class") in ("launch", "sync", "graph_prepare") and type(row.get("result")) is int
            and row.get("kind") in ("driver", "runtime") and isinstance(row.get("api"), str) and bool(row["api"])
            and nonnegative_ns(row, ("cpu_start_ns", "cpu_end_ns")) and valid_wall_interval(row))


def wrapper_contains_batch(wrapper, batch):
    return (wrapper is not None and batch["correlation"] and batch["tid"] == wrapper["tid"]
            and wrapper["start_ns"] <= batch["start_ns"] <= batch["end_ns"] <= wrapper["end_ns"])


def api_inside_batch(row, batch):
    return row["tid"] == batch["tid"] and batch["start_ns"] <= row["start_ns"] <= row["end_ns"] <= batch["end_ns"]


def cuda_structure(records, batches, errors):
    wrappers, calls = defaultdict(list), defaultdict(list)
    incomplete = sum(not batch["membership_complete"] for batch in batches.values())
    if incomplete:
        errors["incomplete_server_batch_membership"] += incomplete
    for row in records["ts1_batch"]:
        if valid_cuda_batch(row):
            wrappers[row["batch_id"]].append(row)
        else:
            errors["malformed_batch_wrapper"] += 1
    for row in records["ts1_api"]:
        if valid_cuda_api(row):
            calls[row["batch_id"]].append(row)
        else:
            errors["malformed_api_interval"] += 1
    for key, missing in (("missing_batch_wrappers", batches.keys() - wrappers.keys()),
                         ("orphan_batch_wrappers", wrappers.keys() - batches.keys()),
                         ("orphan_api_batches", calls.keys() - batches.keys())):
        if missing:
            errors[key] += len(missing)
    for batch_id in wrappers.keys() & batches.keys():
        wrapper, batch = one(wrappers[batch_id]), batches[batch_id]
        if not wrapper_contains_batch(wrapper, batch):
            errors["unpaired_batch_wrapper"] += 1
        elif len(calls[batch_id]) != wrapper["api_count"] or any(not api_inside_batch(row, batch) for row in calls[batch_id]):
            errors["unpaired_batch_api"] += 1
    return not any(errors.values())


def resolved_launch(rows):
    if len(rows) == 1:
        return rows[0]
    if len(rows) != 2:
        return None
    domains = {row["kind"]: row for row in rows}
    if domains.keys() != {"runtime", "driver"}:
        return None
    runtime, driver = domains["runtime"], domains["driver"]
    runtime_name = re.sub(r"_v[0-9]+$", "", runtime["api"]).removesuffix("_ptsz")
    driver_name = driver["api"].removesuffix("_ptsz")
    operation = DRIVER_LAUNCH.get(driver_name)
    if (operation is not None and RUNTIME_LAUNCH.get(runtime_name) == operation
            and runtime["result"] == driver["result"] == 0
            and runtime["batch_id"] == driver["batch_id"] and runtime["tid"] == driver["tid"]
            and runtime["start_ns"] <= driver["start_ns"] <= driver["end_ns"] <= runtime["end_ns"]):
        return driver
    return None


def host_phase_expected(records, scope):
    header, footer = one(records["start"]) or {}, one(records["end"]) or {}
    return ("host_phase_revision" in scope or "host_phase_abi_sha256" in scope or bool(records["ts1_host_phase"])
            or "ts1_host_phase_version" in header or "ts1_host_phase_count" in footer)


def host_phase_index(records, batches, scope, errors):
    if not host_phase_expected(records, scope):
        return False, {}
    header, footer = one(records["start"]) or {}, one(records["end"]) or {}
    if not (type(scope.get("host_phase_revision")) is int and scope["host_phase_revision"] == 1
            and scope.get("host_phase_abi_sha256") == HOST_PHASE_ABI_SHA256
            and owned(header, scope, "run_token") and type(header.get("ts1_host_phase_version")) is int
            and header["ts1_host_phase_version"] == 1
            and all(type(header.get(key)) is bool for key in HOST_PHASE_CAPABILITY)):
        errors["host_phase_capability_unbound"] += 1
        return False, {}
    if not all(header[key] for key in HOST_PHASE_CAPABILITY[:3]):
        errors["host_phase_capability_unavailable"] += 1
        return False, {}
    rows = records["ts1_host_phase"]
    if not (gate(footer, ("ts1_host_phase_invalid",), ())
            and integer(footer.get("ts1_host_phase_count")) and footer["ts1_host_phase_count"] == len(rows)):
        errors["host_phase_footer_loss"] += 1
    missing_cpu = sum(all(key in row and row[key] is None for key in ("cpu_start_ns", "cpu_end_ns")) for row in rows)
    if not integer(footer.get("ts1_host_phase_cpu_missing")) or footer["ts1_host_phase_cpu_missing"] != missing_cpu:
        errors["host_phase_cpu_count_mismatch"] += 1
    wrappers = group((row for row in records["ts1_batch"] if valid_cuda_batch(row)), lambda row: row["batch_id"])
    indexed = defaultdict(list)
    for row in rows:
        phase = row.get("phase")
        numeric_cpu = nonnegative_ns(row, ("cpu_start_ns", "cpu_end_ns"))
        nullable_cpu = all(key in row and row[key] is None for key in ("cpu_start_ns", "cpu_end_ns"))
        if not (integer(row.get("batch_id"), 1) and integer(row.get("tid"), 1) and valid_wall_interval(row)
                and phase in HOST_PHASES and (phase != "graph_reset" or header["ts1_host_phase_reset"])
                and (numeric_cpu or nullable_cpu)):
            errors["malformed_host_phase"] += 1
            continue
        batch_id = row["batch_id"]
        batch, wrapper = batches.get(batch_id), one(wrappers[batch_id])
        if batch is None or not wrapper_contains_batch(wrapper, batch) or not api_inside_batch(row, batch):
            errors["host_phase_outside_owned_decode"] += 1
            continue
        cpu_usable = (numeric_cpu and valid_cpu_interval(row)
                      and 0 < wrapper["cpu_start_ns"] <= row["cpu_start_ns"] <= row["cpu_end_ns"] <= wrapper["cpu_end_ns"])
        indexed[batch_id].append(row | {"cpu_usable": cpu_usable})
    for batch_id in batches:
        wrapper = one(wrappers[batch_id])
        if wrapper is None or not integer(wrapper.get("host_phase_count")) or wrapper["host_phase_count"] != len(indexed.get(batch_id, [])):
            errors["host_phase_batch_count_mismatch"] += 1
    if any(errors.values()):
        return False, {}
    return True, dict(indexed)


def phase_coverage(batches, phases):
    scoped = [batch_id for batch_id, batch in batches.items() if batch["in_scope"] and batch["membership_complete"]]
    metrics = {name: {"batches": 0, "expected_batches": len(scoped), "calls": 0, "thread_cpu_observed_calls": 0}
               for name in HOST_PHASES}
    for batch_id in scoped:
        rows = phases.get(batch_id, [])
        for name, group_rows in group(rows, lambda row: row["phase"]).items():
            item = metrics[name]
            item["batches"] += 1
            item["calls"] += len(group_rows)
            item["thread_cpu_observed_calls"] += sum(row["cpu_usable"] for row in group_rows)
    return metrics


def clock_overlap(left_rows, right_rows, left, right):
    if not left_rows or not right_rows:
        return {"wall_intersection_ns": 0, "thread_cpu_intersection_ns": 0}
    combined = wall_cpu_union(left_rows + right_rows)
    wall = left["wall_union_ns"] + right["wall_union_ns"] - combined["wall_union_ns"]
    cpu = combined["thread_cpu_union_ns"]
    if cpu is not None:
        cpu = left["thread_cpu_union_ns"] + right["thread_cpu_union_ns"] - cpu
    return {"wall_intersection_ns": wall, "thread_cpu_intersection_ns": cpu}


def host_phase_split(rows, classes, cuda_total, observed, phase_rows):
    by_phase = group(phase_rows, lambda row: row["phase"])
    phase_totals = {name: wall_cpu_union(by_phase[name]) for name in HOST_PHASES}
    phase_total = wall_cpu_union(phase_rows)
    overlap = {}
    for label, api_rows in {"all": rows, **classes}.items():
        subset = cuda_total if label == "all" else observed[f"cuda_{label}_observed"]
        overlap[label] = {"all": clock_overlap(phase_rows, api_rows, phase_total, subset),
                          "by_phase": {name: clock_overlap(by_phase[name], api_rows, phase_totals[name], subset)
                                       for name in HOST_PHASES}}
    return {"host_phases_observed": phase_totals, "host_phase_union": phase_total, "host_phase_cuda_overlap": overlap,
            "cuda_and_host_union": wall_cpu_union(rows + phase_rows)}


def cuda_index(records, batches, scope, *, host_phases=None):
    brackets, api, launches, kernels = defaultdict(list), defaultdict(list), defaultdict(list), defaultdict(list)
    gaps = Counter()
    for row in records["ts1_batch"]:
        if valid_cuda_batch(row):
            brackets[row["batch_id"]].append(row)
        else:
            gaps["malformed_batch_wrapper"] += 1
    for row in records["ts1_api"]:
        if valid_cuda_api(row):
            api[row["batch_id"]].append(row)
            if row["class"] == "launch":
                launches[row["correlation"]].append(row)
        else:
            gaps["malformed_api_interval"] += 1
    for row in records["kernel"]:
        if (unsigned(row.get("correlation"), 32, 1) and integer(row.get("start_ns"), 1)
                and all(unsigned(row.get(key), 32) for key in ("device", "stream", "context", "graph_id"))
                and unsigned(row.get("graph_node_id"), 64) and integer(row.get("end_ns"), 1) and row["start_ns"] < row["end_ns"]):
            if in_scope(row["start_ns"], scope):
                kernels[row["correlation"]].append(row)
        else:
            gaps["malformed_kernel_interval"] += 1

    split, valid_apis = {}, set()
    for batch_id, batch in batches.items():
        span = one(brackets[batch_id])
        if not batch["in_scope"] or not wrapper_contains_batch(span, batch):
            continue
        rows = api[batch_id]
        if len(rows) != span["api_count"] or any(not api_inside_batch(row, batch) for row in rows):
            gaps["api_crosses_same_thread_decode"] += 1
            continue
        rows = [row | {"cpu_usable": valid_cpu_interval(row)
                       and 0 < span["cpu_start_ns"] <= row["cpu_start_ns"] <= row["cpu_end_ns"] <= span["cpu_end_ns"]}
                for row in rows]
        gaps["api_cpu_unobserved"] += sum(not row["cpu_usable"] for row in rows)
        wrapper_cpu = span["cpu_end_ns"] - span["cpu_start_ns"] if valid_cpu_interval(span) else None
        gaps["wrapper_cpu_unobserved"] += int(wrapper_cpu is None)
        total = wall_cpu_union(rows)
        classes = {name: [row for row in rows if row["class"] == api_class]
                   for name, api_class in (("sync", "sync"), ("launch_api", "launch"), ("graph_prepare", "graph_prepare"))}
        observed = {f"cuda_{name}_observed": wall_cpu_union(api_rows) for name, api_rows in classes.items()}
        phase_split = (host_phase_split(rows, classes, total, observed, host_phases.get(batch_id, []))
                       if host_phases is not None else {})
        classified = phase_split.get("cuda_and_host_union", total)
        interval_cpu, attributed_cpu = batch["cpu_ns"], classified["thread_cpu_union_ns"]
        partial_cpu = interval_cpu is not None and attributed_cpu is not None and attributed_cpu <= interval_cpu
        if partial_cpu and wrapper_cpu is not None and interval_cpu > wrapper_cpu:
            partial_cpu = False
            gaps["decode_cpu_exceeds_wrapper_cpu"] += 1
        if interval_cpu is not None and attributed_cpu is not None and attributed_cpu > interval_cpu:
            gaps["host_and_api_cpu_exceeds_actual_decode" if phase_split else "api_cpu_exceeds_actual_decode"] += 1
        valid_apis.add(batch_id)
        wall = batch["end_ns"] - batch["start_ns"]
        split[batch_id] = {"wall_ns": wall, **observed, **phase_split,
                           "cuda_host_union": total, "thread_cpu_ns": interval_cpu,
                           "thread_cpu_status": batch["thread_cpu_status"],
                           "unclassified_thread_cpu_ns": interval_cpu - attributed_cpu if partial_cpu else None,
                           "unclassified_wall_ns": wall - classified["wall_union_ns"]}
        publish_wall, publish_cpu = span.get("publish_wall_ns"), span.get("publish_cpu_ns")
        if integer(publish_wall) and integer(publish_cpu) and publish_cpu <= publish_wall:
            split[batch_id]["trace_publish_after_decode"] = {"wall_ns": publish_wall, "thread_cpu_ns": publish_cpu}
    device = defaultdict(list)
    unbound = []
    for correlation, rows in kernels.items():
        callbacks = launches[correlation]
        launch = resolved_launch(callbacks)
        graph_ids = {row.get("graph_id") for row in rows if integer(row.get("graph_id"))}
        nodes = {row.get("graph_node_id") for row in rows if integer(row.get("graph_node_id"), 1)}
        graph = launch is not None and "GraphLaunch" in launch["api"]
        graph_ok = (len(graph_ids) == 1 and 0 not in graph_ids and len(nodes) == len(rows)
                    and all(row.get("graph_id") in graph_ids for row in rows)) if graph else (
                        len(rows) == 1 and graph_ids == {0} and rows[0].get("graph_node_id") == 0)
        if (launch is not None and launch["batch_id"] in valid_apis and launch["result"] == 0
                and graph_ok and all(launch["start_ns"] <= row["start_ns"] and in_scope(row["end_ns"], scope) for row in rows)):
            device[launch["batch_id"]].extend(rows)
            if len(callbacks) == 2:
                gaps["nested_launch_correlations"] += 1
                gaps["nested_launch_kernel_rows"] += len(rows)
        else:
            unbound.extend(rows)
    gaps["unbound_kernel_rows"] = len(unbound)
    unbound.sort(key=lambda row: row["start_ns"])
    orphan_starts = [row["start_ns"] for row in unbound]
    possible_submit = [2**63] * (len(unbound) + 1)
    for i in range(len(unbound) - 1, -1, -1):
        stamp = unbound[i].get("submitted_ns")
        possible_submit[i] = min(possible_submit[i + 1], stamp if integer(stamp, 1) else 0)
    for batch_id, rows in device.items():
        batch = batches[batch_id]
        first = min(row["start_ns"] for row in rows)
        submitted_rows = [row for row in rows
                          if integer(row.get("submitted_ns"), 1) and batch["start_ns"] <= row["submitted_ns"] <= row["start_ns"]]
        submit = [(row["submitted_ns"], row["start_ns"]) for row in submitted_rows]
        observed_kernel = min(submitted_rows, key=lambda row: (row["start_ns"], row["correlation"], row["graph_node_id"]), default=None)
        submitted_kernel_example = (
            {key: observed_kernel[key] for key in ("submitted_ns", "start_ns", "correlation", "device", "context", "stream",
                                                  "graph_id", "graph_node_id")} |
            {"submitted_to_start_ns": observed_kernel["start_ns"] - observed_kernel["submitted_ns"]}
        ) if observed_kernel is not None else None
        queued = [(row["queued_ns"], row["submitted_ns"]) for row in rows
                  if integer(row.get("queued_ns"), 1) and integer(row.get("submitted_ns"), 1)
                  and batch["start_ns"] <= row["queued_ns"] <= row["submitted_ns"] <= row["start_ns"]]
        # A nearby unbound row can only suppress a claim. It never identifies any task or batch.
        index = bisect_left(orphan_starts, batch["start_ns"])
        earlier_unbound = index < len(unbound) and orphan_starts[index] <= first
        first_submit = min((start for start, _ in submit), default=None)
        if first_submit is not None and possible_submit[index] <= first_submit:
            first_submit = None
        first_kernel = one([row for row in rows if row["start_ns"] == first])
        kernel_submit = first_kernel.get("submitted_ns") if first_kernel is not None and not earlier_unbound else None
        kernel_submit = kernel_submit if integer(kernel_submit, 1) and batch["start_ns"] <= kernel_submit <= first else None
        split[batch_id].update(correlated_kernel_rows=len(rows), submitted_rows=len(submit), queued_rows=len(queued),
                               first_kernel_ns=None if earlier_unbound else first,
                               first_kernel_correlation=first_kernel["correlation"] if first_kernel is not None and not earlier_unbound else None,
                               first_kernel_submitted_ns=kernel_submit,
                               first_kernel_submitted_to_start_ns=None if kernel_submit is None else first - kernel_submit,
                               first_submitted_ns=first_submit if len(submit) == len(rows) else None,
                               submitted_kernel_example=submitted_kernel_example,
                               submitted_to_kernel_observed_union_ns=span_union(submit) if submit else None,
                               queued_to_submitted_observed_union_ns=span_union(queued) if queued else None)
    return split, dict(gaps)


def reconcile_attempt(row, scope, requests, tasks, batches, by_task, split):
    key = attempt_key(row)
    records = requests.get(key, {})
    body, docs, terminal = (one(records.get(event, [])) for event in ("body", "documents", "http_terminal"))
    sample = {"lane": key[0], "ordinal": key[1], "http_status": row["status"],
              "http_elapsed_ns": row["elapsed_ns"], "status": "body_unproved"}
    if (terminal is not None and isinstance(terminal.get("status"), str) and terminal["status"] in TERMINAL
            and in_scope(terminal["mono_ns"], scope)
            and integer(terminal.get("status_code")) and terminal["status_code"] <= 599):
        sample["server_terminal"] = {"status": terminal["status"], "status_code": terminal.get("status_code"),
                                     "mono_ns": terminal["mono_ns"]}
    if body is None or not in_scope(body["mono_ns"], scope) or terminal is not None and terminal["mono_ns"] < body["mono_ns"]:
        return sample
    sample.update(body_ns=body["mono_ns"], status="enqueue_unproved")
    enqueued = records.get("enqueue", [])
    if (docs is None or not integer(docs.get("count"), 1) or len(enqueued) != docs["count"]
            or sorted(item.get("doc") for item in enqueued if integer(item.get("doc"))) != list(range(docs["count"]))
            or not all(in_scope(item["mono_ns"], scope) and body["mono_ns"] <= docs["mono_ns"] <= item["mono_ns"]
                       and (terminal is None or item["mono_ns"] <= terminal["mono_ns"])
                       and len(tasks.get(item.get("task"), {}).get("enqueue", [])) == 1 for item in enqueued)):
        return sample
    first_batches, details = [], []
    sample.update(status="batch_unproved", documents=docs["count"], tasks=details,
                  enqueue_ns=min(item["mono_ns"] for item in enqueued))
    sample["body_to_enqueue_ns"] = sample["enqueue_ns"] - body["mono_ns"]
    tokens = group(records.get("tokenize", []), task_key)
    incomplete = sorted(batch["start_ns"] for batch in batches.values() if batch["in_scope"] and not batch["membership_complete"])
    for item in sorted(enqueued, key=lambda entry: entry["doc"]):
        task = item["task"]
        times = tasks[task]
        detail = {"task": task, "doc": item["doc"], "enqueue_ns": item["mono_ns"]}
        details.append(detail)
        transitions = [event for name in TASK_EVENTS for event in times.get(name, [])]
        detail["transitions"] = [
            {"event": event["event"], "mono_ns": event["mono_ns"],
             **({"status": event["status"]} if isinstance(event.get("status"), str) and event["status"] in TERMINAL else {}),
             **({"slot": event["slot"]} if integer(event.get("slot")) else {})}
            for event in sorted(transitions, key=lambda event: event["mono_ns"])
            if in_scope(event["mono_ns"], scope) and item["mono_ns"] <= event["mono_ns"]]
        terminals = times.get("task_terminal", [])
        terminal_task = one(terminals)
        detail["tokenize"] = [{field: token[field] for field in ("start_ns", "end_ns", "thread_cpu_ns", "tokens")} |
                              {"thread_cpu_status": token.get("thread_cpu_status", "observed")}
                              for token in tokens[task]
                              if body["mono_ns"] <= token["start_ns"] <= token["end_ns"] <= item["mono_ns"]]
        seen = by_task[task]
        detail["batch_ids"] = [batch["batch_id"] for batch in seen]
        first = seen[0] if seen else None
        if (first is None or not first["in_scope"] or not first["membership_complete"] or len(terminals) > 1 or
                not item["mono_ns"] <= first["start_ns"] or terminal_task is not None and terminal_task["mono_ns"] < first["end_ns"]):
            continue
        earlier = bisect_left(incomplete, item["mono_ns"])
        if earlier < len(incomplete) and incomplete[earlier] <= first["start_ns"]:
            continue
        member = next(row for row in first["members"] if row["task"] == task)
        assignments = [row for row in times.get("assigned", []) if row["tid"] == first["tid"]
                       and item["mono_ns"] <= row["mono_ns"] <= first["start_ns"]]
        last_assignment = max((row["mono_ns"] for row in assignments), default=None)
        latest = one([row for row in assignments if row["mono_ns"] == last_assignment])
        if latest is None or latest.get("slot") != member["slot"]:
            continue
        detail["first_batch_id"] = first["batch_id"]
        first_batches.append((first, item["mono_ns"]))
        active = item.get("active_batch")
        prior = batches.get(active) if integer(active, 1) else None
        dequeues = times.get("dequeue", [])
        first_dequeue_ns = min((row["mono_ns"] for row in dequeues), default=None)
        first_dequeue = one([row for row in dequeues if row["mono_ns"] == first_dequeue_ns])
        if (prior is not None and prior["in_scope"] and prior["membership_complete"]
                and prior["tid"] == first["tid"] and prior["batch_id"] != first["batch_id"]
                and first_dequeue is not None and first_dequeue["tid"] == prior["tid"]
                and prior["start_ns"] < item["mono_ns"] < prior["end_ns"] < first_dequeue["mono_ns"] <= first["start_ns"]
                and not any(member["task"] == task for member in prior["members"])):
            detail["blocking_batch"] = {"batch_id": active, "lower_bound_ns": prior["end_ns"] - item["mono_ns"]}
    if len(first_batches) != len(enqueued):
        return sample
    first, associated_enqueue = min(first_batches, key=lambda pair: (pair[0]["start_ns"], pair[1]))
    if any(batch["start_ns"] == first["start_ns"] and batch["batch_id"] != first["batch_id"] for batch, _ in first_batches):
        return sample
    observed = split.get(first["batch_id"], {})
    submit, kernel = (observed.get(key) for key in ("first_submitted_ns", "first_kernel_ns"))
    sample.update(status="first_batch_observed", first_batch_id=first["batch_id"], batch_start_ns=first["start_ns"],
                  first_batch_task_enqueue_ns=associated_enqueue, enqueue_to_first_batch_ns=first["start_ns"] - sample["enqueue_ns"],
                  first_submitted_ns=submit, first_kernel_ns=kernel,
                  first_kernel_correlation=observed.get("first_kernel_correlation"),
                  first_kernel_submitted_ns=observed.get("first_kernel_submitted_ns"),
                  first_kernel_submitted_to_start_ns=observed.get("first_kernel_submitted_to_start_ns"),
                  submitted_rows_in_first_batch=observed.get("submitted_rows"),
                  submitted_kernel_example=observed.get("submitted_kernel_example"),
                  batch_to_submit_ns=None if submit is None else submit - first["start_ns"],
                  first_submit_to_first_kernel_ns=None if submit is None or kernel is None or submit > kernel else kernel - submit)
    return sample


def report(case, server_path, cupti_path, scope_path):
    scope_raw = scope_path.read_bytes()
    scope = json.loads(scope_raw, object_pairs_hook=_unique_object)
    http = summarize_http(case, scope["gateway_sha256"])
    starts, rows, _, log_hash = _timing_rows(case / "gateway.log")
    before, after, _ = _cut_window(case)
    matched = gateway_bound(scope, case, http, starts, before, after, log_hash)
    server, server_errors, server_hash, server_bytes = read_ledger(server_path, SERVER_EVENTS, CAP_SERVER)
    cuda, cuda_errors, cuda_hash, cuda_bytes = read_ledger(cupti_path, CUPTI_EVENTS, CAP_CUPTI)
    header, footer = one(server["start"]) or {}, one(server["end"]) or {}
    ch, cf = one(cuda["start"]) or {}, one(cuda["end"]) or {}
    repaired = ("collector_revision" in scope or "ts1_activity_version" in ch or "ts1_activity" in cf or
                any(key in footer for key in (*SERVER_DROP_FIELDS, *SERVER_CPU_FIELDS.values())))
    server_integrity = server_trace_integrity(server, server_errors, server_bytes, scope, require_diagnostics=repaired)
    server_usable = (matched and server_integrity and isinstance(scope.get("instrumented_server_sha256"), str)
                     and re.fullmatch(r"[a-f0-9]{64}", scope["instrumented_server_sha256"]) is not None
                     and all(scope.get(key) is True for key in ("ingress_exclusive", "server_idle_at_start", "server_idle_at_end")))
    requests, tasks, batches, by_task, unpaired = (server_index(server, scope, server_errors)
                                                   if server_usable else ({}, {}, {}, {}, False))
    server_usable = server_usable and not any(server_errors.values())
    incomplete = sum(not batch["membership_complete"] for batch in batches.values())
    if incomplete:
        server_errors["incomplete_server_batch_membership"] += incomplete
    server_ok = server_usable and not unpaired and not incomplete
    cupti_integrity = cupti_trace_integrity(cuda, cuda_errors, cuda_bytes, scope, require_diagnostics=repaired)
    cuda_ok = cupti_integrity and server_ok and header.get("correlation_bridge") is True
    if cuda_ok and repaired:
        cuda_ok = cuda_structure(cuda, batches, cuda_errors)
    phase_expected = host_phase_expected(cuda, scope)
    phase_errors = Counter()
    phase_ok, phases = host_phase_index(cuda, batches, scope, phase_errors) if cuda_ok and phase_expected else (False, {})
    split, cuda_gaps = (cuda_index(cuda, batches, scope, host_phases=phases if phase_ok else None)
                        if cuda_ok else ({}, {}))
    if any(cuda_gaps.get(key, 0) for key in ("malformed_batch_wrapper", "malformed_api_interval", "malformed_kernel_interval")):
        cuda_ok, split = False, {}
    if phase_expected and not cuda_ok:
        phase_errors["host_phase_base_cuda_unavailable"] += 1
        phase_ok, phases = False, {}
    selected = [row for row in rows if matched and row["lane"] in LANES and before[1][row["lane"]] < row["ordinal"] <= after[1][row["lane"]]]
    batch_membership = by_task if not unpaired else defaultdict(list)
    requests_report = [reconcile_attempt(row, scope, requests, tasks, batches, batch_membership, split) if server_usable else
                       {"lane": row["lane"], "ordinal": row["ordinal"], "http_status": row["status"],
                        "http_elapsed_ns": row["elapsed_ns"], "status": "owned_server_unproved"} for row in selected]
    blockers = {task["blocking_batch"]["batch_id"] for row in requests_report for task in row.get("tasks", [])
                if "blocking_batch" in task}
    expected = http["expected_actual_attempts"]
    fields = ("body_ns", "enqueue_ns", "batch_start_ns", "first_submitted_ns", "first_kernel_ns",
              "first_kernel_submitted_ns", "submitted_kernel_example")
    coverage = {field: {"observed": sum(row.get(field) is not None for row in requests_report), "expected": expected}
                for field in fields}
    coverage["explicit_blocker"] = {"observed": sum(any("blocking_batch" in task for task in row.get("tasks", []))
                                                    for row in requests_report), "expected": expected}
    durations = {name: describe([row[name] / 1e6 for row in requests_report if row.get(name) is not None], expected)
                 for name in ("body_to_enqueue_ns", "enqueue_to_first_batch_ns", "batch_to_submit_ns", "first_submit_to_first_kernel_ns",
                              "first_kernel_submitted_to_start_ns")}
    coverage["blocking_batch_cuda_split"] = {"observed": sum(batch in split for batch in blockers), "expected": len(blockers)}
    coverage["blocking_batch_thread_cpu"] = {"observed": sum(batches[batch]["cpu_ns"] is not None for batch in blockers),
                                             "expected": len(blockers)}
    coverage["blocking_batch_unclassified_thread_cpu"] = {
        "observed": sum(split.get(batch, {}).get("unclassified_thread_cpu_ns") is not None for batch in blockers),
        "expected": len(blockers)}
    coverage["task_first_batch"] = {"observed": sum("first_batch_id" in task for row in requests_report for task in row.get("tasks", [])),
                                    "expected": sum(len(row.get("tasks", [])) for row in requests_report)}
    checks = {"gateway_bound": matched, "server_trace_bound": server_ok, "cupti_trace_bound": cuda_ok}
    host_phase_report = {}
    if phase_expected:
        checks["host_phase_trace_bound"] = phase_ok
        host_phase_report["host_phases"] = {
            "abi_sha256": scope.get("host_phase_abi_sha256"),
            "capability": {key: ch.get(key) for key in HOST_PHASE_CAPABILITY},
            "records": len(cuda["ts1_host_phase"]),
            "footer_count": cf.get("ts1_host_phase_count"),
            "footer_invalid": cf.get("ts1_host_phase_invalid"),
            "footer_cpu_missing": cf.get("ts1_host_phase_cpu_missing"),
            "errors": dict(phase_errors),
            "coverage": phase_coverage(batches, phases),
            "blocking_batch_coverage": phase_coverage({batch: batches[batch] for batch in blockers}, phases),
        }
    return {"schema": "routecache.reranker-ts1.report.v1", "formal_acceptance": False, "http": http, "coverage": coverage,
            "checks": checks, **host_phase_report,
            "sha256": {"server": server_hash, "cupti": cuda_hash, "scope": sha256(scope_raw).hexdigest()},
            "bytes": {"server": server_bytes, "cupti": cuda_bytes},
            "integrity": {"server": dict(server_errors), "cupti": dict(cuda_errors), "cuda_join": cuda_gaps,
                          "server_unpaired_batches": unpaired,
                          "server_footer": {key: footer[key] for key in
                                            ("dropped", *SERVER_DROP_FIELDS, *SERVER_CPU_FIELDS.values(), "rejected_headers")
                                            if integer(footer.get(key))},
                          "server_rejected_headers": footer.get("rejected_headers") if integer(footer.get("rejected_headers")) else None,
                          "cupti_footer": {key: cf[key] for key in ("dropped", "invalid", "flush_errors", "ts1_invalid",
                                                                  "ts1_batch_count", "ts1_api_count", "error", "truncated")
                                           if integer(cf.get(key)) or type(cf.get(key)) is bool},
                          "cupti_activity": {key: cf["ts1_activity"][key] for key in (*CUPTI_ACTIVITY_ERRORS, *CUPTI_ACTIVITY_COUNTS)
                                             if isinstance(cf.get("ts1_activity"), dict) and integer(cf["ts1_activity"].get(key))}},
            "requests": requests_report, "stage_ms": durations,
            "blocking_batches": {batch: batches[batch] | {"cuda_split": split.get(batch)} for batch in sorted(blockers)}}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for arg in ("case", "server_trace", "cupti_trace", "scope"):
        parser.add_argument(arg, type=Path)
    args = parser.parse_args()
    print(json.dumps(report(args.case, args.server_trace, args.cupti_trace, args.scope), indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
