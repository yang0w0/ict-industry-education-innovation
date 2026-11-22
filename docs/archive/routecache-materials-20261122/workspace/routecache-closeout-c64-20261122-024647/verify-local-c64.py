import csv
import json
from collections import Counter
from pathlib import Path
import sys


def read(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def verify(run, reference):
    plan = read(run / "plan.json")
    original = read(reference / "plan.json")
    for key in ("mock", "c", "seed", "count", "model_sha256"):
        assert plan[key] == original[key], (run.name, key)
    for key in ("requests.jsonl", "fixture.json", "truth.json", "mock.exe"):
        assert plan["sha256"][key] == original["sha256"][key], (run.name, key)
    results = read(run / "comparison.json")
    direct, gateway = (results[arm] for arm in ("direct", "gateway"))
    expected = {row["id"]: row for row in read(run / "truth.json")["measured"]}
    hard_negatives = {}
    false_replays = 0
    for arm, metrics in (("direct", direct), ("gateway", gateway)):
        assert metrics["native_exit"] == 0 and metrics["native_raw_observed"] == 1536, (run.name, arm)
        assert metrics["confirmed_correct"] == 1536 and metrics["errors"] == {}, (run.name, arm)
        with (run / arm / "requests-verified.csv").open(encoding="utf-8-sig", newline="") as input_file:
            rows = list(csv.DictReader(input_file))
        assert len(rows) == len(expected) == 1536 and set(expected) == {row["id"] for row in rows}
        for row in rows:
            assert row["correct"] == "True" and row["end_complete"] == "True" and row["status"] == "200", row["id"]
            if arm != "gateway":
                continue
            kind = expected[row["id"]]
            hit = row["cache_layer"] in ("L1", "L2", "L3")
            false_replays += int(hit and row["correct"] != "True")
            if kind["kind"] != "semantic":
                subgroup = kind.get("subgroup", "cold")
                count = hard_negatives.setdefault(subgroup, {"requests": 0, "hits": 0, "bad": 0})
                count["requests"] += 1
                count["hits"] += int(hit)
                count["bad"] += int(row["correct"] != "True")
                assert not hit and int(row["mock_completed"]) == 1, row["id"]

    if run.name == "unseen-materials":
        assert {g: c["requests"] for g, c in hard_negatives.items()} == read(run / "dataset-freeze.json")["negative_groups"]
    before = read(run / "gateway/cache-before.json")
    after = read(run / "gateway/cache-after.json")
    a, z = before["semantic_l3"], after["semantic_l3"]
    assert a["stores"] == 48 and z["false_positives"] == 0 and false_replays == 0, run.name
    before_nodes = {node["node_id"]: node for node in read(run / "gateway/nodes-before.json")}
    after_nodes = {node["node_id"]: node for node in read(run / "gateway/nodes-after.json")}
    completed = {node: values["completed"] - before_nodes[node]["completed"] for node, values in after_nodes.items()}
    failed = {node: values["failed"] - before_nodes[node]["failed"] for node, values in after_nodes.items()}
    assert sum(completed.values()) == gateway["origin_completed"]
    assert min(failed.values()) == max(failed.values()) == 0

    samples = [json.loads(line) for line in (run / "gateway/breaker-samples.jsonl").read_text(encoding="utf-8").splitlines()]
    assert len(samples) > 10 and all(len(x.get("instances", [])) == 4 for x in samples)
    assert max(y["time"] - x["time"] for x, y in zip(samples, samples[1:])) < 2
    opens = Counter(n["id"] for s in samples for n in s["instances"] if n["breaker"] != "closed" or not n["healthy"])
    assert not opens, (run.name, opens)
    shares = {node: 100 * count / sum(completed.values()) for node, count in completed.items()}

    p50 = [side["native_ttft_ms"]["p50"] for side in (direct, gateway)]
    p99 = [side["native_ttft_ms"]["p99"] for side in (direct, gateway)]
    rps = [side["native_throughput_rps"] for side in (direct, gateway)]
    hits, requests = gateway["semantic"]["cache"].get("L3", 0), gateway["semantic"]["requests"]
    return {
        "comparison": str(run / "comparison.json"),
        "gateway_sha256": plan["sha256"]["gateway.exe"],
        "embedding_sidecar_sha256": (run / "embedding-sidecar.sha256").read_text(encoding="utf-8-sig").strip(),
        "confirmed_correct": [direct["confirmed_correct"], gateway["confirmed_correct"]],
        "errors": [direct["errors"], gateway["errors"]],
        "false_positives": z["false_positives"],
        "hard_negatives": hard_negatives,
        "breaker_samples": len(samples),
        "outlier_ejections_observed": len(opens),
        "gateway_origin_requests_by_node": completed,
        "gateway_origin_shares_pct": shares,
        "gateway_origin_failed_by_node": failed,
        "l3_hits": hits,
        "l3_rewrites": requests,
        "l3_rewrite_hit_rate_pct": 100 * hits / requests,
        "lookups": z["lookups"] - a["lookups"],
        "embedding_rpc": z["rpc"]["lookup"]["embedding"] - a["rpc"]["lookup"]["embedding"],
        "hnsw_rpc": z["rpc"]["lookup"]["vector_search"] - a["rpc"]["lookup"]["vector_search"],
        "rerank_rpc": z["rpc"]["lookup"]["rerank"] - a["rpc"]["lookup"]["rerank"],
        "l3_timeouts": z["timeouts"] - a["timeouts"],
        "l3_breaker_skips": z["skips"]["breaker_open"] - a["skips"]["breaker_open"],
        "l3_query_p95_ms": z["query_p95_ms"],
        "l1_admissions": after["l1_admissions"],
        "l1_rejections": after["l1_rejected"],
        "ttft_p50_ms": p50,
        "ttft_p99_ms": p99,
        "throughput_rps": rps,
        "ttft_p50_change_pct": 100 * (p50[1] / p50[0] - 1),
        "ttft_p99_change_pct": 100 * (p99[1] / p99[0] - 1),
        "throughput_change_pct": 100 * (rps[1] / rps[0] - 1),
    }


root, baseline = map(Path, sys.argv[1:])
domains = ("original-final", "unseen-materials")
verified = {domain: verify(root / domain, baseline / domain) for domain in domains}
assert len({r["gateway_sha256"] for r in verified.values()}) == 1
assert len({r["embedding_sidecar_sha256"] for r in verified.values()}) == 1
for result in verified.values():
    result["ttft_p99_gate_passed"] = result["ttft_p99_change_pct"] <= -30
report = json.dumps(verified, indent=2, ensure_ascii=False)
(root / "audit-verification.json").write_text(report + "\n", encoding="utf-8")
print(report)
assert all(r["ttft_p99_gate_passed"] for r in verified.values())
