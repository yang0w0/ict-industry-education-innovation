"""Comparable C64 windows and acceptance checks for separately collected runs."""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def profile_sample(path):
    result = read(path / "gateway-result.json")
    g = result["gateway"]
    diag = read(path / "diagnosis.json")
    deploy = result["deployment"]
    before, after = (read(path / "gateway" / f"cache-{when}.json")["semantic_l3"] for when in ("before", "after"))
    early = [diag["windows"][w] for w in ("0-10s", "10-40s")]
    sem = g["group_counts"]["semantic_repeat"]
    rank = g["semantic_observations"]
    classes = (after.get("slot_observation") or {}).get("classes", [])
    profile_slots = next((row["hold_ns"] / 1e6 for row in classes if row["class"] == "profile"), None)
    return {
        "prefill_burst_cost": deploy.get("prefill_burst_cost", .16),
        "reranker_batch_threads": deploy.get("reranker_batch_threads", 4),
        "build": deploy["build"],
        "concurrency": g["peak_inflight"],
        "request_issue_span_s": g["request_issue_span_s"],
        "ttft_p99_ms": g["ttft_ms"]["p99"],
        "new_origin_ttft_p98_ms": diag["overall"]["new_origin_ttft_ms"]["p98"],
        "success_rps": g["rps"],
        "requests": g["requests"],
        "complete": g["complete"],
        "correct": g["correct"],
        "native_success": g["native_success_count"],
        "errors": g["errors"],
        "exit_code": g["exit_code"],
        "missing_slot": g["cache"]["l3_rejections"]["missing_slot"],
        "semantic_repeat_requests": sem["requests"],
        "semantic_repeat_l3_hits": sem.get("L3", 0),
        "semantic_repeat_l3_hit_rate": sem.get("L3", 0) / sem["requests"],
        "l3_hit_with_origin_dispatch": rank["l3_hits_with_upstream_dispatch"],
        "rerank_rpcs": g["cache"]["rpc_lookup_rerank"],
        "rerank_timeout_observations": rank["rerank_timeouts"],
        "rerank_timeout_rate": diag["overall"]["rerank_timeout_rate"],
        "l3_request_timeouts": g["cache"]["l3_timeouts"],
        "opening_rerank_timeout_observations": sum(w["rerank_status"].get("deadline", 0) for w in early),
        "opening_semantic_repeat_timeouts": sum(w["semantic_origin_reasons"].get("timeout", 0) for w in early),
        "rerank_rpc_wall_ms": rank["rerank_worker_ms"],
        "full_tpot_ms": g["full_tpot_ms"],
        "gpu_dispatch_200ms_bins": diag.get("gpu_dispatch_200ms_bins"),
        "profile_stores": after["stores"] - before["stores"],
        "profile_embedding_rpc": after["rpc"]["background"]["embedding"] - before["rpc"]["background"]["embedding"],
        "profile_embedding_memo_misses": after["computation_memo"]["profile_embedding"]["misses"] - before["computation_memo"]["profile_embedding"]["misses"],
        "profile_dropped": after["dropped_profiles"] - before["dropped_profiles"],
        "profile_shared_slot_hold_ms": profile_slots,
    }


def main():
    baseline = read(ROOT.parent / "direct-baseline-20261122-034712" / "baseline-comparison.json")["direct"]
    direct = {key: baseline[key] for key in ("ttft_ms", "full_tpot_ms", "requests", "rps")}
    legacy = read(ROOT.parent / "gateway-retest-20261122-045247" / "gateway-result.json")["gateway"]
    prior = read(ROOT / "diagnosis-045247.json")
    legacy_sem = legacy["group_counts"]["semantic_repeat"]
    before = [prior["windows"][w] for w in ("0-10s", "10-40s")]
    report = {"direct_reference": direct,
              "gateway_045247_reference": {
                  "requests": legacy["requests"], "correct": legacy["correct"], "rps": legacy["rps"],
                  "ttft_p99_ms": legacy["ttft_ms"]["p99"],
                  "new_origin_ttft_p98_ms": prior["overall"]["new_origin_ttft_ms"]["p98"],
                  "full_tpot_ms": legacy["full_tpot_ms"],
                  "semantic_repeat_l3_hit_rate": legacy_sem["L3"] / legacy_sem["requests"],
                  "opening_rerank_timeout_observations": sum(w["rerank_status"]["deadline"] for w in before),
                  "opening_semantic_repeat_origin": sum(w["groups"]["semantic_repeat:origin"] for w in before),
              },
              "runs": {}}
    for path in map(Path, sys.argv[1:]):
        case = profile_sample(path)
        drop = 100 * (1 - case["ttft_p99_ms"] / direct["ttft_ms"]["p99"])
        case["ttft_p99_reduction_vs_direct_pct"] = drop
        case["checks"] = {
            "closed_loop_c64_600s": case["concurrency"] == 64 and 599 <= case["request_issue_span_s"] <= 601,
            "ttft_p99_at_most_405_ms": case["ttft_p99_ms"] <= 405,
            "ttft_p99_at_least_16_pct_lower": drop >= 16,
            "semantic_repeat_l3_at_least_99_5_pct": case["semantic_repeat_l3_hit_rate"] >= .995,
            "rerank_timeout_rate_under_0_5_pct": case["rerank_timeout_rate"] < .005,
            "zero_missing_slot": case["missing_slot"] == 0,
            "exact_truth_and_native_reconciliation": (
                case["correct"] == case["complete"] == case["native_success"] == case["requests"]
                and not case["errors"] and case["exit_code"] == 0 and case["l3_hit_with_origin_dispatch"] == 0
            ),
            "success_at_least_37_rps": case["success_rps"] >= 37,
            "full_tpot_mean_below_direct": case["full_tpot_ms"]["avg"] < direct["full_tpot_ms"]["avg"],
            "full_tpot_p99_below_direct": case["full_tpot_ms"]["p99"] < direct["full_tpot_ms"]["p99"],
        }
        report["runs"][path.name] = case
    (ROOT / "comparison.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
