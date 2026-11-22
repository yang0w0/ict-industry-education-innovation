"""Summarize completed matched direct/gateway arms from local anonymized aggregates."""
import argparse
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
PRETOKEN = ("gateway_parse_ms", "gateway_auth_ms", "cache_exact_ms", "cache_semantic_ms",
            "queue_wait_ms", "dispatch_ms", "retry_ms", "upstream_headers_ms", "first_token_ms")


def gain(direct, gateway):
    return 1 - gateway / direct if direct else None


def summarize(d, g):
    assert d["concurrency"] == g["concurrency"] and (d["role"], g["role"]) == ("D", "G")
    assert d["window"].removesuffix("-D") == g["window"].removesuffix("-G")
    tail = g["slowest_one_pct"]
    pretoken = {}
    for k in PRETOKEN:
        if k in tail["phase_segments_ms"]:
            stage = tail["phase_segments_ms"][k]
            pretoken[k] = dict(stage, observed_sum_divided_by_tail_n_ms=stage["n"]*stage["mean"]/tail["requests"])
    ranked = sorted(pretoken, key=lambda k: pretoken[k]["observed_sum_divided_by_tail_n_ms"], reverse=True)
    both = {arm["role"]: {"requests": arm["overall"]["requests"], "successful": arm["overall"]["successful"],
              "failed": arm["overall"]["requests"]-arm["overall"]["successful"], "failed_fields": arm["overall"].get("failed_fields", {}),
              "origin_n": arm["overall"]["origin_tpot_ms"]["n"], "ttft_p99_ms": arm["overall"]["ttft_ms"]["p99"],
              "origin_tpot_mean_ms": arm["overall"]["origin_tpot_ms"]["mean"], "origin_tpot_p99_ms": arm["overall"]["origin_tpot_ms"]["p99"],
              "origin_output_tokens_mean": arm["origin"].get("origin_output_tokens", {}).get("mean"),
              "steady_origin_tpot_mean_ms": arm["post_first_second"]["origin_tpot_ms"]["mean"],
              "post_first_second_ttft_p99_ms": arm["post_first_second"]["ttft_ms"]["p99"],
              "success_rps_including_drain": arm["overall"]["success_rps_including_drain"]}
            for arm in (d,g)}
    reuse_tail = g.get("reuse_slowest_ttft_one_pct") or {}
    steady_origin_tail = g.get("post_first_second_origin_slowest_ttft_one_pct") or {}
    return {"concurrency": d["concurrency"], "windows": [d["window"], g["window"]], "arms": both,
            "gateway_pretoken_p99": {
                cohort: {"successful": g[cohort]["successful"], "stages": {
                    k: {"n": v["n"], "p99_ms": v["p99"]} for k,v in g[cohort]["phase_segments_ms"].items()
                    if k in (*PRETOKEN, "conn_wait_ms", "backend_queue_ms", "prefill_ms") and v["n"]}}
                for cohort in ("overall", "origin", "reuse")},
            "gain": {k: gain(both["D"][k], both["G"][k]) for k in ("ttft_p99_ms", "origin_tpot_mean_ms", "origin_tpot_p99_ms")},
            "slow_ttft_cohort": {"n": tail["requests"], "issued_first_second": g["tail_first_second"],
                "issued_pre_first_completion": g["tail_pre_first_completion"], "ttft_mean_ms": tail["ttft_ms"]["mean"],
                "outcomes": tail["cache_outcomes"], "semantic_reasons": tail["semantic_reasons"],
                "kinds": g["tail_semantic_kind"], "ranked_pretoken_stage_ms": {k: pretoken[k] for k in ranked},
                "client_to_handler_and_upstream_clocks_ms": tail.get("ttft_clock_ms", {})},
            "origin_tpot_by_endpoint": g.get("origin_tpot_by_endpoint", {}),
            "origin_route_strategy_by_backend": {k:g[k].get("origin_route_strategy_by_backend", {}) for k in
                                                   ("overall", "first_second", "issued_before_first_completion", "slowest_one_pct")},
            "reuse_ttft_p99_ms": g["reuse"]["ttft_ms"]["p99"],
            "reuse_slowest_ttft_one_pct": {"n": reuse_tail.get("requests"), "ttft_ms": reuse_tail.get("ttft_ms"),
                 "semantic_dependency_caller_ms": {k:v for k,v in reuse_tail.get("semantic_dependency_ms",{}).items() if k.endswith("_caller_ms")}},
            "steady_origin_slowest_ttft_one_pct": {"n": steady_origin_tail.get("requests"),
                 "ttft_ms": steady_origin_tail.get("ttft_ms"), "phase_ms": {k:v for k,v in steady_origin_tail.get("phase_segments_ms",{}).items() if k in PRETOKEN}},
            "slow_origin_tpot_cohort": {k:g.get("slowest_origin_tpot_one_pct", {}).get(k)
                                          for k in ("requests", "origin_tpot_ms", "origin_output_tokens", "endpoints")}}


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--prefix", default="control")
    args = p.parse_args()
    pairs = []
    for c in (32, 64, 128, 256):
        files = [HERE / f"{args.prefix}-C{c}-{arm}.json" for arm in ("D","G")]
        if all(f.exists() for f in files):
            pair = summarize(*(json.loads(f.read_bytes()) for f in files))
            for suffix,key in (("origin-pairs","common_input_decode"), ("decode-overlap","sibling_decode_overlap"),
                               ("engine-stages","engine_counter_delta"), ("vector","vector_call_counts")):
                extra = HERE / f"{args.prefix}-C{c}-{suffix}.json"
                if extra.is_file():
                    pair[key] = json.loads(extra.read_bytes())
            pairs.append(pair)
    result = {"round": args.prefix, "completed_concurrency_pairs": len(pairs), "pairs": pairs}
    (HERE / f"{args.prefix}-summary.json").write_text(json.dumps(result, indent=2, allow_nan=False), encoding="utf-8")
    for pair in pairs:
        tail = pair["slow_ttft_cohort"]
        top = next(iter(tail["ranked_pretoken_stage_ms"]), None)
        print(pair["concurrency"], {k:round(v*100,2) for k,v in pair["gain"].items()},
              tail["issued_first_second"], tail["n"], top, tail["ranked_pretoken_stage_ms"].get(top,{}).get("mean"))


if __name__ == "__main__":
    main()
