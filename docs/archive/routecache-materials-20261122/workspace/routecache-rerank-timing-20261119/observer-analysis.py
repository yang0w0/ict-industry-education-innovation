
from collections import Counter
from pathlib import Path
import json
import math

from analyze import stats, rows

ROOT = Path(__file__).resolve().parent
G = ROOT / "G"
NS_PER_MS = 1_000_000


def load(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def ms(value):
    return value / NS_PER_MS if value is not None else None


def top_percent(records, field):
    return sorted(records, key=lambda row: row[field], reverse=True)[:math.ceil(len(records) * .01)]


def stage_metrics(group):
    return {
        "rows": len(group),
        "correct_l3_hits": sum(row["path"] == "L3" and row["answer_ok"] for row in group),
        "origin": sum(row["origin"] for row in group),
        "lookup_ms": stats(row["lookup_ms"] for row in group),
        "reasons": dict(Counter(row["reason"] for row in group if row["lookup_ms"] is not None)),
        "admission_ms": stats(row["admission_ms"] for row in group),
        "embedding_ms": stats(row["embedding_ms"] for row in group),
        "vector_ms": stats(row["vector_ms"] for row in group),
        "rerank_wait_ms": stats(row["rerank_wait_ms"] for row in group),
        "rerank_gate_wait_ms": stats(row["rerank_gate_wait_ms"] for row in group),
        "rerank_shared_wait_ms": stats(row["rerank_shared_wait_ms"] for row in group),
        "rerank_work_ms": stats(row["rerank_work_ms"] for row in group),
        "rerank_modes": dict(Counter(row["rerank_mode"] for row in group if row["rerank_wait_ms"] is not None)),
        "lookup_timeouts": sum(row["timeout"] for row in group),
    }


def main():
    analysis = load(ROOT / "analysis.json")
    records = list(rows(ROOT / "requests-analysis.jsonl"))
    case = load(G / "receipt.json")
    if case["exit_code"] != 0 or case["arm"] != "G" or case["command"].count("--url") != 1:
        raise RuntimeError("The run must complete on the gateway arm only")
    proof = load(G / "reranker-cuda.json")
    if proof["offloaded_layers"] != proof["layers"] or proof["benchmark_cuda_memory_mib"] <= 0:
        raise RuntimeError("Full CUDA offload is required")

    samples = []
    access = {}
    rpc_pids = []
    with (G / "gateway.log").open(encoding="utf-8") as trace:
        for line in trace:
            if '"msg":"rerank_http_timing_start"' in line:
                rpc_pids.append(json.loads(line)["pid"])
            if '"msg":"rerank_http_attempt"' in line:
                samples.append(json.loads(line))
            if '"msg":"request"' in line:
                entry = json.loads(line)
                if entry.get("request_id"):
                    access[entry["request_id"]] = entry
    if len(rpc_pids) != 1:
        raise RuntimeError("Expected one gateway timing recorder")
    before, after = (load(G / when / "cache.json")["semantic_l3"] for when in ("before","after"))
    scopes = {}
    for lane in ("lookup","background"):
        lo = before["rpc"][lane]["rerank"]
        hi = after["rpc"][lane]["rerank"]
        scoped = [sample for sample in samples if sample["lane"] == lane and lo < sample["ordinal"] <= hi]
        if sorted(s["ordinal"] for s in scoped) != list(range(lo+1,hi+1)) or any(s["pid"] != rpc_pids[0] for s in scoped):
            raise RuntimeError(f"{lane} rerank sample counters do not reconcile")
        scopes[lane] = {
            "first_and_last_counter": [lo,hi],
            "all_ms": stats(ms(s["elapsed_ns"]) for s in scoped),
            "completed_ms": stats(ms(s["elapsed_ns"]) for s in scoped if s["status"] == "completed"),
            "statuses": dict(Counter(s["status"] for s in scoped)),
            "queue_to_submit_ms": stats(ms(s["queue_to_submit_ns"]) for s in scoped),
        }

    for row in records:
        item = access[row["gateway_request_id"]]
        observation = item.get("semantic_observation") or {}
        admitted = observation.get("admission", {})
        embedding = observation.get("embedding", {})
        vector = observation.get("vector", {})
        ranking = observation.get("rerank", {})
        row.update(
            has_lookup_observation=bool(observation),
            lookup_ms=item.get("semantic_query_ms") if item.get("semantic_query_observed") else None,
            admission_ms=ms(admitted.get("wait_ns")),
            embedding_ms=ms(embedding.get("caller_ns")),
            vector_ms=ms(vector.get("caller_ns")),
            rerank_wait_ms=ms(ranking.get("caller_ns")),
            rerank_shared_wait_ms=ms(ranking.get("shared_wait_ns")),
            rerank_gate_wait_ms=ms(ranking.get("gate_wait_ns")),
            rerank_work_ms=ms(ranking.get("work_ns")),
            rerank_mode=ranking.get("mode"),
            reason=item.get("semantic_reason"),
            timeout=bool(item.get("semantic_timeout")),
        )
    executed = [row for row in records if row["lookup_ms"] is not None]
    if abs(len(executed) - (after["lookups"]-before["lookups"])) > 1:
        raise RuntimeError("AIPerf joined L3 count disagrees with gateway counters")
    lookup_tail = top_percent(executed, "lookup_ms")
    ttft_tail = top_percent([r for r in records if r["success"] and r["ttft_ms"] is not None], "ttft_ms")
    shares = [row["rerank_wait_ms"] / row["lookup_ms"] for row in lookup_tail
              if row["rerank_wait_ms"] is not None and row["lookup_ms"] > 0]

    overall = analysis["groups"]["ALL"]
    truth = analysis["groups"]["REPEAT"]
    result = {
        "measurement": load(ROOT/"measurement-metadata.json"),
        "scope": "AIPerf C64, 60 seconds, one gateway arm, GPU rerank, embedding microbatch off",
        "cuda": proof,
        "aiperf": {
            "requests": overall["requests"], "success": overall["success"], "correct": overall["answer_ok"],
            "repeat_l3_hits": truth["paths"].get("L3",0), "repeat_requests": truth["requests"],
            "new_reused": analysis["new_reused"],
            "ttft_p99_ms": analysis["native"]["time_to_first_token"]["p99"],
            "origin_tpot_mean_ms": analysis["groups"]["ORIGIN"]["tpot_ms"].get("mean"),
            "rps": analysis["native"]["request_throughput"]["avg"],
            "peak": analysis["peak"],
        },
        "coverage": {
            "l3_counter": after["lookups"]-before["lookups"],
            "l3_query_timed": len(executed),
            "l3_scalar_observed": sum(r["has_lookup_observation"] for r in executed),
            "skips": {key: after["skips"][key]-before["skips"][key] for key in ("busy","budget")},
        },
        "rerank_rpc": scopes,
        "whole_window": stage_metrics(records),
        "slowest_1_percent_l3": stage_metrics(lookup_tail) | {
            "rerank_to_l3_ratio": stats(shares),
            "rerank_half_or_more": sum(share >= .5 for share in shares),
            "rerank_80_percent_or_more": sum(share >= .8 for share in shares),
        },
        "slowest_1_percent_ttft": stage_metrics(ttft_tail),
        "l3_over_600ms": stage_metrics([r for r in executed if r["lookup_ms"] > 600]),
    }
    (ROOT/"phase-results.json").write_text(json.dumps(result, indent=2, ensure_ascii=False)+"\n", encoding="utf-8")
    print(json.dumps({
        "coverage": result["coverage"], "aiperf": result["aiperf"],
        "lookup_http": scopes["lookup"],
        "whole_window": {field: result["whole_window"][field] for field in ("lookup_ms","rerank_wait_ms")},
        "l3_tail": {field: result["slowest_1_percent_l3"][field] for field in
                    ("rows","correct_l3_hits","lookup_ms","rerank_wait_ms","rerank_to_l3_ratio","rerank_half_or_more")},
        "ttft_tail": {field: result["slowest_1_percent_ttft"][field] for field in ("rows","origin","lookup_timeouts")},
    }, ensure_ascii=False))


if __name__ == "__main__":
    main()
