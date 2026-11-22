import argparse
from bisect import bisect_right
from collections import Counter, defaultdict
import hashlib
import json
import math
from pathlib import Path
import re


SLOT = re.compile(r"^slot\s+[^:]+: id\s+(\d+) \| task (\d+) \| (.*)$")
QUEUE = re.compile(r"^que\s+[^:]+: (new task|processing task|defer task|task declined), id = (\d+)")
CLOCK_TOLERANCE_NS = 50_000
OLD_SLOT_P99_NS = 586_071_000


def read_trace(path):
    trace = {
        "enqueue": {}, "alloc": {}, "release": {}, "queue_events": defaultdict(Counter),
        "decode": {}, "sync": defaultdict(list), "correlations": {}, "kernels": [],
        "start": [], "finish": [], "dropped": 0, "failures": [],
    }
    with path.open(encoding="ascii") as file:
        for line in file:
            kind, *fields = line.rstrip("\n").split("\t")
            if kind == "L":
                stamp = int(fields[0])
                message = fields[1]
                if slot := SLOT.match(message):
                    slot_id, task = map(int, slot.groups()[:2])
                    event = "alloc" if slot[3].startswith("processing task") else "release"
                    add_unique(trace[event], task, (stamp, slot_id), event)
                elif queue := QUEUE.match(message):
                    event, task = queue[1], int(queue[2])
                    if event == "new task":
                        add_unique(trace["enqueue"], task, stamp, event)
                    else:
                        trace["queue_events"][task][event] += 1
            elif kind == "D":
                key, start, end, tokens = map(int, fields[:4])
                result, thread, unknown = map(int, fields[5:])
                add_unique(trace["decode"], key, (start, end, tokens, int(fields[4], 16), result, thread, unknown), kind)
            elif kind == "S":
                key, start, end, thread = map(int, fields)
                trace["sync"][key].append((start, end, thread))
            elif kind == "C":
                correlation, batch = map(int, fields)
                previous = trace["correlations"].setdefault(correlation, batch)
                if previous != batch:
                    trace["correlations"][correlation] = 0
            elif kind == "K":
                trace["kernels"].append(tuple(map(int, fields)))
            elif kind == "I":
                trace["start"].append(fields)
            elif kind == "F":
                trace["finish"].append(tuple(map(int, fields)))
            elif kind == "Z":
                trace["dropped"] += int(fields[0])
            elif kind == "X":
                trace["failures"].append(fields)
            else:
                raise ValueError(f"unknown trace row type {kind!r}")
    return trace


def add_unique(mapping, key, value, kind):
    if key in mapping:
        raise ValueError(f"duplicate {kind} for {key}")
    mapping[key] = value


def merged(intervals):
    result = []
    for start, end in sorted(intervals):
        if end <= start:
            continue
        if result and start <= result[-1][1]:
            result[-1] = (result[-1][0], max(end, result[-1][1]))
        else:
            result.append((start, end))
    return result


def length(intervals):
    return sum(end - start for start, end in intervals)


class IntervalUnion:
    def __init__(self, intervals):
        self.intervals = merged(intervals)
        self.starts = [start for start, _ in self.intervals]
        self.prefix = [0]
        for start, end in self.intervals:
            self.prefix.append(self.prefix[-1] + end - start)

    def elapsed(self, t):
        i = bisect_right(self.starts, t) - 1
        if i < 0:
            return 0
        start, end = self.intervals[i]
        return self.prefix[i] + min(t, end) - start

    def between(self, start, end):
        return self.elapsed(end) - self.elapsed(start)


def summarize(trace, start_ns, end_ns, *, final, allow_missing_enqueue=False):
    if len(trace["start"]) != 1 or trace["start"][0][-1] != "CLOCK_MONOTONIC":
        raise ValueError("missing a single monotonic CUPTI initialization")
    if trace["failures"] or trace["dropped"]:
        raise ValueError(f"CUPTI errors or drops: {trace['failures']}; {trace['dropped']}")
    if final and (len(trace["finish"]) != 1 or trace["finish"][0][1] != len(trace["decode"])):
        raise ValueError("trace lacks a complete exit flush")

    slots = defaultdict(list)
    for task, (start, slot) in trace["alloc"].items():
        released, released_slot = trace["release"].get(task, (end_ns, slot))
        if released < start or slot != released_slot:
            raise ValueError(f"invalid slot lifetime for task {task}")
        slots[slot].append((start, released, task))
    for slot, lifetimes in slots.items():
        lifetimes.sort()
        if any(a[1] > b[0] for a, b in zip(lifetimes, lifetimes[1:])):
            raise ValueError(f"overlapping tasks in slot {slot}")
    starts = {slot: [item[0] for item in values] for slot, values in slots.items()}

    kernel_by_batch = defaultdict(list)
    orphan_kernels = []
    all_kernels = []
    kernel_counts = Counter()
    device_ids = set()
    for correlation, start, end, device, _, _, graph in trace["kernels"]:
        inside = end >= start_ns and start <= end_ns
        batch = trace["correlations"].get(correlation)
        if inside:
            kernel_counts["records"] += 1
            kernel_counts["graph_records"] += bool(graph)
            device_ids.add(device)
        if not 0 < start < end:
            if inside:
                kernel_counts["invalid_timestamps"] += 1
            if batch:
                kernel_counts[f"invalid_batch_{batch}"] += 1
            continue
        all_kernels.append((start, end))
        if batch in trace["decode"]:
            kernel_by_batch[batch].append((start, end))
            if inside:
                kernel_counts["exact_external_correlation"] += 1
        else:
            orphan_kernels.append((start, end))
            if inside:
                kernel_counts["unmatched"] += 1
    gpu_union = IntervalUnion(all_kernels)
    orphan_union = IntervalUnion(orphan_kernels)

    batch_by_task = defaultdict(list)
    batch_scope = {}
    batch_problems = {}
    batch_counts = Counter()
    for batch, (start, end, _, mask, result, thread, unknown) in trace["decode"].items():
        inside = start_ns <= start < end_ns
        batch_counts["decodes"] += inside
        anomalies = []
        if unknown or result or not mask:
            anomalies.append("invalid_decode_membership_or_return")
        syncs = sorted(s for s in trace["sync"][batch] if s[0] >= end and s[2] == thread)
        if not syncs:
            anomalies.append("missing_sync")
        stop = syncs[0][1] if syncs else end
        batch_scope[batch] = (start, stop)
        kernels = kernel_by_batch[batch]
        if not kernels or kernel_counts[f"invalid_batch_{batch}"]:
            anomalies.append("missing_or_invalid_cupti_kernel")
        elif min(k[0] for k in kernels) < start - CLOCK_TOLERANCE_NS or max(k[1] for k in kernels) > stop + CLOCK_TOLERANCE_NS:
            anomalies.append("kernel_outside_decode_and_sync")
        if inside and orphan_union.between(start, stop):
            anomalies.append("overlap_with_uncorrelated_kernel")
        for slot in range(mask.bit_length()):
            if not mask & (1 << slot):
                continue
            pos = bisect_right(starts.get(slot, ()), start) - 1
            if pos < 0 or start >= slots[slot][pos][1]:
                anomalies.append("sequence_has_no_active_task")
                continue
            task = slots[slot][pos][2]
            batch_by_task[task].append(batch)
        if anomalies:
            batch_problems[batch] = sorted(set(anomalies))
            if inside:
                batch_counts.update(set(anomalies))
        elif inside:
            batch_counts["complete"] += 1

    failures = Counter()
    rows = []
    launched = {task: data for task, data in trace["alloc"].items() if start_ns <= data[0] < end_ns}
    for task, (alloc, slot) in launched.items():
        release_row = trace["release"].get(task)
        enqueue = trace["enqueue"].get(task)
        batches = sorted(batch_by_task[task], key=lambda batch: batch_scope[batch])
        row = {"task": task, "slot": slot, "enqueue_ns": enqueue, "allocated_ns": alloc,
               "release_ns": release_row[0] if release_row else None, "decode_ids": batches}
        error = set()
        if (enqueue is None and not allow_missing_enqueue) or (enqueue is not None and enqueue > alloc):
            error.add("missing_or_invalid_enqueue")
        if release_row is None:
            error.add("missing_release")
        if not batches:
            error.add("missing_participating_decode")
        for batch in batches:
            error.update(batch_problems.get(batch, ()))
        if release_row:
            row["residence_ns"] = release_row[0] - alloc
        if error:
            failures.update(error)
            row["missing"] = sorted(error)
            rows.append(row)
            continue
        release = release_row[0]
        host = merged(batch_scope[batch] for batch in batches)
        kernel = merged(k for batch in batches for k in kernel_by_batch[batch])
        if host[0][0] < alloc or host[-1][1] > release or kernel[0][0] < alloc or kernel[-1][1] > release:
            failures["batch_outside_slot_lifetime"] += 1
            row["missing"] = ["batch_outside_slot_lifetime"]
            rows.append(row)
            continue
        # A small CUPTI clock interpolation offset is quantified separately.
        host_union = IntervalUnion(host)
        kernel_outside_host = sum((end - start) - host_union.between(start, end) for start, end in kernel)
        if kernel_outside_host > CLOCK_TOLERANCE_NS or length(kernel) > length(host):
            failures["kernel_host_clock_alignment"] += 1
            row["missing"] = ["kernel_host_clock_alignment"]
            rows.append(row)
            continue
        before = host[0][0] - alloc
        between = host[-1][1] - host[0][0] - length(host)
        after = release - host[-1][1]
        remaining = length(host) - length(kernel)
        queue = alloc - enqueue if enqueue is not None else None
        row.update({
            "enqueue_to_slot_ns": queue,
            "slot_to_first_decode_ns": before,
            "inter_decode_gap_ns": between,
            "last_sync_to_release_ns": after,
            "slot_schedule_wait_ns": before + between + after,
            "batch_non_kernel_ns": remaining,
            "participating_kernel_union_ns": length(kernel),
            "pre_decode_other_kernel_union_ns": gpu_union.between(alloc, host[0][0]),
            "kernel_outside_host_ns": kernel_outside_host,
            "first_decode_ns": host[0][0], "last_sync_ns": host[-1][1],
            "first_kernel_ns": kernel[0][0], "last_kernel_ns": kernel[-1][1],
            "kernel_records": sum(len(kernel_by_batch[batch]) for batch in batches),
            "queue_attempts": trace["queue_events"][task]["processing task"] if enqueue is not None else None,
            "capacity_defers": trace["queue_events"][task]["defer task"] if enqueue is not None else None,
            "yield_declines": trace["queue_events"][task]["task declined"] if enqueue is not None else None,
            "closure_basis": "enqueue" if enqueue is not None else "slot",
            "closure_ns": release - alloc - before - between - after - remaining - length(kernel),
        })
        rows.append(row)

    rows.sort(key=lambda row: row.get("residence_ns", -1), reverse=True)
    completed = [row for row in rows if "missing" not in row]
    cut_kernels = {k: v for k, v in kernel_counts.items() if not k.startswith("invalid_batch_")}
    tails = max(1, math.ceil(len(rows) / 100))
    slow = rows[:tails]
    closed_slow = [row for row in slow if "missing" not in row]
    coverage = {
        "clock": "CLOCK_MONOTONIC", "cupti": trace["start"][0][1], "cut_ns": [start_ns, end_ns],
        "launches": len(rows), "closed": len(completed), "slowest_1pct": len(slow),
        "closed_slowest_1pct": len(closed_slow), "candidate_failures": dict(failures),
        "candidates_with_closed_enqueue": sum(row["enqueue_ns"] is not None for row in completed),
        "missing_enqueue_allowed": allow_missing_enqueue,
        "decode_coverage": dict(batch_counts), "kernel_coverage": cut_kernels,
        "cupti_dropped_records": trace["dropped"], "cupti_visible_device_ids": sorted(device_ids),
        "flushed_at_exit": bool(trace["finish"]),
        "p99_residence": percentile_row([row for row in rows if "residence_ns" in row], .99),
        "n_reaching_original_586_071_ms": sum(row.get("residence_ns", -1) >= OLD_SLOT_P99_NS for row in rows),
        "phase_stats_all_closed": phase_stats(completed), "phase_stats_slowest_1pct_closed": phase_stats(closed_slow),
        "slow_slot_ge_32": sum(row["slot"] >= 32 for row in slow),
        "max_abs_closure_ns": max((abs(row["closure_ns"]) for row in completed), default=None),
    }
    return coverage, rows, slow


def percentile_row(ranked_descending, p):
    return ranked_descending[len(ranked_descending) - math.ceil(p * len(ranked_descending))] if ranked_descending else None


def phase_stats(rows):
    if not rows:
        return {}
    fields = ("enqueue_to_slot_ns", "residence_ns", "slot_to_first_decode_ns", "slot_schedule_wait_ns",
              "batch_non_kernel_ns", "participating_kernel_union_ns", "pre_decode_other_kernel_union_ns",
              "last_sync_to_release_ns")
    output = {}
    for field in fields:
        values = sorted(row[field] for row in rows if row[field] is not None)
        if not values:
            continue
        output[field] = {f"p{100 * p:.0f}_ms": round(values[math.ceil(len(values) * p) - 1] / 1e6, 6)
                         for p in (.5, .95, .99)}
    for field in ("slot_schedule_wait_ns", "participating_kernel_union_ns", "slot_to_first_decode_ns"):
        values = sorted(row[field] / row["residence_ns"] for row in rows)
        output[field]["median_residence_share_percent"] = round(100 * values[math.ceil(len(values) / 2) - 1], 5)
    return output


def verify_smoke(path, expected, *, allow_missing_enqueue=False):
    trace = read_trace(path)
    starts = trace["alloc"].values()
    if not starts:
        raise ValueError("probe produced no slot events")
    start = min(alloc for alloc, _ in starts)
    end = max(released for released, _ in trace["release"].values()) + 1
    result, _, _ = summarize(trace, start, end, final=False, allow_missing_enqueue=allow_missing_enqueue)
    if result["launches"] != expected or result["closed"] != expected or result["max_abs_closure_ns"] != 0:
        raise ValueError(f"trace smoke did not close every candidate: {result}")
    return result


def write_json(path, value):
    path.write_text(json.dumps(value, ensure_ascii=True, indent=2, sort_keys=True) + "\n", encoding="ascii")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("window", type=Path, help="benchmark's G directory")
    parser.add_argument("output", type=Path)
    parser.add_argument("--allow-missing-enqueue", action="store_true")
    args = parser.parse_args()
    window, output = args.window, args.output
    cut = [json.loads((window / side / "trace-clock.json").read_text())["monotonic_ns"] for side in ("before", "after")]
    trace_path = window / "trace.tsv"
    coverage, rows, slow = summarize(read_trace(trace_path), *cut, final=True,
                                     allow_missing_enqueue=args.allow_missing_enqueue)
    with trace_path.open("rb") as raw:
        coverage["raw_trace_sha256"] = hashlib.file_digest(raw, "sha256").hexdigest()
    write_json(output / "coverage.json", coverage)
    for name, items in (("slow-candidates.jsonl", slow), ("all-candidates.jsonl", rows)):
        with (output / name).open("w", encoding="ascii") as file:
            for row in items:
                file.write(json.dumps(row, sort_keys=True, separators=(",", ":")) + "\n")
    print(json.dumps({k: v for k, v in coverage.items() if k not in {"phase_stats_all_closed", "phase_stats_slowest_1pct_closed"}}, sort_keys=True))
    if not coverage["launches"] or coverage["closed_slowest_1pct"] != coverage["slowest_1pct"] or coverage["max_abs_closure_ns"] != 0:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
