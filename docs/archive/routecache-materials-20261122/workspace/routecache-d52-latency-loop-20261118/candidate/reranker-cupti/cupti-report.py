"""Locate trial-only reranker kernels within independently reconciled HTTP windows."""

import argparse
from bisect import bisect_left, bisect_right
from collections import Counter, defaultdict
from dataclasses import asdict, dataclass
from decimal import Decimal, InvalidOperation
from hashlib import sha256
import json
from pathlib import Path
import re
import sys
from urllib.parse import urlsplit


sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "runner"))
from cpu_chain_report import describe
from rerank_http_timing_report import _cut_window, _timing_rows, _unique_object, summarize as http_report


GATEWAY_SHA = "7ff7c98d323bb107b73dfb23948d47216349e97497fe37984723bc01b3e96048"
LANES = ("lookup", "background")
MAX_ANCHOR_GAP_NS = 250_000_000
MAX_ANCHOR_BRACKET_NS = 100_000
DEFAULT_ACTIVITY_MAX_BYTES = 64 * 1024 * 1024
EXTENDED_ACTIVITY_MAX_BYTES = 192 * 1024 * 1024
CPU_KINDS = ("decode", "tokenize")


def integer(value, minimum=0):
    return type(value) is int and minimum <= value < 2**63


@dataclass(frozen=True)
class Clock:
    low: int
    cupti: int
    wall: int
    high: int

    @property
    def offset(self):
        return self.wall - self.high, self.wall - self.low


@dataclass(frozen=True)
class Window:
    start_low: int
    start_high: int
    end_low: int
    end_high: int


def clock_segments(rows, integrity):
    anchors = []
    for row in rows:
        values = tuple(row.get(field) for field in ("mono_before_ns", "cupti_ns", "wall_ns", "mono_after_ns"))
        if not all(integer(x, 1) for x in values):
            integrity["invalid_clock_anchor"] += 1
            anchors.append(None)
            continue
        clock = Clock(*values)
        if not clock.low <= clock.cupti <= clock.high or clock.high - clock.low > MAX_ANCHOR_BRACKET_NS:
            integrity["unproved_clock_domain"] += 1
            clock = None
        anchors.append(clock)
    segments = []
    for first, last in zip(anchors, anchors[1:]):
        if first is None or last is None:
            continue
        low, high = first.offset
        later_low, later_high = last.offset
        if (first.high >= last.low or first.cupti >= last.cupti or first.wall >= last.wall or
                last.high - first.low > MAX_ANCHOR_GAP_NS or max(low, later_low) > min(high, later_high)):
            integrity["discontinuous_clock_segment"] += 1
            continue
        segments.append((first, last))
    return segments


def covers(segments, first, last):
    end = first
    for left, right in segments:
        if left.low <= end <= right.high:
            end = right.high
            if end >= last:
                return True
    return False


def http_window(row, segments):
    wall, elapsed = row["start_unix_ns"], row["elapsed_ns"]
    for first, last in segments:
        if first.wall <= wall <= last.wall:
            offset_low = min(first.offset[0], last.offset[0])
            offset_high = max(first.offset[1], last.offset[1])
            lo, hi = wall - offset_high, wall - offset_low
            if covers(segments, lo, hi + elapsed):
                return Window(lo, hi, lo + elapsed, hi + elapsed)
    return None


def read_activity(path):
    records = {event: [] for event in ("start", "clock", "kernel", "api", "cpu", "end")}
    integrity, digest = Counter(), sha256()
    first = last = None
    bytes_read = 0
    with path.open("rb") as handle:
        for line in handle:
            digest.update(line)
            bytes_read += len(line)
            if not line.endswith(b"\n"):
                integrity["activity_truncated_line"] += 1
                continue
            try:
                row = json.loads(line, object_pairs_hook=_unique_object)
                kind = row["event"]
                records[kind].append(row)
            except (ValueError, KeyError, TypeError):
                integrity["activity_malformed_line"] += 1
                continue
            if first is None:
                first = kind
            last = kind
    if first != "start" or len(records["start"]) != 1:
        integrity["activity_ambiguous_start"] += 1
    if last != "end" or len(records["end"]) != 1:
        integrity["activity_ambiguous_end"] += 1
    return records, integrity, digest.hexdigest(), bytes_read


def bind_activity_cap(header, footer, scope, trace_bytes, integrity):
    witnesses = (header, footer, scope if isinstance(scope, dict) else {})
    declared = any("max_bytes" in witness for witness in witnesses)
    limit = DEFAULT_ACTIVITY_MAX_BYTES
    if declared:
        if not all(type(witness.get("max_bytes")) is int and witness["max_bytes"] == EXTENDED_ACTIVITY_MAX_BYTES
                   for witness in witnesses):
            integrity["activity_cap_unbound"] += 1
            return declared, None
        limit = EXTENDED_ACTIVITY_MAX_BYTES
    if trace_bytes > limit:
        integrity["activity_exceeds_cap"] += 1
    return declared, limit


def endpoint_is_trial(case, config_sha):
    import yaml

    try:
        raw = (case / "gateway.yaml").read_bytes()
        if sha256(raw).hexdigest() != config_sha:
            return False
        config = yaml.safe_load(raw)
        endpoint = urlsplit(config["cache"]["l3"]["reranker"]["endpoint"])
        return endpoint.scheme == "http" and endpoint.netloc == "127.0.0.1:18193"
    except (OSError, KeyError, TypeError, ValueError, AttributeError, yaml.YAMLError):
        return False


def safe_scope(scope, trace_header, http, before, after):
    if not isinstance(scope, dict) or before is None or after is None:
        return False
    process_start = scope.get("gateway_process_start_time_seconds")
    if not isinstance(process_start, str):
        return False
    try:
        process_start = Decimal(process_start)
    except InvalidOperation:
        return False
    return (
        scope.get("schema") == "routecache.reranker-cupti.scope.v1"
        and scope.get("gateway_sha256") == GATEWAY_SHA
        and process_start.is_finite() and process_start == before[0] == after[0]
        and all(integer(scope.get(field), 1) for field in ("gateway_pid", "server_pid", "start_mono_ns", "end_mono_ns"))
        and scope["gateway_pid"] != scope["server_pid"]
        and scope["start_mono_ns"] < scope["end_mono_ns"]
        and scope["gateway_pid"] == http["startup_pid"]
        and scope["server_pid"] == trace_header.get("pid")
        and all(scope.get(field) is True for field in ("ingress_exclusive", "server_idle_at_start", "server_idle_at_end"))
        and isinstance(scope.get("run_token"), str) and re.fullmatch(r"[a-f0-9]{32}", scope["run_token"]) is not None
        and isinstance(scope.get("boot_id"), str)
        and re.fullmatch(r"[a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12}", scope["boot_id"]) is not None
        and isinstance(scope.get("time_ns"), str) and re.fullmatch(r"time:\[[0-9]+\]", scope["time_ns"]) is not None
        and all(scope[key] == trace_header.get(key) for key in ("run_token", "boot_id", "time_ns"))
    )


def parse_kernels(rows, integrity):
    kernels = []
    for row in rows:
        start, end = row.get("start_ns"), row.get("end_ns")
        if (not integer(start, 1) or not integer(end, 1) or start >= end or
                not all(integer(row.get(field)) for field in ("device", "context", "stream", "correlation"))):
            integrity["invalid_kernel_interval"] += 1
            continue
        kernels.append(row)
    if len({row["device"] for row in kernels}) > 1:
        integrity["multiple_trace_devices"] += 1
    return sorted(kernels, key=lambda row: row["start_ns"])


def interval_union(rows):
    total = 0
    start, end = rows[0]["start_ns"], rows[0]["end_ns"]
    first = start
    for row in rows[1:]:
        if row["start_ns"] > end:
            total += end - start
            start, end = row["start_ns"], row["end_ns"]
        else:
            end = max(end, row["end_ns"])
    return total + end - start, end - first


def queue_windows(kernels, window, enabled):
    enqueue, submit = [], []
    if enabled:
        for row in kernels:
            q, s = row.get("queued_ns"), row.get("submitted_ns")
            if not integer(s, 1) or not window.start_high <= s <= row["start_ns"]:
                continue
            if q is not None and (not integer(q, 1) or not window.start_high <= q <= s):
                continue
            submit.append((row["start_ns"] - s) / 1e6)
            if q is not None:
                enqueue.append((s - q) / 1e6)
    return describe(enqueue, len(kernels)), describe(submit, len(kernels))


def unsigned(value, bits, minimum=0):
    return type(value) is int and minimum <= value < 2**bits


def api_row(row):
    start, end = row.get("start_ns"), row.get("end_ns")
    return (integer(start, 1) and integer(end, 1) and start <= end
            and row.get("kind") in ("driver", "runtime") and row.get("launch") in ("kernel", "graph")
            and all(unsigned(row.get(key), 32, 1) for key in ("tid", "cbid", "correlation"))
            and unsigned(row.get("result"), 32))


def correlation_launch(kernels, apis):
    if not apis:
        return "kernel_launch_id_missing", None
    if len(apis) != 1:
        return "launch_id_ambiguous", None
    api = apis[0]
    graph_ids = {row["graph_id"] for row in kernels}
    nodes = {row["graph_node_id"] for row in kernels}
    if api["launch"] == "graph":
        if len(graph_ids) != 1 or 0 in graph_ids or 0 in nodes or len(nodes) != len(kernels):
            return "graph_launch_unproved", None
    elif len(kernels) != 1 or graph_ids != {0} or nodes != {0}:
        return "kernel_launch_unproved", None
    if api["result"] != 0:
        return "launch_api_failed", None
    if api["start_ns"] > kernels[0]["start_ns"]:
        return "api_starts_after_kernel", None
    return "matched", api


class LaunchLedger:
    def __init__(self, kernels, rows, footer, *, mode_bound):
        self.mode_bound = mode_bound
        self.invalid_rows = sum(not api_row(row) for row in rows)
        self.invalid_kernel_links = sum(not (unsigned(row.get("graph_id"), 32)
                                             and unsigned(row.get("graph_node_id"), 64)) for row in kernels)
        invalid = footer.get("api_invalid")
        self.collector_invalid = invalid if integer(invalid) else None
        self.complete = (mode_bound and not self.invalid_rows and not self.invalid_kernel_links
                         and self.collector_invalid == 0)
        self.bindings = {}
        self.orphan_starts = []
        self.orphan_max_ends = []
        if not self.complete:
            return
        by_kernel, by_api = defaultdict(list), defaultdict(list)
        for row in kernels:
            by_kernel[row["correlation"]].append(row)
        for row in rows:
            by_api[row["correlation"]].append(row)
        for key, children in by_kernel.items():
            status, api = correlation_launch(children, by_api.get(key, ()))
            self.bindings[key] = status, api, max(row["end_ns"] for row in children)
        # A launch with no exact, usable device link can hide an earlier launch in a request.
        for row in sorted(rows, key=lambda row: row["start_ns"]):
            if self.bindings.get(row["correlation"], (None, None))[1] is None:
                self.orphan_starts.append(row["start_ns"])
                self.orphan_max_ends.append(max(row["end_ns"], self.orphan_max_ends[-1] if self.orphan_max_ends else 0))

    def attempt(self, window, kernels):
        if not self.mode_bound:
            return {"status": "launch_mode_unproved"}
        if not self.complete:
            return {"status": "host_or_device_link_coverage_unproved"}
        matched = {}
        for row in kernels:
            key = row["correlation"]
            status, api, last_kernel_end = self.bindings[key]
            if api is None:
                return {"status": status}
            if api["start_ns"] < window.start_high or max(api["end_ns"], last_kernel_end) > window.end_low:
                return {"status": "launch_or_children_cross_http_boundary"}
            matched[key] = api
        latest_orphan = bisect_right(self.orphan_starts, window.end_high) - 1
        if latest_orphan >= 0 and self.orphan_max_ends[latest_orphan] >= window.start_low:
            return {"status": "unmatched_host_launch_intersects_http"}
        first_kernel = kernels[0]["start_ns"]
        api = min(matched.values(), key=lambda row: row["start_ns"])
        if sum(row["start_ns"] == api["start_ns"] for row in matched.values()) > 1:
            return {"status": "first_launch_time_tied"}
        if not any(row["start_ns"] == first_kernel and row["correlation"] == api["correlation"] for row in kernels):
            return {"status": "first_launch_and_first_kernel_differ"}
        return dict(status="matched", first_launch={key: api[key] for key in
                    ("start_ns", "end_ns", "kind", "launch", "cbid", "tid", "correlation")},
                    first_kernel_start_ns=first_kernel, launch_to_kernel_count=sum(
                        row["correlation"] == api["correlation"] for row in kernels),
                    http_start_to_launch_start_ns=dict(low=api["start_ns"] - window.start_high,
                                                       high=api["start_ns"] - window.start_low),
                    launch_duration_ns=api["end_ns"] - api["start_ns"],
                    launch_start_to_kernel_start_ns=first_kernel - api["start_ns"],
                    launch_end_to_kernel_start_ns=first_kernel - api["end_ns"])


def cpu_row(row):
    start, end, cpu = (row.get(key) for key in ("start_ns", "end_ns", "cpu_ns"))
    count, result = row.get("count"), row.get("result")
    kind = row.get("kind")
    return (kind in CPU_KINDS and integer(start, 1) and integer(end, 1) and start <= end
            and integer(cpu) and cpu <= end - start and unsigned(row.get("tid"), 32, 1)
            and type(count) is int and (-1 if kind == "tokenize" else 0) <= count < 2**31
            and type(result) is int and -(2**31) <= result < 2**31)


def decode_link(calls, launch):
    if launch.get("status") != "matched":
        return {"status": "launch_api_unproved"}
    first = launch["first_launch"]
    matches = [(i, row) for i, row in enumerate(calls) if row["kind"] == "decode" and row["tid"] == first["tid"]
               and row["start_ns"] <= first["start_ns"] <= first["end_ns"] <= row["end_ns"]]
    if not matches:
        return {"status": "no_same_tid_containing_decode"}
    if len(matches) != 1:
        return {"status": "ambiguous_same_tid_containing_decode"}
    i, row = matches[0]
    return dict(status="matched", decode_call_index=i,
                decode_start_to_launch_start_ns=first["start_ns"] - row["start_ns"],
                launch_end_to_decode_end_ns=row["end_ns"] - first["end_ns"])


class CpuLedger:
    def __init__(self, rows, footer, *, mode_bound):
        self.mode_bound = mode_bound
        self.invalid_rows = sum(not cpu_row(row) for row in rows)
        invalid = footer.get("cpu_invalid")
        self.collector_invalid = invalid if integer(invalid) else None
        self.complete = mode_bound and not self.invalid_rows and self.collector_invalid == 0
        self.rows = sorted(rows, key=lambda row: row["start_ns"]) if self.complete else []
        self.starts = [row["start_ns"] for row in self.rows]
        self.max_ends = []
        for row in self.rows:
            self.max_ends.append(max(row["end_ns"], self.max_ends[-1] if self.max_ends else 0))

    def attempt(self, window, launch):
        if not self.mode_bound:
            return {"status": "cpu_mode_unproved"}
        if not self.complete:
            return {"status": "cpu_record_coverage_unproved"}
        low = bisect_left(self.max_ends, window.start_low)
        high = bisect_right(self.starts, window.end_high)
        rows = [row for row in self.rows[low:high] if row["end_ns"] >= window.start_low]
        if not rows:
            return {"status": "no_visible_cpu_calls"}
        if any(row["start_ns"] < window.start_high or row["end_ns"] > window.end_low for row in rows):
            return {"status": "cpu_call_crosses_http_boundary"}
        by_thread = {}
        same_tid_overlap = False
        for row in rows:
            previous = by_thread.get(row["tid"], 0)
            same_tid_overlap |= previous > row["start_ns"]
            by_thread[row["tid"]] = max(previous, row["end_ns"])
        calls = [{key: row[key] for key in ("kind", "start_ns", "end_ns", "tid", "cpu_ns", "count", "result")}
                 | {"wall_ns": row["end_ns"] - row["start_ns"]} for row in rows]
        return dict(status="observed_in_isolated_http_window", calls=calls, wall_union_ns=interval_union(calls)[0],
                    same_tid_call_overlap=same_tid_overlap,
                    thread_cpu_sum_ns=None if same_tid_overlap else sum(row["cpu_ns"] for row in calls),
                    launch_decode=decode_link(calls, launch))

    def summary(self, details, expected, records):
        samples = [row["llama_cpu"] for row in details]
        observed = [row for row in samples if row["status"] == "observed_in_isolated_http_window"]
        calls = {kind: [call for row in observed for call in row["calls"] if call["kind"] == kind]
                 for kind in CPU_KINDS}
        return dict(mode_bound=self.mode_bound, records=records, invalid_rows=self.invalid_rows,
                    collector_invalid=self.collector_invalid, status_counts=dict(Counter(row["status"] for row in samples)),
                    decode_link_status_counts=dict(Counter(row.get("launch_decode", {}).get("status", "cpu_window_unproved")
                                                           for row in samples)),
                    http_wall_union_ms=describe([row["wall_union_ns"] / 1e6 for row in observed], expected),
                    http_thread_cpu_sum_ms=describe([row["thread_cpu_sum_ns"] / 1e6 for row in observed
                                                     if row["thread_cpu_sum_ns"] is not None], expected),
                    observed_calls={kind: dict(wall_ms=describe([row["wall_ns"] / 1e6 for row in rows], len(rows)),
                                               thread_cpu_ms=describe([row["cpu_ns"] / 1e6 for row in rows], len(rows)))
                                    for kind, rows in calls.items()})


def attempt_gpu(row, window, peers, kernels, *, first_bad, latency, launch_ledger=None):
    if row["status"] != "completed":
        return {"attribution": "incomplete_http"}
    if window is None:
        return {"attribution": "unaligned_http"}
    if first_bad is not None and window.end_high >= first_bad:
        return {"attribution": "possible_tail_after_incomplete_http"}
    if any(peer.start_low <= window.end_high and window.start_low <= peer.end_high for peer in peers):
        return {"attribution": "overlapping_http"}
    active = [item for item in kernels if item["start_ns"] <= window.end_high and window.start_low <= item["end_ns"]]
    if not active:
        return {"attribution": "no_visible_kernel"}
    if any(item["start_ns"] < window.start_high or item["end_ns"] > window.end_low for item in active):
        return {"attribution": "kernel_crosses_http_boundary"}
    # Optional launch timestamps may reveal that a physically contained kernel originated earlier.
    if latency and any(integer(item.get(field), 1) and item[field] < window.start_high
                       for item in active for field in ("queued_ns", "submitted_ns")):
        return {"attribution": "kernel_launch_crosses_http_boundary"}
    union, envelope = interval_union(active)
    enqueue, submit = queue_windows(active, window, latency)
    result = dict(attribution="isolated_http_window", kernels=len(active), kernel_union_ns=union,
                kernel_envelope_ns=envelope, kernel_start_ns=active[0]["start_ns"],
                kernel_end_ns=active[0]["start_ns"] + envelope,
                cuda_queued_to_submitted_ms=enqueue, cuda_submitted_to_start_ms=submit)
    if launch_ledger is not None:
        result["launch_api"] = launch_ledger.attempt(window, active)
    return result


def report(case, activity, scope_path):
    scope_bytes = scope_path.read_bytes()
    scope = json.loads(scope_bytes, object_pairs_hook=_unique_object)
    http = http_report(case, GATEWAY_SHA)
    starts, rows, _, log_digest = _timing_rows(case / "gateway.log")
    before, after, cuts = _cut_window(case)
    data, integrity, trace_digest, trace_bytes = read_activity(activity)
    header = data["start"][0] if len(data["start"]) == 1 else {}
    footer = data["end"][0] if len(data["end"]) == 1 else {}
    cap_declared, cap_bytes = bind_activity_cap(header, footer, scope, trace_bytes, integrity)
    kernels = parse_kernels(data["kernel"], integrity)
    launch_requested = "launch_api_requested" in header or "launch_api_enabled" in header
    launch_bound = (header.get("launch_api_requested") is True and header.get("launch_api_enabled") is True
                    and isinstance(scope, dict) and scope.get("launch_api_enabled") is True)
    launch_ledger = LaunchLedger(kernels, data["api"], footer, mode_bound=launch_bound) if launch_requested else None
    if not launch_requested and data["api"]:
        integrity["unexpected_api_records"] += len(data["api"])
    cpu_requested = "llama_cpu_requested" in header or "llama_cpu_enabled" in header
    cpu_bound = (header.get("llama_cpu_requested") is True and header.get("llama_cpu_enabled") is True
                 and isinstance(scope, dict) and scope.get("llama_cpu_enabled") is True)
    cpu_ledger = CpuLedger(data["cpu"], footer, mode_bound=cpu_bound) if cpu_requested else None
    if not cpu_requested and data["cpu"]:
        integrity["unexpected_cpu_records"] += len(data["cpu"])
    segments = clock_segments(data["clock"], integrity)
    scope_bound = safe_scope(scope, header, http, before, after)
    scope_begin = scope.get("start_mono_ns") if scope_bound else None
    scope_end = scope.get("end_mono_ns") if scope_bound else None
    trace_complete = (not any(integrity.values()) and all(type(footer.get(name)) is int and footer[name] == 0
                                         for name in ("dropped", "invalid", "flush_errors"))
                      and all(footer.get(name) is False for name in ("error", "truncated", "clock_step"))
                      and type(header.get("cupti_version")) is int and header["cupti_version"] == 26
                      and header.get("clock_step_guard") is True
                      and type(header.get("latency_requested")) is bool and type(header.get("latency_enabled")) is bool
                      and (not header["latency_enabled"] or header["latency_requested"]))
    http_complete = (http["full_attempt_coverage"] and http["arm"]["timing_env_enabled"] is True and len(starts) == 1
                     and log_digest == http["gateway_log_sha256"]
                     and before is not None and cuts["files_sha256"] == http["counter_cuts"]["files_sha256"])
    observed_ordinals = {lane: sorted(row["ordinal"] for row in rows if row["lane"] == lane)
                         for lane in (*LANES, "unscoped")}
    all_peer_ordinals_observed = (all(all(key == index for index, key in enumerate(keys, 1))
                                      for keys in observed_ordinals.values())
                                  and after is not None and all(len(observed_ordinals[lane]) >= after[1][lane] for lane in LANES))
    ledger_bound = http_complete and isinstance(scope, dict) and endpoint_is_trial(case, scope.get("gateway_config_sha256"))
    windows = [http_window(row, segments) for row in rows]
    checks = dict(http_and_endpoint_bound=ledger_bound, owned_scope_clock_identity=scope_bound,
                  activity_integrity=trace_complete, arm_clock_covered=scope_bound and covers(segments, scope_begin, scope_end),
                  all_peer_windows_aligned=all(window is not None for window in windows),
                  all_peer_ordinals_observed=all_peer_ordinals_observed)
    admissible = all(checks.values())
    before_after = before is not None and after is not None and cuts.get("lane_counters_nondecreasing") is True
    target = [idx for idx, row in enumerate(rows) if before_after and row["lane"] in LANES
              and before[1][row["lane"]] < row["ordinal"] <= after[1][row["lane"]]]
    first_bad = min((window.start_low for row, window in zip(rows, windows, strict=True)
                     if row["status"] != "completed" and window is not None and scope_bound and
                     window.end_high >= scope_begin and window.start_low <= scope_end), default=None)
    details = []
    for i in target:
        row, window = rows[i], windows[i]
        sample = dict(lane=row["lane"], ordinal=row["ordinal"], status=row["status"], http_elapsed_ns=row["elapsed_ns"],
                      queue_to_submit_ns=row["queue_to_submit_ns"],
                      http_mono_bounds_ns=asdict(window) if window is not None and admissible else None)
        if not admissible:
            sample["attribution"] = "coverage_unproved"
        elif window.start_low < scope_begin or window.end_high > scope_end:
            sample["attribution"] = "outside_owned_scope"
        else:
            sample.update(attempt_gpu(row, window, (peer for at, peer in enumerate(windows) if i != at), kernels,
                                      first_bad=first_bad, latency=header["latency_enabled"], launch_ledger=launch_ledger))
        if launch_requested:
            sample.setdefault("launch_api", {"status": "http_or_device_window_unproved"})
        if cpu_ledger is not None:
            sample["llama_cpu"] = (cpu_ledger.attempt(window, sample.get("launch_api", {}))
                                   if sample["attribution"] == "isolated_http_window"
                                   else {"status": "http_or_device_window_unproved"})
        details.append(sample)
    accepted = [row for row in details if row["attribution"] == "isolated_http_window"]
    expected = http["expected_actual_attempts"]
    observed = len(details) if expected is None else expected
    overhead = {key: footer[key] for key in ("sampler_cpu_ns", "callback_cpu_ns", "flushes", "flush_errors")
                if integer(footer.get(key))}
    trace_status = {key: footer[key] for key in ("dropped", "invalid", "flush_errors", "error", "truncated", "clock_step")
                    if type(footer.get(key)) in (bool, int)}
    observed_kernels = sum(row["kernels"] for row in accepted)
    coverage = {field: dict(measured=sum(row[field]["n"] for row in accepted), total=observed_kernels)
                for field in ("cuda_queued_to_submitted_ms", "cuda_submitted_to_start_ms")}
    result = dict(schema="routecache.reranker-cupti-alignment.v1", gateway_sha256=GATEWAY_SHA, scope_sha256=sha256(scope_bytes).hexdigest(),
                activity_sha256=trace_digest, activity_bytes=trace_bytes, gateway_log_sha256=log_digest,
                checks=checks, integrity=dict(integrity),
                activity_footer=trace_status, collector_cpu_overhead=overhead,
                latency_enabled=header.get("latency_enabled") if type(header.get("latency_enabled")) is bool else None,
                clock_segments=len(segments), max_anchor_bracket_ns=MAX_ANCHOR_BRACKET_NS,
                max_anchor_gap_ns=MAX_ANCHOR_GAP_NS, unaligned_attempt_rows=sum(window is None for window in windows),
                http_expected=expected, http_timing=dict(http_ms_observed=http["http_ms_observed"],
                                                       native_terminal_status=http["observed_terminal_status"],
                                                       queue_to_submit_ms=http["admission_queue_to_submit_ms_observed"]),
                attribution_counts=dict(Counter(row["attribution"] for row in details)),
                cuda_kernel_union_ms=describe([row["kernel_union_ns"] / 1e6 for row in accepted], observed),
                cuda_kernel_envelope_ms=describe([row["kernel_envelope_ns"] / 1e6 for row in accepted], observed),
                cuda_launch_coverage=coverage, samples=details)
    if cap_declared:
        result["activity_max_bytes"] = cap_bytes
    if launch_ledger is not None:
        launch_samples = [row["launch_api"] for row in details]
        matched = [row for row in launch_samples if row["status"] == "matched"]
        result["cuda_launch_api"] = dict(mode_bound=launch_bound, records=len(data["api"]), invalid_rows=launch_ledger.invalid_rows,
            missing_kernel_link_fields=launch_ledger.invalid_kernel_links, collector_invalid=launch_ledger.collector_invalid,
            status_counts=dict(Counter(row["status"] for row in launch_samples)),
            http_start_to_launch_start_low_ms=describe([row["http_start_to_launch_start_ns"]["low"] / 1e6
                                                        for row in matched], observed),
            http_start_to_launch_start_high_ms=describe([row["http_start_to_launch_start_ns"]["high"] / 1e6
                                                         for row in matched], observed),
            **{field.replace("_ns", "_ms"): describe([row[field] / 1e6 for row in matched], observed)
               for field in ("launch_duration_ns", "launch_start_to_kernel_start_ns", "launch_end_to_kernel_start_ns")})
    if cpu_ledger is not None:
        result["llama_cpu"] = cpu_ledger.summary(details, observed, len(data["cpu"]))
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("case", type=Path)
    parser.add_argument("activity", type=Path)
    parser.add_argument("scope", type=Path)
    args = parser.parse_args()
    print(json.dumps(report(args.case, args.activity, args.scope), indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
