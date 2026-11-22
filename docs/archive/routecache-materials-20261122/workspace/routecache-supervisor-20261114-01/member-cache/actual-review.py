"""Offline current-run request/log join. No gateway, Go, services or HTTP."""
import collections
import hashlib
import json
from pathlib import Path

OUT = Path(__file__).resolve().parent
BASE = OUT.parent
RUN = BASE / "member-validation/attempt-02"

def read(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))

def jsonlines(path):
    for n, text in enumerate(path.read_text(encoding="utf-8-sig").splitlines(), 1):
        try:
            yield n, json.loads(text[text.index("{"):])
        except (ValueError, TypeError):
            pass

def quantile(values, q):
    a = sorted(values)
    rank = (len(a) - 1) * q
    i = int(rank)
    return a[i] + (a[min(i+1, len(a)-1)] - a[i]) * (rank-i)

def describe(values):
    a = [v for v in values if isinstance(v, (int, float))]
    return {"n": len(a), "min": min(a), "p50": quantile(a, .5), "p99": quantile(a, .99), "max": max(a)} if a else {"n": 0}

def summarize(rows):
    return {"n": len(rows), "initial32": sum(r["sequence"] < 32 for r in rows),
            "reason": dict(collections.Counter(r["semantic_reason"] for r in rows)),
            "source": dict(collections.Counter(r["source"] for r in rows)),
            "ttft_ms": describe([r["client_ttft_ms"] for r in rows]),
            "lookup_ms": describe([r["lookup_span_ms"] for r in rows]),
            "lookup_wait_after_headers_ms": describe([r["lookup_wait_after_headers_ms"] for r in rows]),
            "cache_selected_to_release_ms": describe([r.get("cache_selected_to_release_ms") for r in rows]),
            "lookup_done_to_gateway_content_ms": describe([r.get("lookup_done_to_gateway_content_ms") for r in rows]),
            "backend_content_ms": describe([r.get("backend_first_content_elapsed_ms") for r in rows if r.get("backend_first_content_elapsed_ms", -1) >= 0]),
            "backend_queue_ms": describe([r.get("backend_queue_wall_ms") for r in rows]),
            "gateway_dispatch_ms": describe([r.get("gateway_dispatch_started_elapsed_ms") for r in rows])}

raw_d = [(n, r) for n, r in jsonlines(RUN / "raw/D.jsonl") if not r["prime"]]
raw_g = [(n, r) for n, r in jsonlines(RUN / "raw/G.jsonl") if not r["prime"]]
logrows = [(n, r) for n, r in jsonlines(RUN / "logs/G-gateway.log") if r.get("msg") == "request"]
logs = {r["request_id"]: (n, r) for n, r in logrows}
assert len(logrows) == len(logs), "Duplicate gateway request logs"
assert len({r["headers"]["X-Request-Id"] for _, r in raw_g}) == len(raw_g)
independent = read(BASE / "integration/independent-diagnosis.json")
for arm, rows in (("D", raw_d), ("G", raw_g)):
    assert len(rows) == independent["arms"][arm]["n"]
    assert hashlib.sha256((RUN/f"raw/{arm}.jsonl").read_bytes()).hexdigest() == independent["arms"][arm]["raw_sha256"]
stages = {}
for node in range(1, 5):
    file = RUN / f"logs/G-mock-{node}.log"
    for n, r in jsonlines(file):
        if r.get("event") == "mock_request_stages":
            assert r["request_id"] not in stages
            stages[r["request_id"]] = (str(file), n, r)

threshold = quantile([r["ttft_ms"] for _, r in raw_d], .99) * .6
measurements = []
for line, row in raw_g:
    gid = row["headers"]["X-Request-Id"]
    logline, log = logs[gid]
    assert row["success"] and not row["wrong_reuse"] and not row["new_reuse"]
    assert row["answer_correct"] if row["cache_status"] == "HIT" else row["origin_mock_body_valid"]
    assert log["request_execution_lookup_joined"]
    stage_file, stage_line, stage = stages[gid]
    source = "HIT" if row["cache_status"] == "HIT" else stage["backend_id"]
    ns = ("semantic_overlap_lookup_start_elapsed_ns", "semantic_overlap_lookup_done_elapsed_ns", "semantic_overlap_do_start_elapsed_ns", "semantic_overlap_do_return_elapsed_ns", "semantic_overlap_cancel_requested_elapsed_ns", "semantic_overlap_response_close_elapsed_ns", "semantic_overlap_work_released_elapsed_ns", "request_execution_cleanup_start_elapsed_ns", "request_execution_cleanup_done_elapsed_ns", "request_execution_cleanup_ns", "first_visible_ttft_ns")
    scalars = ("semantic_query_ms", "semantic_reason", "semantic_sync_budget_ms", "semantic_timeout", "semantic_failure_open", "semantic_busy_skip", "semantic_overlap_do_calls", "semantic_overlap_returned_status", "semantic_overlap_do_error", "request_execution_selected_outcome", "request_execution_lookup_abandoned", "request_execution_lookup_joined", "request_execution_discarded_lookup_hit", "gateway_dispatch_started_elapsed_ms", "cache_status", "backend_id")
    m = {"raw_file": str(RUN / "raw/G.jsonl"), "raw_line": line,
         "gateway_log_file": str(RUN / "logs/G-gateway.log"), "gateway_log_line": logline,
         "client_request_id": row["request_id"], "gateway_request_id": gid,
         "sequence": row["sequence"], "cohort": row["cohort"], "source": source,
         "client_ttft_ms": row["ttft_ms"], "client_headers_elapsed_ms": (row["headers_perf_ns"]-row["start_perf_ns"])/1e6,
         "client_tpot_ms": row["tpot_ms"], "over_engineering_target": row["ttft_ms"] > threshold,
         "gateway_scalars": {k: log.get(k) for k in (*ns, *scalars)},
         "semantic_reason": log.get("semantic_reason", "UNKNOWN"),
         "lookup_span_ms": (log["semantic_overlap_lookup_done_elapsed_ns"]-log["semantic_overlap_lookup_start_elapsed_ns"])/1e6,
         "backend_log_file": stage_file, "backend_log_line": stage_line,
         "backend_status": stage["status"], "backend_first_content_elapsed_ms": stage.get("first_content_elapsed_ms"),
         "backend_queue_wall_ms": stage.get("queue_wall_ms"),
         "gateway_dispatch_started_elapsed_ms": log.get("gateway_dispatch_started_elapsed_ms")}
    headers = log.get("semantic_overlap_do_return_elapsed_ns")
    done = log["semantic_overlap_lookup_done_elapsed_ns"]
    m["lookup_wait_after_headers_ms"] = max(0, (done-headers)/1e6) if headers is not None else None
    content = log.get("first_visible_ttft_ns")
    m["lookup_done_to_gateway_content_ms"] = (content-done)/1e6 if content is not None else None
    cancel = log.get("semantic_overlap_cancel_requested_elapsed_ns")
    release = log.get("semantic_overlap_work_released_elapsed_ns")
    m["cache_selected_to_release_ms"] = (release-cancel)/1e6 if release is not None and cancel is not None else None
    measurements.append(m)

over = [r for r in measurements if r["over_engineering_target"]]
groups = {"all": measurements, "over_target": over, "over_target_HIT": [r for r in over if r["source"] == "HIT"],
          "over_target_fast": [r for r in over if r["source"] in ("mock-1", "mock-2")],
          "over_target_slow": [r for r in over if r["source"] in ("mock-3", "mock-4")],
          "all_timeout": [r for r in measurements if r["semantic_reason"] == "timeout"]}
g_p99 = quantile([r["client_ttft_ms"] for r in measurements], .99)
non_slow = [r for r in measurements if r["source"] in ("HIT", "mock-1", "mock-2") and r["over_engineering_target"]]
zero_non_slow = quantile([0 if r in non_slow else r["client_ttft_ms"] for r in measurements], .99)
result = {"scope": "Current attempt-02 only; engineering four-Mock60s not formal two-Mock qualification",
          "threshold_ms": threshold, "D_n": len(raw_d), "G_n": len(raw_g),
          "groups": {k: summarize(v) for k, v in groups.items()},
          "G_p99_ms": g_p99, "fixed_denominator_all23_non_slow_overline_TTFT_zero_P99_ms": zero_non_slow,
          "fixed_denominator_all23_zero_P99_reduction": 1-zero_non_slow/g_p99,
          "all_request_reason_counts": dict(collections.Counter(r["semantic_reason"] for r in measurements)),
          "G_own_p99_tail_source": dict(collections.Counter(r["source"] for r in measurements if r["client_ttft_ms"] >= g_p99)),
          "lookup_over400": summarize([r for r in measurements if r["lookup_span_ms"] > 400]),
          "fixed_denominator_all23_plus_timeout_TTFT_zero_P99_ms": quantile([0 if r in non_slow or r["semantic_reason"] == "timeout" else r["client_ttft_ms"] for r in measurements], .99),
          "overline23_details": non_slow,
          "timeout_details": groups["all_timeout"],
          "inputs_sha256": {str(p): hashlib.sha256(p.read_bytes()).hexdigest() for p in [RUN / "raw/D.jsonl", RUN / "raw/G.jsonl", RUN / "logs/G-gateway.log", *[RUN/f"logs/G-mock-{i}.log" for i in range(1,5)], RUN/"G0.json"]}}
(OUT / "actual-measurements.json").write_text(json.dumps(result, ensure_ascii=False, indent=2)+"\n", encoding="utf-8")
print(json.dumps({k: v for k, v in result.items() if k not in ("overline23_details", "timeout_details", "inputs_sha256")}, ensure_ascii=False, indent=2))
print(json.dumps([{k: r[k] for k in ("raw_line", "gateway_log_line", "sequence", "source", "client_ttft_ms", "semantic_reason", "lookup_span_ms", "lookup_wait_after_headers_ms", "lookup_done_to_gateway_content_ms", "cache_selected_to_release_ms", "backend_first_content_elapsed_ms", "backend_queue_wall_ms")} for r in non_slow], ensure_ascii=False))
