"""B evidence: does candidate-2 affect the valid l3-low TTFT counterexample?

Read-only reuse of the two already-closed frozen v2 projections. No raw
decompression, no HTTP, no services, no load, no Go build/test, no production
edit. The only question answered here: can the candidate-2 overlay (skip the
background full-vector warm when the local snapshot covers remote metadata)
change the l3-low TTFT P99 outcome, and what does the frozen projection imply
about the minimum unavoidable O-side P99 for this scene?
"""
import json
import math
import os
import sys

BASE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(BASE)

D_PATH = os.path.join(ROOT, "b", "low-formal-d-projection.json")
O_PATH = os.path.join(ROOT, "b", "low-formal-o-projection.json")
OUT_PATH = os.path.join(BASE, "b-candidate2-mechanism-v2.json")

THRESHOLD_HALF_MS = 141.3989  # D_original_TTFT_p99_half_ms from the official analysis


def load(path):
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def nearest_rank(values, q):
    xs = sorted(values)
    n = len(xs)
    k = max(1, min(n, math.ceil(q * n)))
    return xs[k - 1], k


def qstats(values):
    xs = sorted(values)
    n = len(xs)
    out = {"n": n, "min": xs[0], "max": xs[-1]}
    for label, q in (("p50", 0.50), ("p95", 0.95), ("p99", 0.99)):
        v, k = nearest_rank(xs, q)
        out[label] = v
        out[label + "_rank"] = k
    out["top10"] = list(reversed(xs[-10:]))
    return out


def fc_ms(row):
    return row["client_clock"]["first_content_elapsed_ns"] / 1e6


def sq_ms(row):
    gc = row.get("gateway_clock") or {}
    return gc.get("semantic_query_ms")


def final_reason(row):
    stages = row.get("L3_stages") or []
    for st in stages:
        if st.get("stage") == "final":
            return st.get("reason")
    return None


def main():
    d = load(D_PATH)
    o = load(O_PATH)
    d_rows, o_rows = d["rows"], o["rows"]

    # 1. identity binding
    d_by = {r["trace_index"]: r for r in d_rows}
    o_by = {r["trace_index"]: r for r in o_rows}
    common = sorted(set(d_by) & set(o_by))
    bound = 0
    for i in common:
        a, b = d_by[i], o_by[i]
        if (a.get("kind") == b.get("kind")
                and a["raw"].get("request_body_sha256") == b["raw"].get("request_body_sha256")
                and a.get("status_code") == b.get("status_code")):
            bound += 1

    # 2. overall distributions
    d_fc = [fc_ms(r) for r in d_rows]
    o_fc = [fc_ms(r) for r in o_rows]
    d_stats = qstats(d_fc)
    o_stats = qstats(o_fc)
    target = d_stats["p99"] / 2.0

    # 3. O populations
    o_novel = [r for r in o_rows if r["kind"] == "novel"]
    o_rew = [r for r in o_rows if r["kind"] == "semantic_rewrite"]
    novel_fc = [fc_ms(r) for r in o_novel]
    novel_stats = qstats(novel_fc)

    # unavoidable bound: 10th largest among the 480 novel Mock-served requests
    novel_top10 = sorted(novel_fc, reverse=True)[:10]
    unavoidable_o_p99 = novel_top10[-1]  # 10th largest novel
    required_d_p99 = 2.0 * unavoidable_o_p99

    # stronger floor: even a candidate that removes all novel semantic work
    # cannot emit first content before the frozen Mock's own earliest observed
    # first content. Use the minimum across the 960 D (direct Mock) requests.
    absolute_mock_floor_ms = d_stats["min"]
    required_d_p99_at_absolute_floor = 2.0 * absolute_mock_floor_ms
    novel_sq = [sq_ms(r) for r in o_novel if sq_ms(r) is not None]
    novel_below_absolute_floor = sum(1 for v in novel_fc if v < absolute_mock_floor_ms)
    novel_sq_nonzero = [
        {"trace_index": r["trace_index"], "semantic_query_ms": sq_ms(r)}
        for r in o_novel if (sq_ms(r) or 0) != 0
    ]
    # Mock-own-clock floor: earliest first_content_elapsed in the Mock's own
    # receive-origin clock, used only descriptively (no cross-clock subtraction).
    mock_floor, mock_floor_trace = None, None
    for r in o_rows:
        for mc in (r.get("mock_clock") or []):
            v = mc.get("first_content_elapsed_ms")
            if v is not None and (mock_floor is None or v < mock_floor):
                mock_floor, mock_floor_trace = v, r["trace_index"]
    required_d_at_mock_floor = 2.0 * mock_floor if mock_floor is not None else None

    # optimistic hypothetical: set every rewrite request to 0 ms
    hypothetical = sorted(novel_fc, reverse=True)
    # overall 960 values: 480 novel + 480 zeros; 10th largest overall == 10th largest novel
    hypo_o_p99 = sorted(hypothetical, reverse=True)[9]

    # 4. rewrite decomposition
    rew_by_status = {}
    for st in ("HIT", "MISS"):
        rows = [r for r in o_rew if r.get("cache_status") == st]
        sq = [sq_ms(r) for r in rows if sq_ms(r) is not None]
        rew_by_status[st] = {
            "count": len(rows),
            "first_content_ms": qstats([fc_ms(r) for r in rows]) if rows else None,
            "semantic_query_ms": qstats(sq) if sq else None,
        }
    reason_counts = {}
    for r in o_rew:
        key = final_reason(r) or "none"
        reason_counts[key] = reason_counts.get(key, 0) + 1

    # 5. slowest ten overall
    slow = sorted(o_rows, key=fc_ms, reverse=True)[:10]
    slow10 = []
    for r in slow:
        stages = {st.get("stage"): st.get("elapsed_ms") for st in (r.get("L3_stages") or [])}
        slow10.append({
            "trace_index": r["trace_index"],
            "kind": r.get("kind"),
            "cache_status": r.get("cache_status"),
            "final_L3_reason": final_reason(r),
            "first_content_ms": round(fc_ms(r), 4),
            "semantic_query_ms": sq_ms(r),
            "embedding_ms": stages.get("embedding"),
            "qdrant_ms": stages.get("qdrant"),
            "rerank_ms": stages.get("rerank"),
            "gateway_decision_started_ms": (r.get("gateway_clock") or {}).get("gateway_decision_started_elapsed_ms"),
            "gateway_dispatch_started_ms": (r.get("gateway_clock") or {}).get("gateway_dispatch_started_elapsed_ms"),
            "stage_prefill_ms": (r.get("gateway_clock") or {}).get("stage_prefill_ms"),
        })

    # 6. counts below threshold
    below = [r for r in o_rows if fc_ms(r) < THRESHOLD_HALF_MS]
    below_novel = [r for r in o_novel if fc_ms(r) < THRESHOLD_HALF_MS]

    result = {
        "schema": "b_candidate2_mechanism_v2",
        "created_unix_ns": None,
        "inputs": {
            "d_projection": {"path": D_PATH, "sha256": "82351510d4e5a5dc484a86babbaf3cb2ea3c2f4d3ebf130d7f41aac982683e06", "bytes": 2017012},
            "o_projection": {"path": O_PATH, "sha256": "8467d0bd416e96e7b2a168ccb2beef8c9d3a1a0c3e84bea7405fc1db561c2cd6", "bytes": 2978213},
            "scope": "both already-closed immutable v2 projections; no raw reopen",
        },
        "binding": {
            "trace_kind_input_status": bound,
            "expected": 960,
        },
        "candidate2_overlay_scope": {
            "production_diff": "internal/cache/semantic.go: only warmIndex call site adds revisionSnapshot + coversSnapshot guard before warmCacheVectors",
            "vectors_diff": "internal/cache/semantic_cache_vectors.go: revision counter, loadGuarded, coversSnapshot, fallback load path",
            "request_path_touched": False,
            "semantic_query_code_touched": False,
            "mock_dispatch_or_output_touched": False,
            "conclusion": "candidate-2 skips a background full-vector scroll; it cannot change request-path semantic_query or Mock first-content latency.",
        },
        "D_arm": {
            "full_formal_first_content_ms": d_stats,
            "TTFT_target_threshold_ms": target,
        },
        "O_arm": {
            "full_formal_first_content_ms": o_stats,
            "novel_count": len(o_novel),
            "rewrite_count": len(o_rew),
            "novel_first_content_ms": novel_stats,
            "novel_top10": novel_top10,
            "novel_semantic_query_ms": qstats(novel_sq) if novel_sq else None,
            "novel_semantic_query_nonzero": novel_sq_nonzero,
            "unavoidable_o_p99_ms": unavoidable_o_p99,
            "required_D_p99_for_50pct_ms": required_d_p99,
            "D_client_clock_min_ms": absolute_mock_floor_ms,
            "required_D_p99_at_D_client_min_ms": required_d_p99_at_absolute_floor,
            "novel_rows_below_D_client_min": novel_below_absolute_floor,
            "mock_own_clock_first_content_min_ms": mock_floor,
            "mock_own_clock_min_trace_index": mock_floor_trace,
            "required_D_p99_at_mock_own_clock_min_ms": required_d_at_mock_floor,
            "D_observed_max_ms": d_stats["max"],
            "D_observed_p99_ms": d_stats["p99"],
            "D_max_minus_required_at_D_client_min_ms": d_stats["max"] - required_d_p99_at_absolute_floor,
            "D_max_minus_required_at_mock_own_clock_min_ms": (d_stats["max"] - required_d_at_mock_floor) if required_d_at_mock_floor is not None else None,
            "D_max_minus_required_at_optimistic_ms": d_stats["max"] - required_d_p99,
            "optimistic_all_rewrite_zero_o_p99_ms": hypo_o_p99,
            "rewrite_by_cache_status": rew_by_status,
            "rewrite_final_reason_counts": reason_counts,
            "slowest_10": slow10,
            "rows_below_half_target": len(below),
            "novel_rows_below_half_target": len(below_novel),
        },
        "verdict": {
            "candidate2_changes_request_path": False,
            "candidate2_can_meet_l3low_TTFT_target": False,
            "reason": "The l3-low TTFT tail is made of rewrite-request semantic_query before dispatch (top-10 all low_margin MISS, rerank-dominated), which candidate-2 does not target. Independently, 480 novel requests must be served by the frozen Mock and their semantic_query is ~0 for 468/480, so O P99 is bounded below by the 10th largest novel first-content time (192.8223 ms). Even if every rewrite request took 0 ms, a 50% pass would require D P99 >= 385.6446 ms; at the Mock-own-clock floor it still requires ~371.1 ms, while D's observed maximum over 960 is 334.6363 ms.",
            "indirect_channel": "The overlay's cached vectors feed predict/speculateRerankBatch and the guard shares the vector-cache mutex, so an indirect contention effect is not excluded by the diff alone. However the top-10 qdrant sub-stage is 3.7-19.1 ms against a 170.1-207.7 ms shortfall, and the order-statistic floor blocks the target regardless of that channel.",
            "count_form": "A rank-951 P99 allows at most 9 rows above 141.3989 ms; O has 674 rows above it (480 novel + 190 rewrite MISS + 4 rewrite HIT).",
            "tail_attribution": "Descriptive only: the 122-157 ms semantic_query window of the ten slowest rows is not decomposed into embedding/transport/rerank subcauses; the projection's rerank sub-stage is the dominant listed component.",
            "conditionality": "Holds for the frozen Mock curve/parameters, unchanged Mock serial time, and no non-Mock novel path. It is a descriptive statement about the observed frozen round, not a universal impossibility claim about other architectures or real models.",
            "scope": "observed frozen round: seed 2026110121, 8/5 RPS, 600 s, original-mix, warm, short, steady",
        },
        "corrections_applied": [
            "C1: renamed the 186.1592 client-clock minimum; added the Mock-own-clock minimum 185.558 ms (trace 518; the prior analysis's algebraic diagnostic gives 185.92 ms on trace 581) and the resulting required D P99 ~371.1-371.8 ms.",
            "C2: removed the categorical claim that request-path semantic_query cannot change; recorded the indirect vector-cache mutex/predict channel and why it does not change the outcome.",
            "C3: added the count form (674 rows above 141.3989).",
            "C4: recorded that 468/480 novel semantic_query values are exactly 0 and the 12 nonzero values (traces 77, 75, ...).",
            "C5: marked tail attribution as descriptive and listed rerank as the dominant listed sub-stage.",
            "C6: added the conditionality statement.",
        ],
    }
    import time
    result["created_unix_ns"] = time.time_ns()
    with open(OUT_PATH, "w", encoding="utf-8") as f:
        json.dump(result, f, ensure_ascii=False, indent=1)
    print(json.dumps(result, ensure_ascii=False, indent=1)[:12000])


if __name__ == "__main__":
    main()
