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
CUPTI_EVENTS = {"start", "end", "clock", "kernel", "ts1_batch", "ts1_api", "ts1_external", "cpu", "api"}
API_FIELDS = ("batch_id", "correlation", "tid", "kind", "api", "class", "start_ns", "end_ns", "cpu_start_ns", "cpu_end_ns", "result")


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
                    if event == "ts1_api" and "v" in row:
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
    cpu = span_union((row["cpu_start_ns"], row["cpu_end_ns"]) for row in rows)
    return {"calls": len(rows), "wall_union_ns": wall, "thread_cpu_union_ns": cpu}


def valid_interval(row):
    return (nonnegative_ns(row, ("start_ns", "end_ns", "cpu_start_ns", "cpu_end_ns"))
            and 0 < row["start_ns"] <= row["end_ns"]
            and 0 <= row["cpu_end_ns"] - row["cpu_start_ns"] <= row["end_ns"] - row["start_ns"])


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
                if event == "tokenize" and not integer(task_key(row)):
                    errors["invalid_tokenize_task_key"] += 1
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
                and integer(end.get("thread_cpu_ns")) and end["thread_cpu_ns"] <= end["mono_ns"] - start["mono_ns"]
                and integer(start.get("tokens"), 1) and type(end.get("result")) is int):
            errors["invalid_decode_interval"] += 1
            continue
        ids = {row["task"] for row in members}
        complete = (start.get("complete") is True and len(ids) == len(members) and
                    sum(row["tokens"] for row in members) == start["tokens"])
        item = {"batch_id": batch, "tid": start["tid"], "start_ns": start["mono_ns"], "end_ns": end["mono_ns"],
                "tokens": start["tokens"], "members": members, "membership_complete": complete,
                "cpu_ns": end["thread_cpu_ns"], "result": end["result"], "correlation": start.get("correlation") is True,
                "in_scope": in_scope(start["mono_ns"], scope) and in_scope(end["mono_ns"], scope)}
        batches[batch] = item
        for task in ids:
            by_task[task].append(item)
    for items in by_task.values():
        items.sort(key=lambda row: row["start_ns"])
    return requests, tasks, batches, by_task, bool(starts.keys() ^ ends.keys())


def cuda_index(records, batches, scope):
    brackets, api, launches, kernels = defaultdict(list), defaultdict(list), defaultdict(list), defaultdict(list)
    gaps = Counter()
    for row in records["ts1_batch"]:
        if integer(row.get("batch_id"), 1) and integer(row.get("tid"), 1) and integer(row.get("api_count")) and valid_interval(row):
            brackets[row["batch_id"]].append(row)
        else:
            gaps["malformed_batch_wrapper"] += 1
    for row in records["ts1_api"]:
        if (integer(row.get("batch_id"), 1) and unsigned(row.get("tid"), 32, 1) and unsigned(row.get("correlation"), 32, 1)
                and row.get("class") in ("launch", "sync", "graph_prepare") and type(row.get("result")) is int
                and row.get("kind") in ("driver", "runtime") and isinstance(row.get("api"), str) and row["api"] and valid_interval(row)):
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

    def trustworthy(batch, span):
        return (span is not None and batch["in_scope"] and batch["correlation"] and batch["tid"] == span["tid"]
                and span["start_ns"] <= batch["start_ns"] <= batch["end_ns"] <= span["end_ns"]
                and batch["cpu_ns"] <= span["cpu_end_ns"] - span["cpu_start_ns"])

    split, valid_apis = {}, {}
    for batch_id, batch in batches.items():
        span = one(brackets[batch_id])
        if not trustworthy(batch, span):
            continue
        rows = api[batch_id]
        if len(rows) != span["api_count"] or any(not (row["tid"] == span["tid"] and batch["start_ns"] <= row["start_ns"] <= row["end_ns"] <= batch["end_ns"]
                    and span["cpu_start_ns"] <= row["cpu_start_ns"] <= row["cpu_end_ns"] <= span["cpu_end_ns"]) for row in rows):
            gaps["api_crosses_same_thread_decode"] += 1
            continue
        total = wall_cpu_union(rows)
        observed = {f"cuda_{name}_observed": wall_cpu_union([row for row in rows if row["class"] == api_class])
                    for name, api_class in (("sync", "sync"), ("launch_api", "launch"), ("graph_prepare", "graph_prepare"))}
        if total["thread_cpu_union_ns"] > batch["cpu_ns"]:
            gaps["api_cpu_exceeds_actual_decode"] += 1
            continue
        valid_apis[batch_id] = rows
        wall = batch["end_ns"] - batch["start_ns"]
        split[batch_id] = {"wall_ns": wall, **observed,
                           "cuda_host_union": total, "thread_cpu_ns": batch["cpu_ns"],
                           "unclassified_thread_cpu_ns": batch["cpu_ns"] - total["thread_cpu_union_ns"],
                           "unclassified_wall_ns": wall - total["wall_union_ns"]}
        publish_wall, publish_cpu = span.get("publish_wall_ns"), span.get("publish_cpu_ns")
        if integer(publish_wall) and integer(publish_cpu) and publish_cpu <= publish_wall:
            split[batch_id]["trace_publish_after_decode"] = {"wall_ns": publish_wall, "thread_cpu_ns": publish_cpu}
    device = defaultdict(list)
    unbound = []
    for correlation, rows in kernels.items():
        launch = one(launches[correlation])
        graph_ids = {row.get("graph_id") for row in rows if integer(row.get("graph_id"))}
        nodes = {row.get("graph_node_id") for row in rows if integer(row.get("graph_node_id"), 1)}
        graph = launch is not None and "GraphLaunch" in launch["api"]
        graph_ok = (len(graph_ids) == 1 and 0 not in graph_ids and len(nodes) == len(rows)
                    and all(row.get("graph_id") in graph_ids for row in rows)) if graph else (
                        len(rows) == 1 and graph_ids == {0} and rows[0].get("graph_node_id") == 0)
        if (launch is not None and launch["batch_id"] in valid_apis and launch["result"] == 0
                and graph_ok and all(launch["start_ns"] <= row["start_ns"] and in_scope(row["end_ns"], scope) for row in rows)):
            device[launch["batch_id"]].extend(rows)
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
        submit = [(row["submitted_ns"], row["start_ns"]) for row in rows
                  if integer(row.get("submitted_ns"), 1) and batch["start_ns"] <= row["submitted_ns"] <= row["start_ns"]]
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
        detail["tokenize"] = [{field: token[field] for field in ("start_ns", "end_ns", "thread_cpu_ns", "tokens")}
                              for token in tokens[task] if nonnegative_ns(token, ("start_ns", "end_ns", "thread_cpu_ns", "tokens"))
                              and body["mono_ns"] <= token["start_ns"] <= token["end_ns"] <= item["mono_ns"]
                              and token["thread_cpu_ns"] <= token["end_ns"] - token["start_ns"]]
        seen = by_task[task]
        detail["batch_ids"] = [batch["batch_id"] for batch in seen]
        first = seen[0] if seen else None
        if (first is None or not first["in_scope"] or not first["membership_complete"] or len(terminals) > 1 or
                not item["mono_ns"] <= first["start_ns"] or terminal_task is not None and terminal_task["mono_ns"] < first["end_ns"]):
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
        if (prior is not None and prior["in_scope"] and prior["tid"] == first["tid"] and prior["batch_id"] != first["batch_id"]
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
    header, footer = one(server["start"]), one(server["end"])
    server_ok = (matched and not server_errors and owned(header, scope, "scope") and footer is not None
                 and footer.get("pid") == scope["server_pid"] and footer.get("scope") == scope["run_token"]
                 and all(type(row.get("version")) is int and row["version"] == 1 for row in (header, footer))
                 and all(type(limit) is int and limit == CAP_SERVER for limit in
                         (header.get("max_bytes"), footer.get("max_bytes"), scope.get("server_max_bytes")))
                 and isinstance(scope.get("instrumented_server_sha256"), str)
                 and re.fullmatch(r"[a-f0-9]{64}", scope["instrumented_server_sha256"]) is not None
                 and all(scope.get(key) is True for key in ("ingress_exclusive", "server_idle_at_start", "server_idle_at_end"))
                 and server_bytes <= CAP_SERVER
                 and gate(footer, ("dropped",), ("error", "truncated")))
    requests, tasks, batches, by_task, unpaired = server_index(server, scope, server_errors) if server_ok else ({}, {}, {}, {}, False)
    server_ok = server_ok and not any(server_errors.values())
    ch, cf = one(cuda["start"]) or {}, one(cuda["end"]) or {}
    _, cap = bind_activity_cap(ch, cf, scope, cuda_bytes, cuda_errors)
    segments = clock_segments(cuda["clock"], cuda_errors)
    cuda_ok = (server_ok and not unpaired and not any(cuda_errors.values()) and cap == CAP_CUPTI
               and header.get("correlation_bridge") is True
               and owned(ch, scope, "run_token") and type(ch.get("cupti_version")) is int and ch["cupti_version"] == 26
               and all(ch.get(key) is True for key in ("clock_step_guard", "ts1_requested", "ts1_enabled", "latency_enabled"))
               and gate(cf, ("dropped", "invalid", "flush_errors", "ts1_invalid"), ("error", "truncated", "clock_step"))
               and covers(segments, scope["start_mono_ns"], scope["end_mono_ns"]))
    for key, event in (("ts1_batch_count", "ts1_batch"), ("ts1_api_count", "ts1_api")):
        if type(cf.get(key)) is not int or cf[key] != len(cuda[event]):
            cuda_errors["mismatched_footer_counts"] += 1
            cuda_ok = False
    split, cuda_gaps = cuda_index(cuda, batches, scope) if cuda_ok else ({}, {})
    if any(cuda_gaps.get(key, 0) for key in ("malformed_batch_wrapper", "malformed_api_interval", "malformed_kernel_interval")):
        cuda_ok, split = False, {}
    selected = [row for row in rows if matched and row["lane"] in LANES and before[1][row["lane"]] < row["ordinal"] <= after[1][row["lane"]]]
    batch_membership = by_task if not unpaired else defaultdict(list)
    requests_report = [reconcile_attempt(row, scope, requests, tasks, batches, batch_membership, split) if server_ok else
                       {"lane": row["lane"], "ordinal": row["ordinal"], "http_status": row["status"],
                        "http_elapsed_ns": row["elapsed_ns"], "status": "owned_server_unproved"} for row in selected]
    blockers = {task["blocking_batch"]["batch_id"] for row in requests_report for task in row.get("tasks", [])
                if "blocking_batch" in task}
    expected = http["expected_actual_attempts"]
    fields = ("body_ns", "enqueue_ns", "batch_start_ns", "first_submitted_ns", "first_kernel_ns", "first_kernel_submitted_ns")
    coverage = {field: {"observed": sum(row.get(field) is not None for row in requests_report), "expected": expected}
                for field in fields}
    coverage["explicit_blocker"] = {"observed": sum(any("blocking_batch" in task for task in row.get("tasks", []))
                                                    for row in requests_report), "expected": expected}
    durations = {name: describe([row[name] / 1e6 for row in requests_report if row.get(name) is not None], expected)
                 for name in ("body_to_enqueue_ns", "enqueue_to_first_batch_ns", "batch_to_submit_ns", "first_submit_to_first_kernel_ns",
                              "first_kernel_submitted_to_start_ns")}
    coverage["blocking_batch_cuda_split"] = {"observed": sum(batch in split for batch in blockers), "expected": len(blockers)}
    coverage["task_first_batch"] = {"observed": sum("first_batch_id" in task for row in requests_report for task in row.get("tasks", [])),
                                    "expected": sum(len(row.get("tasks", [])) for row in requests_report)}
    return {"schema": "routecache.reranker-ts1.report.v1", "formal_acceptance": False, "http": http, "coverage": coverage,
            "checks": {"gateway_bound": matched, "server_trace_bound": server_ok, "cupti_trace_bound": cuda_ok},
            "sha256": {"server": server_hash, "cupti": cuda_hash, "scope": sha256(scope_raw).hexdigest()},
            "bytes": {"server": server_bytes, "cupti": cuda_bytes},
            "integrity": {"server": dict(server_errors), "cupti": dict(cuda_errors), "cuda_join": cuda_gaps,
                          "server_unpaired_batches": unpaired,
                          "server_rejected_headers": footer.get("rejected_headers") if footer and integer(footer.get("rejected_headers")) else None},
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
