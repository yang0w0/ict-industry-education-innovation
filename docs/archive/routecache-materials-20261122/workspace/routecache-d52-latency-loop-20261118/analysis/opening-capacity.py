"""Use completed paired windows to count where the client's TTFT budget was spent."""
import argparse
from bisect import bisect_right
from collections import Counter, defaultdict
import json
import math
from pathlib import Path
import sys


def stage_sensitivity(rows, budget, measured_p99):
    def p99(values):
        ordered = sorted(values)
        index = .99 * (len(ordered) - 1)
        left = int(index)
        return ordered[left] + (ordered[min(left + 1, len(ordered) - 1)] - ordered[left]) * (index - left)

    times = [row["ttft_ms"] for row in rows]
    if not times or any(not math.isfinite(t) or t < 0 for t in times) or not math.isclose(p99(times), measured_p99, abs_tol=1e-5):
        raise ValueError("Native TTFT population does not reproduce the paired P99")
    result = {}
    for stage in ("cache_semantic_ms", "first_token_ms", "upstream_headers_ms", "queue_wait_ms"):
        observed = [row["segment"].get(stage) for row in rows]
        if any(value is not None and (not math.isfinite(value) or value < 0) for value in observed):
            raise ValueError("Invalid observed first-token stage duration for " + stage)
        durations = [min(t, value or 0) for t, value in zip(times, observed)]

        def reduced(fraction):
            return p99(t - fraction * duration for t, duration in zip(times, durations))

        zero = reduced(1)
        required = None
        if measured_p99 <= budget:
            required = 0.0
        elif zero <= budget:
            low, high = 0.0, 1.0
            for _ in range(30):
                middle = (low + high) / 2
                if reduced(middle) <= budget:
                    high = middle
                else:
                    low = middle
            required = high
        result[stage] = {"measured_rows": sum(v is not None for v in observed),
                         "bounded_by_client_ttft": sum(v is not None and v > t for t, v in zip(times, observed)),
                         "p99_with_half_stage_ms": reduced(.5), "p99_with_zero_stage_ms": zero,
                         "minimum_uniform_fraction_removed_for_target": required}
    return {"native_successful_rows": len(rows), "native_p99_ms": measured_p99, "direct_based_target_ms": budget,
            "stages": result, "scope": "Same-request arithmetic. Missing stages receive zero savings. "
            "Each recorded duration is bounded by the client TTFT and reduced separately. Timings, queue, "
            "requests and outputs are held fixed. Nested phases cannot be added. Runtime gains require a paired test."}


def opening(folder):
    rows, missing = clients(folder)
    assert not missing
    matched = attach_gateway(folder, rows)
    successful = [r for r in rows if r["ok"]]
    assert all(r["request_id"] in matched for r in successful)
    pair = json.loads((folder.parent / (folder.name[:-2] + "-result.json")).read_bytes())
    budget = pair["D"]["ttft_p99_ms"] * 0.6
    n = pair["concurrency"]
    first_terminal = min(r["end_ns"] for r in rows)
    wave = [r for r in rows if r["start_ns"] < first_terminal]
    completion = defaultdict(list)
    for r in successful:
        if r["kind"] == "semantic" and r["oracle_ok"] is True and r["origin"]:
            completion[r["intent_id"]].append(r["end_ns"])
    for ends in completion.values():
        ends.sort()
    queued = Counter()
    during_by_reason = Counter()
    first_during_queue = Counter()
    for r in successful:
        q = r["segment"].get("queue_wait_ms", 0)
        if not r["origin"] or q <= 0:
            continue
        queued["all"] += 1
        if r["kind"] != "semantic":
            continue
        queued["semantic_labeled"] += 1
        clock = r["ttft_clock"]
        dispatch = r["start_ns"] + round((clock["client_wall_start_to_handler_ms"] +
                                           clock["handler_to_upstream_dispatch_ms"]) * 1e6)
        ends = completion[r["intent_id"]]
        before = bisect_right(ends, dispatch - round(q * 1e6))
        after = bisect_right(ends, dispatch)
        if after > before:
            queued["same_intent_completed_during_wait"] += 1
            during_by_reason[r["semantic_reason"]] += 1
            if before == 0:
                queued["first_same_intent_completed_during_wait"] += 1
                first_during_queue[r["semantic_reason"]] += 1
    waiting = []
    intent_at_dispatch = 0
    dispatched_past_budget = 0
    for r in wave:
        if not r["ok"] or not r["origin"]:
            continue
        clock = r["ttft_clock"]
        dispatch_ms = clock["client_wall_start_to_handler_ms"] + clock["handler_to_upstream_dispatch_ms"]
        dispatched_past_budget += dispatch_ms > budget
        q = r["segment"].get("queue_wait_ms")
        if q is None or q <= 0:
            continue
        waiting.append(r)
        dispatch_ns = r["start_ns"] + round(dispatch_ms * 1e6)
        if r["kind"] == "semantic" and any(t <= dispatch_ns for t in completion[r["intent_id"]]):
            intent_at_dispatch += 1
    above = lambda rs: sum(r["ok"] and r["ttft_ms"] > budget for r in rs)
    over = [r for r in successful if r["ttft_ms"] > budget]
    residual = [r for r in over if r["ttft_ms"]-r["segment"].get("cache_semantic_ms",0) > budget]
    routes = defaultdict(list)
    for r in wave:
        if r["ok"] and r["origin"]:
            routes[r["backend"]].append(r)
    return {"concurrency": n, "issue_before_first_terminal": len(wave),
            "stage_sensitivity": stage_sensitivity(successful, budget, pair["G"]["ttft_p99_ms"]),
            "client_ttft_budget_ms": budget, "successful_whole_window": len(successful),
            "whole_over_budget": above(rows), "opening_over_budget": above(wave),
            "over_budget_by_outcome":dict(Counter(r["cache_status"] for r in over)),
            "over_budget_after_subtracting_reported_semantic_duration":dict(Counter(r["cache_status"] for r in residual)),
            "over_budget_assuming_zero_semantic_scope":"Optimistic same-trace arithmetic only. Scheduling and downstream load can change in a new window.",
            "opening_origin_by_backend": {k:{"requests":len(rs),"over_budget":above(rs),
                "input_tokens_sum":sum(r["input_tokens"] for r in rs),
                "client_ttft_ms":dist(r["ttft_ms"] for r in rs),
                "headers_to_first_ms":dist(r["segment"].get("first_token_ms") for r in rs)}
                for k,rs in routes.items()},
            "opening_origin_dispatched_past_budget": dispatched_past_budget,
            "opening_requests_with_positive_logged_queue": len(waiting),
            "opening_queued_semantic_labeled": sum(r["kind"] == "semantic" for r in waiting),
            "opening_queue_same_labeled_intent_completed_before_dispatch": intent_at_dispatch,
            "whole_window_queue": dict(queued),
            "same_intent_during_wait_by_initial_cache_reason": dict(during_by_reason),
            "first_same_intent_during_wait_by_initial_cache_reason": dict(first_during_queue),
            "scope": "The intent test uses evaluation labels only for retrospective diagnosis. It provides an opportunity count, not proof of admissible cache reuse."}


def main():
    from analyze_remote import collect
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("window")
    p.add_argument("output", type=Path)
    a = p.parse_args()
    here = Path(__file__).resolve().parent
    native = (here / "stage_breakdown.py").read_text(encoding="utf-8").split('if __name__ == "__main__":')[0]
    diag = Path(__file__).read_text(encoding="utf-8").split("def main():")[0]
    script = "\n".join((native, diag, "print(json.dumps(opening(Path(sys.argv[1]))))"))
    result = collect(a.window, script.encode())
    a.output.write_text(json.dumps(result, indent=2), encoding="utf-8")
    print(json.dumps(result))


if __name__ == "__main__":
    main()
