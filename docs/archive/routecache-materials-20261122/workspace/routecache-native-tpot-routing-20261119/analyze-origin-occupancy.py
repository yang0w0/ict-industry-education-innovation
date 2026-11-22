"""Join stored gateway access and AIPerf events for a per-accelerator load audit."""

import argparse
from collections import Counter, defaultdict
from datetime import datetime
from math import ceil
import json
from pathlib import Path

NS_PER_MS = 1_000_000
CACHE_HITS = {"HIT", "L1", "L2", "L3", "MERGED"}


def records(path, *, mixed_log=False):
    with path.open(encoding="utf-8-sig") as stream:
        for line in stream:
            if not line.strip():
                continue
            try:
                yield json.loads(line)
            except ValueError:
                if not mixed_log:
                    raise


def profiled(path):
    return (row for row in records(path)
            if row["metadata"].get("benchmark_phase") == "profiling")


def unique(rows, name):
    indexed = {}
    for key, value in rows:
        if key in indexed:
            raise ValueError(f"duplicate {name}")
        indexed[key] = value
    return indexed


def first_content_elapsed(row):
    if row["status"] != 200 or row["metadata"].get("was_cancelled"):
        return None
    visible = None
    done = False
    for frame in row["responses"]:
        for packet in frame.get("packets", ()):
            value = packet.get("value")
            if value == "[DONE]":
                done = True
                continue
            if visible is not None:
                continue
            try:
                choices = json.loads(value).get("choices", ())
            except (TypeError, ValueError):
                continue
            if any((choice.get("delta") or {}).get("content") for choice in choices):
                visible = frame["perf_ns"] - row["start_perf_ns"]
    return visible if done and visible is not None and visible >= 0 else None


def timestamp_ns(value):
    dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if dt.tzinfo is None:
        raise ValueError("gateway log timestamp lacks an offset")
    epoch = dt - datetime.fromisoformat("1970-01-01T00:00:00+00:00")
    return (epoch.days * 86400 + epoch.seconds) * 1_000_000_000 + epoch.microseconds * 1_000


def quantile(values, percent):
    ordered = sorted(values)
    return ordered[ceil(len(ordered) * percent / 100) - 1] if ordered else None


def summary(values):
    return {"n": len(values), "p50": quantile(values, 50),
            "p95": quantile(values, 95), "p99": quantile(values, 99),
            "max": max(values) if values else None}


def load(gateway_folder):
    processed = unique(((r["metadata"]["x_request_id"], r)
                        for r in profiled(gateway_folder / "aiperf/profile_export.jsonl")),
                       "processed request")
    access = unique(((r["request_id"], r) for r in
                     records(gateway_folder / "gateway.log", mixed_log=True)
                     if r.get("msg") == "request" and r.get("request_id")), "gateway access request")
    all_ttft, origins = {}, {}
    counts = Counter()
    ingress = []
    for raw in profiled(gateway_folder / "aiperf/profile_export_raw.jsonl"):
        m = raw["metadata"]
        sid = m["conversation_id"]
        latency = first_content_elapsed(raw)
        if latency is None or sid in all_ttft:
            raise ValueError("profiling sample has missing or duplicate valid completion")
        all_ttft[sid] = latency
        trace = processed[m["x_request_id"]]["trace_data"]
        headers = {key.lower(): v for key, v in trace["response_headers"].items()}
        if (headers.get("x-cache-layer") in CACHE_HITS or
                headers.get("x-cache-status") in CACHE_HITS or
                headers.get("x-cache-outcome") == "MERGE_WAITER"):
            counts["cached"] += 1
            continue
        counts["origin"] += 1
        log = access.get(headers.get("x-request-id"))
        if not log or not log.get("backend_generation_complete") or log.get("backend_id") != headers.get("x-backend-id"):
            counts["missing_origin_log"] += 1
            continue
        attempts = log.get("gateway_dispatch_attempts_elapsed_ms")
        if not isinstance(attempts, list) or len(attempts) != 1:
            counts["not_single_attempt"] += 1
            continue
        duration = log.get("duration_ms")
        dispatch = log.get("upstream_attempt_dispatch_elapsed_ns")
        first = log.get("upstream_first_visible_ttft_ns")
        if not all(isinstance(n, int) and not isinstance(n, bool) and n >= 0
                   for n in (duration, dispatch, first)) or not first:
            counts["missing_stage"] += 1
            continue
        end = timestamp_ns(log["ts"])
        start = end - duration * NS_PER_MS
        if not start <= start + dispatch < start + dispatch + first < end:
            counts["invalid_order"] += 1
            continue
        ingress.append((start - m["request_start_ns"]) / NS_PER_MS)
        origins[sid] = (log["backend_id"], start + dispatch, start + dispatch + first, end, first)
    return all_ttft, origins, counts, summary(ingress)


def occupancy(origins):
    # Intervals are [dispatch, first visible) and [first visible, completion).
    events = []
    for sid, (backend, dispatch, first, end, elapsed) in origins.items():
        events.extend(((end, 0, backend, sid), (first, 1, backend, sid),
                       (dispatch, 2, backend, sid)))
    state = {row[0]: [0, 0] for row in origins.values()}
    result = {}
    for _, kind, backend, sid in sorted(events):
        own = state[backend]
        if kind == 0:
            own[1] -= 1
        elif kind == 1:
            own[0] -= 1
            own[1] += 1
        else:
            alt = [sum(other) for key, other in state.items() if key != backend]
            result[sid] = (own[0], own[1], min(alt) if alt else None)
            own[0] += 1
        if min(own) < 0:
            raise ValueError("invalid per-card event ordering")
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("gateway", type=Path, help="G window directory")
    parser.add_argument("--direct", type=Path, help="paired D window directory")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    all_ttft, origins, counts, ingress = load(args.gateway)
    before = occupancy(origins)
    if args.direct:
        direct = unique(((row["metadata"]["conversation_id"], first_content_elapsed(row))
                         for row in profiled(args.direct / "aiperf/profile_export_raw.jsonl")),
                        "direct conversation")
        if any(value is None for value in direct.values()):
            raise ValueError("missing successful direct TTFT")
        shared = all_ttft.keys() & direct.keys()
        if not shared:
            raise ValueError("no shared profiling input")
        direct_p99 = quantile([direct[sid] for sid in shared], 99)
        threshold = direct_p99 * 0.70
        threshold_source = "0.70 times paired direct client TTFT P99"
    else:
        shared = all_ttft.keys()
        direct_p99 = None
        threshold = quantile(list(all_ttft.values()), 99)
        threshold_source = "this Gateway window's client TTFT P99"
    cases = shared & origins.keys()
    exceeded = {sid for sid in cases if origins[sid][-1] > threshold}
    extremes = {}
    for cap in (12, 14, 16, 18, 20):
        def observable(sid):
            pending, decode, best_peer = before[sid]
            return pending + decode >= cap and best_peer is not None and best_peer < cap
        extremes[cap] = {"all_shared_origins": sum(observable(sid) for sid in cases),
                         "upstream_alone_above_threshold": sum(observable(sid) for sid in exceeded)}
    by_backend = defaultdict(list)
    for sid in cases:
        by_backend[origins[sid][0]].append(sid)
    result = {
        "clock_basis": "ISO access-log time minus integer handler duration in ms and monotonic dispatch/first offsets",
        "counts": dict(counts) | {"usable_origin": len(origins), "shared": len(shared),
                                 "usable_shared_origin": len(cases)},
        "estimated_handler_start_minus_client_start_ms": ingress,
        "threshold_source": threshold_source,
        "direct_p99_ms": None if direct_p99 is None else direct_p99 / NS_PER_MS,
        "threshold_ms": threshold / NS_PER_MS,
        "upstream_alone_above_threshold": len(exceeded),
        "maximum_above_threshold_for_nearest_rank_p99": len(shared) - ceil(len(shared) * 0.99),
        "original_dispatch_at_cap_with_another_card_below_cap": extremes,
        "cards": {
            backend: {"n": len(sids), "tail": len(exceeded.intersection(sids)),
                      "inflight_at_dispatch": summary([sum(before[sid][:2]) for sid in sids]),
                      "pending_at_dispatch": summary([before[sid][0] for sid in sids])}
            for backend, sids in sorted(by_backend.items())
        },
    }
    with args.output.open("x", encoding="utf-8") as output:
        json.dump(result, output, ensure_ascii=False, indent=2)
        output.write("\n")
    print(json.dumps(result, ensure_ascii=False))


if __name__ == "__main__":
    main()
