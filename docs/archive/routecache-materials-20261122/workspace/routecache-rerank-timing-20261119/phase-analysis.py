
from collections import Counter
from pathlib import Path
import json
import math
import statistics

ROOT = Path(__file__).resolve().parent
G = ROOT / "G"
NS_PER_MS = 1_000_000


def read_json(path):
    return json.loads(path.read_text("utf-8-sig"))


def stats_ms(values):
    samples = sorted(value for value in values if value is not None)
    if not samples:
        return {"n": 0}
    return {
        "n": len(samples),
        "mean": statistics.fmean(samples) / NS_PER_MS,
        **{f"p{p}": samples[math.ceil(p * len(samples) / 100) - 1] / NS_PER_MS for p in (50, 95, 99)},
        "max": samples[-1] / NS_PER_MS,
    }


def lookup_metrics(rows):
    return {
        "l3": stats_ms(row["duration_ns"] for row in rows),
        **{phase: stats_ms(row[f"{phase}_ns"] for row in rows)
           for phase in ("admission", "embedding", "vector", "rerank_phase")},
        **{f"rerank_{field}": stats_ms(row["rerank"][f"{field}_ns"] for row in rows)
           for field in ("caller", "gate_wait", "shared_wait", "work")},
        "reasons": dict(Counter(row["reason"] for row in rows)),
        "rerank_modes": dict(Counter(row["rerank"]["mode"] for row in rows if row["rerank_phase_ns"] is not None)),
        "l3_hits": sum(row["hit"] and row["layer"] == "L3" for row in rows),
        "timeouts": sum(row["timed_out"] for row in rows),
    }


def main():
    start, end = [
        read_json(G / phase / "l3-phase-timing-offset.json")["bytes"] for phase in ("before", "after")
    ]
    with (G / "l3-phase-timing.jsonl").open("rb") as trace:
        trace.seek(start)
        rows = [json.loads(line) for line in trace.read(end - start).splitlines()]
    before, after = [read_json(G / phase / "cache.json")["semantic_l3"] for phase in ("before", "after")]
    if len(rows) != after["lookups"] - before["lookups"]:
        raise RuntimeError(f"phase timing rows do not match L3 lookup count, saw {len(rows)}")
    if any(row["duration_ns"] <= 0 or (row["rerank_phase_ns"] or 0) > row["duration_ns"] for row in rows):
        raise RuntimeError("invalid phase duration")
    if sum(row["timed_out"] for row in rows) != after["timeouts"] - before["timeouts"]:
        raise RuntimeError("timed-out lookups do not match the cache counter")

    rpc_rows = []
    pids = []
    with (G / "gateway.log").open(encoding="utf-8") as log:
        for line in log:
            if '"msg":"rerank_http_attempt"' in line:
                rpc_rows.append(json.loads(line))
            if '"msg":"rerank_http_timing_start"' in line:
                pids.append(json.loads(line)["pid"])
    if len(pids) != 1:
        raise RuntimeError("the gateway log must have one rerank timing start record")
    pid = pids[0]
    lanes = {}
    for lane in ("lookup", "background"):
        begin = before["rpc"][lane]["rerank"]
        finish = after["rpc"][lane]["rerank"]
        attempts = [row for row in rpc_rows if row["lane"] == lane and begin < row["ordinal"] <= finish]
        if sorted(row["ordinal"] for row in attempts) != list(range(begin + 1, finish + 1)):
            raise RuntimeError(f"{lane} rerank RPC ordinals disagree with gateway counters")
        if any(row["pid"] != pid for row in attempts):
            raise RuntimeError(f"{lane} RPC row came from a different gateway process")
        lanes[lane] = {
            "ordinal_bounds_exclusive_inclusive": [begin, finish],
            "all_ms": stats_ms(row["elapsed_ns"] for row in attempts),
            "ok_ms": stats_ms(row["elapsed_ns"] for row in attempts if row["status"] == "completed"),
            "queue_to_submit_ms": stats_ms(row["queue_to_submit_ns"] for row in attempts),
            "statuses": dict(Counter(row["status"] for row in attempts)),
        }

    tail = sorted(rows, key=lambda row: row["duration_ns"], reverse=True)[: math.ceil(len(rows) * .01)]
    shares = [(row["rerank_phase_ns"] or 0) / row["duration_ns"] for row in tail]
    above600 = [row for row in rows if row["duration_ns"] > 600 * NS_PER_MS]
    analysis = read_json(ROOT / "analysis.json")
    all_requests = analysis["groups"]["ALL"]
    repeat = analysis["groups"]["REPEAT"]
    overall = analysis["native"]
    stats = {
        "scope": "AIPerf C64, 60s, gateway only, GPU rerank, embedding microbatch off",
        "all_lookup_ms": lookup_metrics(rows),
        "slowest_1_percent_lookup_ms": lookup_metrics(tail) | {
            "rerank_share_median": statistics.median(shares),
            "rerank_share_at_least_half": sum(share >= .5 for share in shares),
            "rerank_share_at_least_80_percent": sum(share >= .8 for share in shares),
        },
        "rerank_rpc": lanes,
        "above_600ms_in_current_lookup": dict(Counter(row["reason"] for row in above600)),
        "aiperf": {
            "requests": all_requests["requests"],
            "success": all_requests["success"],
            "correct": all_requests["answer_ok"],
            "new_reused": analysis["new_reused"],
            "repeat_requests": repeat["requests"],
            "repeat_l3_hits": repeat["paths"].get("L3", 0),
            "ttft_p99_ms": overall["time_to_first_token"]["p99"],
            "rps": overall["request_throughput"]["avg"],
            "ttft_slowest_1_percent_paths": analysis["tail_cache"],
            "l3_lookup_gw_access_ms": analysis["gateway_phases"]["ALL"]["semantic_ms"],
        },
    }
    (ROOT / "phase-results.json").write_text(json.dumps(stats, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(json.dumps({
        "lookups_ms": stats["all_lookup_ms"]["l3"],
        "rerank_phase_ms": stats["all_lookup_ms"]["rerank_phase"],
        "rerank_rpc_lookup": lanes["lookup"],
        "tail_n": len(tail), "rerank_share_median": statistics.median(shares),
        "tail_rerank_majority": sum(share >= .5 for share in shares),
        "aiperf": stats["aiperf"],
    }, ensure_ascii=False))


if __name__ == "__main__":
    main()
