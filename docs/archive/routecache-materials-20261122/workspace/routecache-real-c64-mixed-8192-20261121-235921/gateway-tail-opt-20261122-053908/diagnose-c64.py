"""Join AIPerf timing, verified answers, and gateway work by request ID."""
import csv
import json
import math
import sys
from collections import Counter, defaultdict
from pathlib import Path


def stats(values):
    xs = sorted(values)
    if not xs:
        return {"n": 0}

    def percentile(p):
        i = (len(xs) - 1) * p
        lo, hi = math.floor(i), math.ceil(i)
        return round(xs[lo] + (xs[hi] - xs[lo]) * (i - lo), 3)

    return {"n": len(xs), "avg": round(sum(xs) / len(xs), 3),
            "p50": percentile(.5), "p95": percentile(.95), "p98": percentile(.98),
            "p99": percentile(.99), "max": round(xs[-1], 3)}


def analyze(root):
    gateway = root / "gateway"
    rows = {}
    with (gateway / "requests-verified.csv").open(encoding="utf-8", newline="") as file:
        for row in csv.DictReader(file):
            rows[row["request_id"]] = row
    timed = {}
    with (gateway / "aiperf/profile_export.jsonl").open(encoding="utf-8") as file:
        for line in file:
            row = json.loads(line)
            meta = row["metadata"]
            request = rows.get(meta["x_request_id"])
            ms = row.get("metrics", {}).get("time_to_first_token", {}).get("value")
            if not request or ms is None:
                continue
            start = meta["request_start_ns"]
            layer = request["cache_layer"] or "origin"
            timed[request["server_request_id"]] = (start, ms, request["kind"], layer, request["semantic_reason"])
    if len(timed) != len(rows):
        raise ValueError(f"matched timing records: {len(timed)}; verified rows: {len(rows)}")
    t0 = min(v[0] for v in timed.values())
    warm_ids = {r["gateway_request_id"] for r in json.loads((gateway / "warmup.json").read_text(encoding="utf-8"))}
    top = set(sorted(timed, key=lambda k: timed[k][1], reverse=True)[:math.ceil(.01 * len(timed))])
    windows = defaultdict(list)
    for request_id, record in timed.items():
        dt = (record[0] - t0) / 1e9
        window = "0-10s" if dt < 10 else "10-40s" if dt < 40 else "40s-end"
        windows[window].append((request_id, record))
    observed = {}
    warm = Counter()
    dispatches = defaultdict(list)
    with (gateway / "gateway.log").open(encoding="utf-8", errors="replace") as file:
        for line in file:
            if not line.startswith("{"):
                continue
            row = json.loads(line)
            rid = row.get("request_id")
            if "cache_outcome" not in row:
                continue
            if rid in warm_ids:
                warm[row.get("semantic_reason") or "unobserved"] += 1
                warm_ids.remove(rid)
            if rid not in timed or rid in observed:
                continue
            obs = row.get("semantic_observation") or {}
            rank = (obs.get("rerank") or {}).copy()
            rank["gateway_reason"] = row.get("semantic_reason") or "unobserved"
            observed[rid] = rank
            backend = row.get("backend_id")
            attempts = (row.get("gateway_observation") or {}).get("attempts") or []
            for attempt in attempts:
                at = (attempt.get("adapter_dispatch") or {}).get("unix_ns")
                if backend and isinstance(at, int):
                    dispatches[backend].append(at)

    def window_summary(records):
        kinds = Counter(f"{kind}:{layer}" for _, (_, _, kind, layer, _) in records)
        statuses = Counter(observed.get(rid, {}).get("status") for rid, _ in records)
        statuses.pop(None, None)
        statuses.pop("", None)
        output = {"requests": len(records), "ttft_ms": stats([r[1] for _, r in records]),
                  "groups": kinds, "top_1pct": Counter(f"{r[2]}:{r[3]}" for rid, r in records if rid in top),
                  "semantic_origin_reasons": Counter(r[4] or observed.get(rid, {}).get("gateway_reason", "unobserved")
                                                     for rid, r in records if r[2:4] == ("semantic_repeat", "origin")),
                  "rerank_status": statuses}
        total = kinds["semantic_repeat:L3"] + kinds["semantic_repeat:origin"]
        output["semantic_repeat_l3_hit_rate"] = kinds["semantic_repeat:L3"] / total if total else None
        output["new_origin_ttft_ms"] = stats([r[1] for _, r in records if r[2:4] == ("new", "origin")])
        output["rerank_timeout_rate"] = statuses["deadline"] / sum(statuses.values()) if statuses else None

        for label, selected in (("completed", {"completed"}), ("deadline", {"deadline"})):
            ranks = [observed[rid] for rid, _ in records if observed.get(rid, {}).get("status") in selected]
            output[label] = {
                "samples": len(ranks),
                "rpc_started": sum(v.get("rpc_started") is True for v in ranks),
                "rpc_done": sum(v.get("rpc_done") is True for v in ranks),
                "documents": Counter(v.get("documents", "unobserved") for v in ranks),
                "concurrent_rpcs_at_start": stats([v["concurrent_rpcs_at_start"] for v in ranks if v.get("concurrent_rpcs_at_start") is not None]),
                **{key[:-3] + "_ms": stats([v[key]/1e6 for v in ranks if v.get(key) is not None])
                   for key in ("caller_ns", "gate_wait_ns", "shared_wait_ns", "work_ns")},
                "caller_minus_work_ms": stats([(v["caller_ns"]-v["work_ns"])/1e6 for v in ranks
                                               if v.get("caller_ns") is not None and v.get("work_ns") is not None]),
            }
        return output

    anchor = min((min(starts) for starts in dispatches.values()), default=0)
    bins = {backend: Counter((at-anchor) // 200_000_000 for at in starts) for backend, starts in dispatches.items()}
    result = {"gpu_dispatch_200ms_bins": {
                  "samples": sum(map(len, dispatches.values())),
                  "max": max((max(counts.values()) for counts in bins.values()), default=0),
                  "bins_ge_10": sum(value >= 10 for counts in bins.values() for value in counts.values()),
              }, "matched_access_records": len(observed), "warmup_semantic_reasons": warm,
              "missing_warmup_records": len(warm_ids),
              "overall": window_summary(list(timed.items())),
              "windows": {window: window_summary(records) for window, records in sorted(windows.items())}}
    return result


if __name__ == "__main__":
    print(json.dumps(analyze(Path(sys.argv[1])), indent=2, ensure_ascii=False))
