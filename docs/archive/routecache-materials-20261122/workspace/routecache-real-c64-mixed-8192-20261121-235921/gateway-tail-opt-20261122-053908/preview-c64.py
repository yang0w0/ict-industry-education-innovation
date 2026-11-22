import json
from collections import Counter
from pathlib import Path
from statistics import median


def records(file):
    with Path(file).open(encoding="utf-8", errors="replace") as stream:
        for line in stream:
            try:
                yield json.loads(line)
            except json.JSONDecodeError:
                continue


g = Path("gateway")
native = []
for row in records(g / "aiperf/profile_export.jsonl"):
    meta = row["metadata"]
    headers = {k.lower(): v for k, v in ((row.get("trace_data") or {}).get("response_headers") or {}).items()}
    if "x-request-id" not in headers:
        continue
    native.append((meta["request_start_ns"], headers["x-request-id"], headers.get("x-cache-layer", "origin")))
t0 = min(r[0] for r in native)
window = {rid: layer for start, rid, layer in native if start < t0 + 40_000_000_000}
rank = {}
phases = {name: Counter() for name in ('embedding','vector','rerank')}
rank_wall = []
reasons = Counter()
for row in records(g / "gateway.log"):
    rid = row.get("request_id")
    if rid not in window or rid in rank or "cache_outcome" not in row:
        continue
    observation = row.get("semantic_observation") or {}
    rank[rid] = observation.get("rerank") or {}
    if row.get("semantic_reason"):
        reasons[row["semantic_reason"]] += 1
        if row["semantic_reason"] == "timeout":
            for name, status in phases.items():
                status[(observation.get(name) or {}).get("status") or "unobserved"] += 1
    if rank[rid].get("status") == "completed" and rank[rid].get("work_ns"):
        rank_wall.append(rank[rid]["work_ns"] / 1e6)
status = Counter(r["status"] for r in rank.values() if r.get("status"))
documents = Counter(r["documents"] for r in rank.values() if r.get("documents"))
caller = [r["caller_ns"] / 1e6 for r in rank.values() if r.get("caller_ns")]
gate = [r["gate_wait_ns"] / 1e6 for r in rank.values() if r.get("gate_wait_ns")]
print(json.dumps({"issue_span_seen_s": (max(r[0] for r in native) - t0) / 1e9,
                  "first40_joined": len(rank), "first40_layers": Counter(window.values()),
                  "first40_semantic_reasons": reasons, "first40_rerank": status, "documents": documents,
                  "l3_timeout_phase_status": phases, "completed_rerank_rpc_p50_ms": median(rank_wall) if rank_wall else None,
                  "rerank_caller_median_ms": median(caller) if caller else None,
                  "rerank_gate_median_ms": median(gate) if gate else None}, indent=2))
