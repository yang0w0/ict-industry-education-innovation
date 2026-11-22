import argparse
from collections import Counter
import json
from pathlib import Path

from analyze_trace import OLD_SLOT_P99_NS, QUEUE, SLOT


def load(path):
    return json.loads(path.read_text(encoding="utf-8"))


def event_counts(trace_path, lo, hi):
    queues, tasks, allocation, release = Counter(), {}, {}, {}
    with trace_path.open(encoding="ascii") as lines:
        for line in lines:
            if not line.startswith("L\t"):
                continue
            _, stamp, message = line.rstrip("\n").split("\t", 2)
            stamp = int(stamp)
            if slot := SLOT.match(message):
                target = allocation if slot[3].startswith("processing task") else release
                target[int(slot[2])] = stamp
            elif lo <= stamp < hi and (queue := QUEUE.match(message)):
                queues[queue[1]] += 1
                tasks.setdefault(queue[1], set()).add(int(queue[2]))
    events = Counter()
    for task, start in allocation.items():
        begin, end = max(start, lo), min(release.get(task, hi), hi)
        if begin < end:
            events[begin] += 1
            events[end] -= 1
    peak, active, last, full, busy = 0, 0, lo, 0, 0
    for stamp, delta in sorted(events.items()):
        if stamp > last:
            peak = max(peak, active)
            full += (stamp - last) if active == 64 else 0
            busy += (stamp - last) if active else 0
        last = stamp
        active += delta
    return {"events": dict(queues), "unique_tasks": {key: len(values) for key, values in tasks.items()}}, {
        "peak": peak, "full_ns": full, "busy_ns": busy,
        "full_fraction_of_busy": full / busy if busy else None,
    }


def summarize(root):
    import compare_gateway as compare

    window = root / "s64/G"
    coverage = load(root / "coverage.json")
    brief = load(root / "gateway-brief.json")
    flags = load(root / "measurement.json")["instrumentation"]
    records = compare.req.rows(root / "s64/requests-analysis.jsonl")
    rpc = compare.gateway_timing(window, list(records))["rpc"]["lookup"]
    queue, occupancy = event_counts(window / "trace.tsv", *coverage["cut_ns"])
    rows = [row for row in compare.req.rows(root / "all-candidates.jsonl") if "missing" not in row]
    work = {}
    for direction, predicate in (("below", lambda x: x < OLD_SLOT_P99_NS), ("at_or_above", lambda x: x >= OLD_SLOT_P99_NS)):
        matches = sorted((row for row in rows if predicate(row["residence_ns"])),
                         key=lambda row: abs(row["residence_ns"] - OLD_SLOT_P99_NS))
        near = [row for row in matches if 10 * abs(row["residence_ns"] - OLD_SLOT_P99_NS) <= OLD_SLOT_P99_NS]
        work[direction] = {"within_10pct": len(near), "samples": (near or matches)[:3]}
    return {
        "trial": root.name, "gateway": brief, "instrumentation": flags,
        "bge_lookup_rpc_ms": rpc["completed_elapsed_ms"],
        "slot_occupancy": occupancy, "queue_events_in_cut": queue if flags["logger_verbosity"] >= 5 else None,
        "near_old_slot_586_071_ms": work, "coverage": coverage,
    }


def main():
    cli = argparse.ArgumentParser()
    cli.add_argument("root", type=Path)
    cli.add_argument("output", type=Path)
    args = cli.parse_args()
    result = summarize(args.root.resolve())
    args.output.write_text(json.dumps(result, sort_keys=True, indent=2) + "\n", encoding="ascii")


if __name__ == "__main__":
    main()
