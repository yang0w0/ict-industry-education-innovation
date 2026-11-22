"""Read-only D16/D24 diagnostics; no service or HTTP calls."""
import base64
import collections
import csv
import gzip
import hashlib
import json
import math
from pathlib import Path
import statistics
import time

ROOT = Path(__file__).resolve().parent


def ident(p):
    b = p.read_bytes()
    return {"path": str(p), "bytes": len(b), "sha256": hashlib.sha256(b).hexdigest()}


def stat(values):
    xs = sorted(values)
    return {"n": len(xs), "min": xs[0], "p50": xs[math.ceil(.5*len(xs))-1],
            "p95": xs[math.ceil(.95*len(xs))-1], "p99": xs[math.ceil(.99*len(xs))-1],
            "max": xs[-1], "mean": statistics.mean(xs)}


def ledger(group):
    run = ROOT.parents[1] / group / "run"
    plan = json.loads((run / "frozen-plan.json").read_text(encoding="utf-8"))
    summary = json.loads((run / "summary.json").read_text(encoding="utf-8"))
    status = json.loads((run / "mock-status-before.json").read_text(encoding="utf-8"))
    assert summary["exploration_complete"] and summary["first_failure"] is None
    assert status["rng_seed"] == 2026103103 and status["max_inflight"] == 200
    folder = run / "formal"
    with (folder / "requests.csv").open(encoding="utf-8-sig", newline="") as f:
        csv_rows = list(csv.DictReader(f))
    by = {(c["run_id"], int(c["trace_index"]), int(c["index"])): c for c in csv_rows}
    trace = {x["i"]: x for x in map(json.loads, (run / "formal-trace.jsonl").read_text(encoding="utf-8").splitlines())}
    rows = []
    with gzip.open(folder / "responses.jsonl.gz", "rt", encoding="utf-8") as f:
        for line in f:
            raw = json.loads(line)
            k = (raw["run_id"], raw["trace_index"], raw["index"])
            c = by[k]
            assert c["terminal_class"] == "success" and c["status_code"] == "200" and c["response_complete"] == "true"
            entity = base64.b64decode(raw["response_entity_base64"], validate=True)
            body = base64.b64decode(raw["request_body_base64"], validate=True)
            assert hashlib.sha256(entity).hexdigest() == raw["response_entity_sha256"]
            assert hashlib.sha256(body).hexdigest() == raw["request_body_sha256"]
            req = json.loads(body)
            header = {a.lower(): b for a,b in raw["response_headers_redacted"].items()}["x-mock-stage-timing"][0]
            stage = dict(part.split("=", 1) for part in header.split(";"))
            assert stage["contract"] == "mock_stage_v1"
            data = [x[6:] for x in entity.decode("utf-8").replace("\r\n", "\n").splitlines() if x.startswith("data: ")]
            assert data.count("[DONE]") == 1 and data[-1] == "[DONE]"
            events = [json.loads(x) for x in data[:-1]]
            diagnostics = [e["mock_diagnostic"] for e in events if "mock_diagnostic" in e]
            assert len(diagnostics) == 1
            d = diagnostics[0]
            assert d["contract"] == "mock_decode_v1" and d["generation_complete"] and d["output_work_unit"] == "mock_output_work_unit"
            n = int(c["completion_tokens"])
            assert d["output_work_units"] == n
            unit_ms = d["decode_wall_ms"] / n
            assert abs(unit_ms - float(c["mock_decode_valid_ms_per_work_unit"])) < 1e-8
            assert req["max_tokens"] == 512 and req["temperature"] == 0 and req["stream"] is True
            r = {"trace_index": k[1], "kind": c["kind"], "planned_ms": trace[k[1]]["at_ms"],
                 "ttft_ms": int(c["first_content_elapsed_ns"])/1e6,
                 "window_tpot_ms": float(c["client_tpot_valid_ms"]), "backend_decode_wall_per_unit_ms": unit_ms,
                 "queue_ms": float(stage["queue_ms"]), "prefill_ms": float(stage["prefill_ms"]),
                 "frame_to_content_ms": (int(c["first_content_elapsed_ns"])-int(c["first_frame_elapsed_ns"]))/1e6,
                 "dispatch_lag_ms": int(c["dispatch_lag_ns"])/1e6,
                 "N": n, "single_user_no_prefix": len(req["messages"]) == 1 and req["messages"][0]["role"] == "user",
                 "grant_ns": int(c["dispatch_granted_elapsed_ns"]), "terminal_ns": int(c["terminal_elapsed_ns"])}
            rows.append(r)
    assert len(rows) == len(by) == plan["formal_count"]
    rows.sort(key=lambda r: r["trace_index"])
    model_logs = []
    for line in (run / "mock.log").read_text(encoding="utf-8").splitlines():
        at = line.find('{"event":"mock_request_stages"')
        if at >= 0:
            model_logs.append(json.loads(line[at:]))
    assert len(model_logs) == plan["warmup_count"] + plan["formal_count"]
    formal_logs = model_logs[plan["warmup_count"]:]
    assert collections.Counter(x["output_work_units"] for x in formal_logs) == collections.Counter(r["N"] for r in rows)
    assert all(x["status"] == "completed" for x in model_logs)
    rule_values = [x["queue_rule_ms"] for x in formal_logs]
    events = collections.Counter()
    for r in rows:
        assert r["terminal_ns"] >= r["grant_ns"]
        events[r["grant_ns"]] += 1
        events[r["terminal_ns"]] -= 1
    active = 0
    last = min(events)
    weights = collections.Counter()
    for t, delta in sorted(events.items()):
        if t > last:
            weights[active] += t-last
        active += delta
        last = t
    assert active == 0
    total = sum(weights.values())
    bins = []
    for start in range(0, 60000, 5000):
        subset = [r for r in rows if start <= r["planned_ms"] < start+5000]
        bins.append({"planned_start_ms": start, "n": len(subset),
                     "ttft_ms": stat([r["ttft_ms"] for r in subset]), "queue_ms": stat([r["queue_ms"] for r in subset]),
                     "backend_decode_ms_per_unit": stat([r["backend_decode_wall_per_unit_ms"] for r in subset]),
                     "decode_near_cap_proxy_fraction_ge31_2ms": sum(r["backend_decode_wall_per_unit_ms"]>=31.2 for r in subset)/len(subset)})
    resources = [json.loads(x)["resources"] for x in (run / "samples.jsonl").read_text(encoding="utf-8").splitlines()]
    cpu = collections.defaultdict(list)
    for s in resources:
        for p in s["processes"]:
            if p.get("cpu_percent_one_core") is not None:
                cpu[p["label"]].append(p["cpu_percent_one_core"])
    vals = {key: stat([r[key] for r in rows]) for key in ["ttft_ms", "window_tpot_ms", "backend_decode_wall_per_unit_ms", "queue_ms", "prefill_ms", "frame_to_content_ms", "dispatch_lag_ms", "N"]}
    novel = [r for r in rows if r["kind"] in ("novel", "new", "NEW")]
    assert len(novel)*2 == len(rows)
    vals["preregistered_NEW_window_tpot_ms"] = stat([r["window_tpot_ms"] for r in novel])
    names = ["frozen-plan.json", "mock-status-before.json", "summary.json", "mock.log", "samples.jsonl", "formal-trace.jsonl",
             "formal/requests.csv", "formal/responses.jsonl.gz", "formal/responses.jsonl.gz.index.jsonl", "formal/requests_control.json"]
    return {"group": group, "rps": plan["rps"], "formal_N": len(rows), "NEW_N": len(novel), "warmup_N": plan["warmup_count"],
            "full_success": True, "statistics": vals, "all_single_user_no_prefix": all(r["single_user_no_prefix"] for r in rows),
            "queue_rule_positive_request_count": sum(v>0 for v in rule_values),
            "queue_rule_at800ms_cap_request_count": sum(v==800 for v in rule_values),
            "backend_decode_near_cap_proxy_ge31_2ms_count": sum(r["backend_decode_wall_per_unit_ms"]>=31.2 for r in rows),
            "backend_decode_near_cap_proxy_ge31_2ms_fraction": sum(r["backend_decode_wall_per_unit_ms"]>=31.2 for r in rows)/len(rows),
            "exact_backend_decode_cap_time_fraction": None,
            "missing_observations": ["No periodic Mock inflight/waiting/status time series; only pre-run zero-load status and host/process resource snapshots. Cannot compute exact time fraction at decode4x cap."],
            "model_log_phase_partition": "First64 completion logs are warmup, then formal: phase clients completed/closed/exited before next starts. Formal N multiset matches. No per-request log ID pairing asserted.",
            "client_lifecycle_occupancy_proxy": {"interval_max": max(weights), "time_weighted_mean": sum(k*v for k,v in weights.items())/total,
                "fraction_lifecycle_concurrency_ge44": sum(v for k,v in weights.items() if k>=44)/total,
                "scope": "Same client controller grant-to-terminal intervals, includes HTTP prep/parse/evidence; upper-envelope proxy, not exact backend inflight or GPU utilization."},
            "planned_request_cohorts_5s": bins, "rows": rows,
            "resource_context": {"min_available_physical_bytes": min(s["host_available_physical_bytes"] for s in resources if s["host_available_physical_bytes"] is not None),
                "per_label_CPU_percent_one_core": {k: stat(v) for k,v in cpu.items()},
                "logical_peak_bytes": summary["resources"]["max_logical_bytes"], "scope": "Only Mock+client+runner/evidence; not Gateway/models/Qdrant co-resident qualification."},
            "protocol_metadata_caveat": "Frozen phase_policy prose incorrectly retains warmup8/formal24/I1..32. Explicit counts64+formal960/1440, trace, CSV and raw are used as actual facts; old file left unchanged. Correct next plan prose before execution.",
            "sources": [ident(run/name) for name in names]}


groups = [ledger("pds16"), ledger("pds24")]
low, high = groups
floor = 120+8*8
out = {"schema": "pd31_A_D_sensitivity_review_v1", "time_ns": time.time_ns(), "groups": groups,
       "recommendation": {"primary_RPS": 24, "primary_backends": 1, "server_max_inflight": 200, "client_concurrency": 128,
          "reason": "Both D-only rates complete with negligible arrival mismatch.24 is independently observed queued/load-sensitive;16 is lower-load reference. Freeze24 before firstO, retain16 and both original results; do not tune curves/seeds/output or change primary afterO.",
          "scope": "Single-Mock independent protocol, not four-node routing improvement; existing600s x3 D/O still required. Formal semantic-unique corpus differs from finite curated calibration and must be frozen before firstO.",
          "D16_ideal_TTFT_reduction_bound": {"per_NEW_floor_ms": floor, "observed_calibration_D_p99_ms": low["statistics"]["ttft_ms"]["p99"],
             "optimistic_fraction": 1-floor/low["statistics"]["ttft_ms"]["p99"],
             "conditions": "Same base120/tpot8, minimumN20, firstcontent8 units, single-user no reusableprefix,50%true uncachedNEW; no errors or rejecting tails. If messages/prefix/parameters change recompute, not general theorem."},
          "D24_no_performance_gain_claim": "High pressure provides a meaningful independent load point; source correctness/real hit rate and O resource/latency remain unmeasured. Decode near-cap proxy is not exact capped-time evidence, and cache offload may moveNEW out of pressure.",
          "budget": "D-only60s retained~4.7/6.8MB, not an O DB/model memory upper bound. Re-estimate new full stack/data/native costs and floors before formal batches."},
       "A_new_HTTP_or_Go_tests": 0, "production_edits": 0,
       "script": ident(Path(__file__))}
path = ROOT / "D-sensitivity-review.json"
with path.open("x", encoding="utf-8") as f:
    json.dump(out, f, ensure_ascii=False, indent=2)
    f.write("\n")
print(json.dumps({"receipt": ident(path), "groups": [{k:g[k] for k in ["group", "statistics", "queue_rule_positive_request_count", "queue_rule_at800ms_cap_request_count", "backend_decode_near_cap_proxy_ge31_2ms_fraction", "client_lifecycle_occupancy_proxy"]} for g in groups], "recommendation": out["recommendation"]}, ensure_ascii=False))
