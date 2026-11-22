"""Estimate when a true upstream slot first became available to waiting requests."""
from argparse import ArgumentParser
from bisect import bisect_left, bisect_right
from collections import Counter, defaultdict
import json
from pathlib import Path

from analyze_origin_occupancy import load, profiled, records, summary, unique


MILLISECOND = 1_000_000
MIN_SLOT_NS = 3 * MILLISECOND


def limits(routing, endpoint):
    budget = dict(routing["admission"]["default"])
    budget.update(routing["admission"].get("overrides", {}).get(endpoint, {}))
    return budget.get("max_inflight_requests", routing["max_concurrency_per_instance"]), budget["max_waiting_requests"]


def open_periods(origins, routing):
    changes = defaultdict(Counter)
    state = {}
    ceilings = {}
    for endpoint, dispatch, first, end, _ in origins.values():
        changes[dispatch][endpoint, "pending"] += 1
        changes[first][endpoint, "pending"] -= 1
        changes[first][endpoint, "decode"] += 1
        changes[end][endpoint, "decode"] -= 1
        state[endpoint] = Counter()
        ceilings[endpoint] = limits(routing, endpoint)
    periods = []
    begin = None
    for instant, delta in sorted(changes.items()):
        for (endpoint, stage), value in delta.items():
            state[endpoint][stage] += value
        available = any(s["pending"] + s["decode"] < ceilings[endpoint][0]
                        and s["pending"] < ceilings[endpoint][1] for endpoint, s in state.items())
        if available and begin is None:
            begin = instant
        elif not available and begin is not None:
            if instant - begin >= MIN_SLOT_NS:
                periods.append((begin, instant))
            begin = None
    if begin is not None:
        periods.append((begin, 10**30))
    return periods


def analyze(folder, direct_ids, routing, target):
    ttft, origins, counts, _ = load(folder)
    if counts["origin"] != len(origins):
        raise ValueError("unmatched physical origin intervals")
    by_request = unique(((row["request_id"], row) for row in records(folder/"gateway.log", mixed_log=True)
                         if row.get("msg") == "request" and row.get("request_id")), "gateway request")
    histories = {}
    for row in profiled(folder/"aiperf/profile_export.jsonl"):
        sid = row["metadata"]["conversation_id"]
        if sid not in origins:
            continue
        headers = {key.lower(): value for key, value in row["trace_data"]["response_headers"].items()}
        histories[sid] = by_request[headers["x-request-id"]]
    if set(histories) != set(origins):
        raise ValueError("failed to match exact origin access records")
    periods = open_periods(origins, routing)
    ends = [end for _, end in periods]
    immediate = sorted(row[1] for sid, row in origins.items() if not histories[sid].get("queue_reentries"))
    samples = []
    for sid, (_, dispatch, _, _, _) in origins.items():
        log = histories[sid]
        if sid not in direct_ids or ttft[sid] <= target:
            continue
        wait = log.get("queue_wait_ms", 0)
        if not log.get("queue_reentries") or wait < 2:
            continue
        # Reconstructed handler start is rounded; keep an error buffer at both queue timestamps.
        enqueue = dispatch - (wait - 2) * MILLISECOND
        found = None
        for start, end in periods[bisect_right(ends, enqueue):]:
            start = max(start, enqueue)
            if start + MIN_SLOT_NS > dispatch - 2*MILLISECOND:
                break
            if end - start >= MIN_SLOT_NS:
                found = start
                break
        possible = 0 if found is None else (dispatch - found) / MILLISECOND
        bypasses = bisect_left(immediate, dispatch) - bisect_right(immediate, enqueue)
        samples.append((wait, possible, bypasses, (ttft[sid]-target)/MILLISECOND))
    return {
        "queued_tail_samples": len(samples),
        "queue_time_ms": summary([row[0] for row in samples]),
        "reserved_opportunity_ms_upper_bound": summary([row[1] for row in samples]),
        "other_unqueued_origin_dispatches_while_this_request_waited": summary([row[2] for row in samples]),
        "upper_bound_enough_to_cross_gate": sum(row[1] >= row[3] for row in samples),
        "eligible_at_least_10ms_before_dispatch": sum(row[1] >= 10 for row in samples),
        "eligible_at_least_25ms_before_dispatch": sum(row[1] >= 25 for row in samples),
        "eligible_at_least_50ms_before_dispatch": sum(row[1] >= 50 for row in samples),
        "first_slot_assessment": "estimated from visible/profiling-origin intervals; reservations, other waiting work, and transport timing may shrink the opportunity",
    }


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("receipt", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    receipt = json.loads(args.receipt.read_bytes())
    direct_ids = {row["metadata"]["conversation_id"] for row in
                  profiled(args.root/"D/aiperf/profile_export_raw.jsonl")}
    stats = {}
    for arm, settings in receipt["configurations"].items():
        p = args.root.parent/(args.root.name+"-"+arm)/"ub256/G"
        stats[arm] = analyze(p, direct_ids, settings["effective_routing"],
                             receipt["arms"][arm]["against_D"]["ttft_target_ms"] * MILLISECOND)
    with args.output.open("x", encoding="utf-8") as handle:
        json.dump(stats, handle, indent=2)
        handle.write("\n")
    print(json.dumps(stats))


if __name__ == "__main__":
    main()
