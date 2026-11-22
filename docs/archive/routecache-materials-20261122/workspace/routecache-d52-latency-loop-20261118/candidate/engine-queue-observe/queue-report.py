"""Join one observed EngineCore queue lease to its existing private H/Q slice."""

import argparse
from collections import Counter, defaultdict
import gzip
import json
from pathlib import Path
import re


PORTS = (19011, 19012, 19013, 19014)
CORE_EVENTS = ("intake_put", "intake_get", "head_submit", "head_result", "capture_limit")
HQ_EVENTS = ("engine_handoff", "enqueue")
HASH = re.compile(r"[0-9a-f]{64}").fullmatch
LEASE = re.compile(r"[0-9a-f]{32}").fullmatch


def positive(value):
    return type(value) is int and value > 0


def private_id(value):
    return type(value) is str and HASH(value) is not None


def kernel_clock(row):
    key = row.get("boot"), row.get("time_ns_id")
    if (row.get("process") == "engine" and row.get("aiperf_mono_confirmed") is True
            and all(private_id(value) for value in key)):
        return key
    return None


def index_rows(rows, types, start_ns, end_ns, integrity, *, lease=None):
    clocks, events = defaultdict(set), defaultdict(list)
    for row in rows:
        kind = row.get("event")
        if kind not in (*types, "anchor"):
            continue
        if lease is not None and row.get("lease") != lease:
            integrity["other_lease_rows"] += 1
            continue
        lane = row.get("port"), row.get("pid")
        if lane[0] not in PORTS or not positive(lane[1]):
            integrity["invalid_process_rows"] += 1
            continue
        if kind == "anchor":
            clocks[lane].add(kernel_clock(row))
        elif positive(row.get("at")) and start_ns <= row["at"] <= end_ns:
            events[kind].append(row)
        else:
            integrity["out_of_window_" + kind] += 1
    stable = {lane: next(iter(values)) for lane, values in clocks.items() if len(values) == 1 and None not in values}
    integrity["invalid_or_conflicting_anchors"] += len(clocks) - len(stable)
    return events, stable


def by_request(rows, clocks, integrity, *, include_pid):
    index = defaultdict(list)
    for row in rows:
        lane = row["port"], row["pid"]
        if (lane not in clocks or not private_id(row.get("internal")) or
                (row["event"] == "engine_handoff" and not private_id(row.get("external")))):
            integrity["unbound_" + row["event"]] += 1
            continue
        key = (*lane, row["internal"]) if include_pid else (lane[0], row["internal"])
        index[key].append(row)
    return index


def heads(submits, results, clocks, start_ns, integrity):
    pairs = defaultdict(list)
    skipped = set()
    for rows, kind in ((submits, "submit"), (results, "result")):
        for row in rows:
            lane = row["port"], row["pid"]
            if lane not in clocks or not positive(row.get("head")):
                integrity["unbound_head_" + kind] += 1
                continue
            if kind == "submit" and row.get("submitted") is False:
                integrity["no_next_submission_rows"] += 1
                skipped.add((*lane, row["head"]))
                continue
            pairs[(*lane, row["head"])].append((kind, row))
    matches = defaultdict(list)
    for key, rows in pairs.items():
        submit = [row for kind, row in rows if kind == "submit"]
        result = [row for kind, row in rows if kind == "result"]
        if not submit and len(result) == 1 and key in skipped:
            continue
        if len(submit) != 1 or len(result) != 1:
            integrity["missing_or_duplicate_head_edge"] += 1
            continue
        submit, result = submit[0], result[0]
        probe, result_begin = submit.get("probe_at"), result.get("begin_at")
        if (not positive(probe) or not positive(result_begin) or
                not start_ns <= probe <= submit["at"] <= result_begin <= result["at"] or
                submit.get("submitted") is not True or type(submit.get("pending_first")) is not bool or
                type(result.get("returned")) is not bool or
                any(key not in submit or type(submit[key]) not in (bool, type(None)) for key in ("future_done", "copy_ready"))):
            integrity["invalid_head_order_or_state"] += 1
            continue
        matches[key[:2]].append((key[2], submit, result))
    return matches


def describe(values):
    ordered = sorted(values)
    if not ordered:
        return dict(n=0, p99=None, max=None)
    index, remainder = divmod((len(ordered) - 1) * 99, 100)
    next_value = ordered[min(index + 1, len(ordered) - 1)]
    p99 = (ordered[index] * (100 - remainder) + next_value * remainder) / 100_000_000
    return dict(n=len(ordered), p99=p99, max=ordered[-1] / 1_000_000)


def summarize(core_rows, hq_rows, *, lease, start_ns, end_ns):
    if not LEASE(lease) or not positive(start_ns) or not positive(end_ns) or start_ns >= end_ns:
        raise ValueError("Expected one 32-hex lease and increasing monotonic bounds")
    integrity = Counter()
    core, core_clock = index_rows(core_rows, CORE_EVENTS, start_ns, end_ns, integrity, lease=lease)
    hq, hq_clock = index_rows(hq_rows, HQ_EVENTS, start_ns, end_ns, integrity)
    # The archive may repeat a retained start anchor outside the current lease.
    # All participating processes still need one common boot and monotonic time namespace.
    common_clock = set(core_clock.values()) | set(hq_clock.values())
    if len(common_clock) != 1:
        integrity["common_clock_unavailable"] += 1
        core_clock, hq_clock = {}, {}
    handoffs = by_request(hq["engine_handoff"], hq_clock, integrity, include_pid=False)
    enqueues = by_request(hq["enqueue"], hq_clock, integrity, include_pid=False)
    external_counts = Counter(row["external"] for rows in handoffs.values() for row in rows)
    puts = by_request(core["intake_put"], core_clock, integrity, include_pid=True)
    gets = by_request(core["intake_get"], core_clock, integrity, include_pid=True)
    batches = heads(core["head_submit"], core["head_result"], core_clock, start_ns, integrity)
    stages = defaultdict(list)
    paths, witnesses = Counter(), Counter()
    ready_heads = set()
    request_heads = 0
    for (port, internal), hs in handoffs.items():
        qs = enqueues[port, internal]
        if len(hs) != 1 or len(qs) != 1:
            paths["missing_or_duplicate_handoff_enqueue"] += 1
            continue
        if external_counts[hs[0]["external"]] != 1:
            paths["ambiguous_external_handoff"] += 1
            continue
        h, q = hs[0]["at"], qs[0]["at"]
        if h > q:
            paths["invalid_handoff_enqueue_order"] += 1
            continue
        stages["handoff_to_enqueue"].append(q - h)
        lane = port, qs[0]["pid"]
        key = (*lane, internal)
        if lane not in core_clock or len(puts[key]) != 1 or len(gets[key]) != 1:
            paths["missing_or_duplicate_intake_edge"] += 1
            continue
        put, get = puts[key][0], gets[key][0]["at"]
        recv, put_begin, put_return = put.get("recv_at"), put.get("put_begin_at"), put["at"]
        if (not positive(recv) or not positive(put_begin)
                or not h <= recv <= put_begin <= put_return or not put_begin <= get <= q):
            paths["invalid_intake_order"] += 1
            continue
        stages["handoff_to_recv"].append(recv - h)
        stages["recv_to_put_begin"].append(put_begin - recv)
        stages["put_call"].append(put_return - put_begin)
        stages["get_to_enqueue"].append(q - get)
        if get < put_return:
            paths["get_inside_put_bracket"] += 1
            continue
        paths["ordered_intake"] += 1
        stages["put_return_to_get"].append(get - put_return)
        seen = set()
        for head, submit, result in batches[lane]:
            if not put_return <= submit["probe_at"] <= result["at"] <= get:
                continue
            if result["returned"] is not True:
                seen.add("head_result_failed_or_canceled")
            elif submit["pending_first"] is not True:
                seen.add("no_pending_first_token")
            elif submit["copy_ready"] is True:
                seen.add("copy_ready_before_next_submit")
                ready_heads.add((*lane, head))
            elif submit["future_done"] is True:
                seen.add("future_done_without_copy_witness")
            elif submit["copy_ready"] is False:
                seen.add("copy_not_ready_at_probe")
            else:
                seen.add("readiness_unknown")
        if "copy_ready_before_next_submit" in seen and q - h > 50_000_000:
            witnesses["copy_ready_requests_over_50ms"] += 1
        request_heads += bool(seen)
        witnesses.update(seen or {"no_ordered_head_pair"})
    stages["next_submit_to_head_result_enter"] = [result["begin_at"] - submit["at"] for items in batches.values()
                                                  for _, submit, result in items]
    stages["head_result_call"] = [result["at"] - result["begin_at"] for items in batches.values()
                                  for _, _, result in items]
    phases = ("handoff_to_enqueue", "handoff_to_recv", "recv_to_put_begin", "put_call", "put_return_to_get",
              "get_to_enqueue", "next_submit_to_head_result_enter", "head_result_call")
    limits = core["capture_limit"]
    coverage = "incomplete" if limits else ("observed" if any(core.values()) else "not_observed")
    return dict(schema="routecache.engine-queue-observation.v1", lease=lease, start_ns=start_ns, end_ns=end_ns,
                core_capture_coverage=coverage, capture_limit_rows=len(limits),
                observed_handoff_rows=len(hq["engine_handoff"]), anchored_handoff_requests=len(handoffs),
                handoff_enqueue_pairs=len(stages["handoff_to_enqueue"]),
                handoff_enqueue_above_50ms=sum(value > 50_000_000 for value in stages["handoff_to_enqueue"]),
                enqueues_without_anchored_handoff=len(enqueues.keys() - handoffs.keys()), paths=dict(paths),
                distinct_requests_with_ordered_head=request_heads, distinct_copy_ready_heads=len(ready_heads),
                request_witness_counts=dict(witnesses), integrity=dict(integrity),
                stages_ms={phase: describe(stages[phase]) for phase in phases})


def read_rows(path):
    opener = gzip.open if path.suffix == ".gz" else open
    with opener(path, "rb") as handle:
        rows, problems = [], Counter()
        for line in handle:
            if not line.endswith(b"\n"):
                problems["truncated_lines"] += 1
                continue
            try:
                row = json.loads(line)
            except (UnicodeDecodeError, ValueError):
                problems["invalid_lines"] += 1
                continue
            if not isinstance(row, dict):
                problems["invalid_lines"] += 1
                continue
            rows.append(row)
    return rows, dict(problems)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("core_jsonl", type=Path, nargs="*", help="Core files for this lease. Omit in the off arm.")
    parser.add_argument("handoff_jsonl", type=Path)
    parser.add_argument("--lease", required=True)
    parser.add_argument("--start-ns", type=int, required=True)
    parser.add_argument("--end-ns", type=int, required=True)
    args = parser.parse_args()
    core, core_input = [], Counter()
    for path in args.core_jsonl:
        rows, problems = read_rows(path)
        core.extend(rows)
        core_input.update(problems)
    hq, hq_input = read_rows(args.handoff_jsonl)
    report = summarize(core, hq, lease=args.lease, start_ns=args.start_ns, end_ns=args.end_ns)
    report["input_integrity"] = dict(core=dict(core_input), handoff=hq_input)
    report["input_core_files"] = len(args.core_jsonl)
    if core_input or hq_input:
        report["core_capture_coverage"] = "incomplete"
    print(json.dumps(report, indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
