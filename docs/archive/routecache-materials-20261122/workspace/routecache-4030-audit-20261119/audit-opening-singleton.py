"""Measure first-token cost when corroboration cannot get a second shortlisted source."""

import argparse
from collections import Counter
import json
from pathlib import Path

from mock_joint_ab import HARNESS, load
from replay import distribution, sha256


def stage(entry, name):
    return next((item for item in entry["gateway"]["l3_stages"] if item["stage"] == name), {})


def costs(entries):
    rerank_calls = [r["gateway"]["semantic_observation"].get("rerank", {}) for r in entries]
    embed_calls = [r["gateway"]["semantic_observation"].get("embedding", {}) for r in entries]
    segments = [r["gateway"]["phase_segments_ms"] for r in entries]
    return {
        "n": len(entries),
        "ttft_ms": distribution(r["request"]["ttft_ms"] for r in entries),
        "l3_ms": distribution(s.get("cache_semantic_ms") for s in segments),
        "upstream_headers_ms": distribution(s.get("upstream_headers_ms") for s in segments),
        "rerank_caller_ms": distribution(s["caller_ns"] / 1e6 for s in rerank_calls if s.get("caller_ns") is not None),
        "rerank_gate_ms": distribution(s["gate_wait_ns"] / 1e6 for s in rerank_calls if s.get("gate_wait_ns") is not None),
        "embedding_ms": distribution(stage(r, "embedding").get("elapsed_ms") for r in entries),
        "embedding_gate_ms": distribution(s["gate_wait_ns"] / 1e6 for s in embed_calls if s.get("gate_wait_ns") is not None),
        "qdrant_ms": distribution(stage(r, "qdrant").get("elapsed_ms") for r in entries),
        "mock_queue_ms": distribution(r["mock"]["phase_ms"].get("queue_ms") for r in entries if r["mock"]),
        "rerank_modes": dict(Counter(s.get("mode", "unobserved") for s in rerank_calls)),
    }


def opening(rows):
    start = min(r["client_sse_perf_ns"]["request_start"] for r in rows)
    early = [r for r in rows if r["client_sse_perf_ns"]["request_start"] - start < 5_000_000_000]
    late = [r for r in rows if r["request"]["ttft_ms"] >= 300]
    early_late = [r for r in early if r["request"]["ttft_ms"] >= 300]
    same_candidate = [r for r in rows if stage(r, "normal_shortlist").get("candidate_count") == 1 and
                      stage(r, "candidate_validation").get("status") == "passed"]
    singleton = [r for r in late if r["gateway"]["semantic_reason"] == "source_singleton"]
    leading = [r for r in early_late if r["gateway"]["semantic_reason"] == "source_singleton"]
    potential = {}
    for r in rows:
        if r["gateway"]["semantic_reason"] != "source_singleton" or stage(r, "normal_shortlist").get("candidate_count") != 1:
            continue
        caller = r["gateway"]["semantic_observation"].get("rerank", {}).get("caller_ns")
        if caller is not None:
            potential[r["request"]["request_id"]] = caller / 1e6
    def after(e):
        return max(0, e["request"]["ttft_ms"] - potential.get(e["request"]["request_id"], 0))

    def summarize(group):
        return {"observed": distribution(r["request"]["ttft_ms"] for r in group),
                "subtract_observed_singleton_rerank_caller": distribution(after(r) for r in group),
                "at_least_300": sum(r["request"]["ttft_ms"] >= 300 for r in group),
                "still_at_least_300": sum(after(r) >= 300 for r in group)}

    def after_queue(e):
        embed = e["gateway"]["semantic_observation"].get("embedding", {}).get("gate_wait_ns") or 0
        queue = e["mock"]["phase_ms"].get("queue_ms") or 0 if e["mock"] else 0
        return max(0, e["request"]["ttft_ms"] - embed / 1e6 - queue)

    return {"all": summarize(rows), "first_five_seconds": summarize(early),
            "opening_if_observed_embedding_and_mock_queue_were_zero_ms": distribution(after_queue(r) for r in early),
            "opening_late_reasons": dict(Counter(r["gateway"]["semantic_reason"] for r in early_late)),
            "opening_late_nodes": dict(Counter(r["mock"]["event"]["mock_node"] if r["mock"] else "cache" for r in early_late)),
            "opening_late_costs": costs(early_late),
            "verified_singleton_complete_late": costs(singleton), "verified_singleton_opening_late": costs(leading),
            "shortlist_counts_for_opening_singleton_late": dict(Counter(stage(r, "normal_shortlist").get("candidate_count") for r in leading)),
            "stage1_counts_for_opening_singleton_late": dict(Counter(stage(r, "stage1").get("candidate_count") for r in leading)),
            "all_single_shortlist_scoring_results": dict(Counter(r["gateway"]["semantic_reason"] for r in same_candidate)),
            "single_shortlist_scoring_results_first_5s": dict(Counter(r["gateway"]["semantic_reason"] for r in same_candidate if
                                             r["client_sse_perf_ns"]["request_start"] - start < 5_000_000_000)),
            "singleton_rerank_caller_evidence": len(potential)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("--arm", action="append", required=True)
    parser.add_argument("--out", required=True, type=Path)
    args = parser.parse_args()
    load("run", HARNESS / "run.py")
    reporter = load("opening_reporter", HARNESS / "report.py")
    labels = list(reporter.json_rows(args.root / "labels.jsonl"))
    result = {}
    for arm in args.arm:
        directory = args.root / arm / "gateway"
        rows, native = reporter.measure_face(directory, labels, None, 60)
        result[arm] = {"native": native, "opening": opening(list(rows.values())),
                       "gateway_log_sha256": sha256(directory / "gateway.log")}
    with args.out.open("x", encoding="utf-8") as dest:
        json.dump(result, dest, indent=2, allow_nan=False)
        dest.write("\n")
    print(args.out)


if __name__ == "__main__":
    main()
