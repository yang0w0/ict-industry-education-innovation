"""Audit early tail arrivals against the other Mock nodes' actual occupancy."""

import argparse
from collections import Counter
import heapq
import json
from pathlib import Path
import re

from audit_first_token_budget import SIGNAL_MAX_AGE_MS, TARGET_MS, simulate
from mock_joint_ab import HARNESS, load
from replay import distribution, sha256


REQUEST = re.compile(r'"request_id":"([^"\\]+)"')


def route_rows(path, ids):
    with path.open(encoding="utf-8") as file:
        for line in file:
            match = REQUEST.search(line)
            if match and match[1] in ids and '"msg":"request"' in line:
                item = json.loads(line)
                if item.get("path") == "/v1/chat/completions":
                    yield match[1], item


def analyze(directory, reporter, labels, replay=False):
    rows, native = reporter.measure_face(directory, labels, None, 60)
    requests = list(rows.values())
    begin = min(r["client_sse_perf_ns"]["request_start"] for r in requests)
    opening = [r for r in requests if r["client_sse_perf_ns"]["request_start"] - begin < 5_000_000_000]
    tail = {r["request"]["request_id"] for r in opening if r["request"]["ttft_ms"] >= TARGET_MS}
    log = directory / "gateway.log"
    observed = dict(route_rows(log, tail))
    if set(observed) != tail:
        raise ValueError("Missing early tail request log")
    origins = [r for r in requests if r["mock"]]
    stamps = sorted(origins, key=lambda r: r["mock"]["event"]["body_parsed_perf_ns"])
    nodes = {r["mock"]["event"]["gateway_node"]: r["mock"]["event"]["configured_prefill_ms"] for r in stamps}
    if sorted(nodes.values()) != [120, 120, 260, 260]:
        raise ValueError("The frozen four Mock services changed")
    active = {node: [] for node in nodes}
    event_details, matched_occupancy = [], 0
    for r in stamps:
        event, row = r["mock"]["event"], r["request"]
        arrival, origin = event["body_parsed_perf_ns"], event["gateway_node"]
        for jobs in active.values():
            while jobs and jobs[0] <= arrival:
                heapq.heappop(jobs)
        matched_occupancy += len(active[origin]) + 1 == event["active_at_entry"]
        if row["request_id"] in tail:
            record = observed[row["request_id"]]
            route = record.get("route_decision_evidence") or []
            scores = {item["backend_id"]: item for item in route[0]["candidate_scores"]} if len(route) == 1 else {}
            measured_outside = row["ttft_ms"] - event["configured_queue_ms"] - nodes[origin]
            variants = {}
            for node, prefill in nodes.items():
                k = len(active[node]) + 1
                raw = scores.get(node, {})
                variants[node] = {"entry_inflight": k, "preset_queue_ms": min(1500, max(0, k - 16) * 40),
                                  "estimated_scheduler_cost_ms": raw.get("cost"), "signal_age_ms": raw.get("ttft_signal_age_ms"),
                                  "fresh_ttft_signal": raw.get("ttft_signal_valid", False) and
                                  0 <= raw.get("ttft_signal_age_ms", -1) <= SIGNAL_MAX_AGE_MS}
                variants[node]["fixed_trace_ttft_ms"] = measured_outside + prefill + variants[node]["preset_queue_ms"]
            event_details.append({"request_id": row["request_id"], "kind": row["kind"], "chosen": origin, "ttft_ms": row["ttft_ms"],
                                  "arrival_s": (r["client_sse_perf_ns"]["request_start"] - begin) / 1e9,
                                  "reason": r["gateway"]["semantic_reason"], "outside_configured_service_ms": measured_outside,
                                  "upstream_dispatch_ms": record.get("upstream_attempt_dispatch_elapsed_ns", 0) / 1e6,
                                  "route_strategy": record.get("route_strategy"), "candidates": variants})
        heapq.heappush(active[origin], event["done_perf_ns"])
    if len(event_details) != len(tail):
        raise ValueError("An opening tail did not use the Mock origin")
    potential, fresh = 0, 0
    for item in event_details:
        opts = [x for name, x in item["candidates"].items() if name != item["chosen"] and x["fixed_trace_ttft_ms"] < TARGET_MS]
        potential += bool(opts)
        fresh += any(x["fresh_ttft_signal"] and 0 < x["estimated_scheduler_cost_ms"] < TARGET_MS - item["upstream_dispatch_ms"] for x in opts)
    result = {"native": native, "early_ttft_ms": distribution(r["request"]["ttft_ms"] for r in opening),
            "opening_n": len(opening), "late_n": len(tail), "raw_origin_entries": len(origins), "matched_occupancy": matched_occupancy,
            "late_with_a_single_feasible_move": potential, "late_with_fresh_schedule_signal_for_feasible_move": fresh,
            "route_strategies": dict(Counter(r["route_strategy"] for r in event_details)), "late_requests": event_details,
            "gateway_log_sha256": sha256(log)}
    if replay:
        timing = {r["mock"]["event"]["gateway_node"]: (r["mock"]["event"]["configured_prefill_ms"],
                  r["mock"]["event"]["configured_fragment_interval_ms"]) for r in stamps}
        early_ids = {r["request"]["request_id"] for r in opening}
        early_hits = [r["request"]["ttft_ms"] for r in opening if not r["mock"]]
        values, trace = simulate(stamps, timing, "oracle")
        early_replay = early_hits + [v for r, v in zip(stamps, values, strict=True) if r["request"]["request_id"] in early_ids]
        result["joint_fixed_arrival_oracle"] = {"early_ttft_ms": distribution(early_replay),
                                                "early_at_least_300": sum(v >= TARGET_MS for v in early_replay),
                                                "whole_trace": trace}
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--joint-replay", action="store_true")
    args = parser.parse_args()
    load("run", HARNESS / "run.py")
    reporter = load("opening_route_reporter", HARNESS / "report.py")
    labels = list(reporter.json_rows(args.root / "labels.jsonl"))
    arms = {arm: analyze(args.root / arm / "gateway", reporter, labels, args.joint_replay) for arm in ("steady-on-wait-1", "steady-on-wait-2")}
    with args.out.open("x", encoding="utf-8") as file:
        json.dump({"scope": "one move at a time against recorded arrival times, an upper bound on available choices", "windows": arms},
                  file, indent=2, allow_nan=False)
        file.write("\n")
    print(args.out)


if __name__ == "__main__":
    main()
