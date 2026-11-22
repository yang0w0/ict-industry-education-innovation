
import hashlib
import json
import math
import statistics
from pathlib import Path

root = Path.cwd()
e2e = root / "end-to-end"

def read(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))

def dist(samples):
    values = sorted(samples)
    if not values:
        return {"n": 0}
    return dict(n=len(values), mean=statistics.fmean(values), p50=statistics.median(values),
                p95=values[math.ceil(.95*len(values))-1], p99=values[math.ceil(.99*len(values))-1],
                max=values[-1])

def phase(logs, rows, key):
    observed = [logs[x["request_id"]].get("semantic_observation",{}).get("rerank",{}) for x in rows]
    return dist([r[key]/1e6 for r in observed if r.get(key) is not None])

def arm_result(name, summary, experiment):
    path = experiment/"runs"/name
    logs = {}
    selected = []
    for line in (path/"gateway.log").read_text(encoding="utf-8").splitlines():
        if "semantic_rerank_slots_selected" in line:
            selected.append(line)
        if line.startswith("{"):
            item = json.loads(line)
            if item.get("msg")=="request":
                logs[item["request_id"]]=item
    rows = read(path/"requests-audited.json")
    good = [r for r in rows if r["success"]]
    hits = [r for r in good if r["cache_layer"]=="L3"]
    scope = sorted(rows,key=lambda row:row["start_perf_ns"])[:summary["concurrency"]]
    opening = {r["request_id"] for r in scope}
    observed_pool = [logs[r["request_id"]].get("semantic_observation",{}).get("rerank_pool") for r in good]
    ps = [p["used"] for p in observed_pool if p is not None]
    inventory = read(path/"native-slot-count.json")["count"]
    assert summary["concurrency"] == summary["audit"]["peak_client_inflight"]
    assert len(selected)==1 and f"native_slots={inventory} selected_slots={inventory}" in selected[0]
    assert summary["slots"]==inventory
    assert all(n["queue_threshold"]==0 for n in read(path/"nodes-before.json"))
    assert all(r["stage"]["queue_wall_ms"]==0 for r in rows if r["stage"])
    assert summary["audit"]["complete_input_prefix"]==1 and summary["audit"]["cohort_count_difference"]<=1
    return dict(
        requests=len(rows), successes=len(good), errors=summary["errors"], status=summary["status"],
        concurrency=summary["concurrency"], slot_selection=selected[0], actual_reranker_slots=inventory,
        native_observed_peak_reserved=max(ps) if ps else None, batch_tokens=summary["batch"],
        window=summary["window_seconds"], receive_window_seconds=summary["timings"]["receive_span_seconds"],
        successful_rps=summary["success_rps_receive_span"], ttft=dist([r["ttft_ms"] for r in good]),
        semantic_rewrites=summary["cohort_counts"]["REPEAT"], new_requests=summary["cohort_counts"]["NEW"],
        l3_hits=len(hits), correct_l3_hits=summary["correct_l3_hits"],
        l3_hit_ttft=dist([r["ttft_ms"] for r in hits]), wrong_answers=summary["audit"]["truth_answer_mismatch"],
        new_reuse=summary["audit"]["new_reused"],
        rerank_caller_ms=phase(logs,good,"caller_ns"), rerank_l3_hit_caller_ms=phase(logs,hits,"caller_ns"),
        rerank_gate_ms=phase(logs,good,"gate_wait_ns"), rerank_rpc_ms=phase(logs,good,"work_ns"),
        opening_l3_hit_ttft=dist([r["ttft_ms"] for r in hits if r["request_id"] in opening]),
        opening_rerank_caller_ms=phase(logs,scope,"caller_ns"),
        cache_paths=summary["cache_paths"], audit=summary["audit"]
    ), rows

scope = read(e2e/"manifest.json")
assert read(e2e/"closed.json")["lease_released"]
gateway = hashlib.sha256((root/"gateway.exe").read_bytes()).hexdigest()
assert gateway == scope["gateway_sha256"]
assert len(set(scope["config_sha256"].values()))==1
summary = read(e2e/"results.json")
stats = {}
rows = {}
for name, value in summary.items():
    stats[name], rows[name] = arm_result(name,value,e2e)

a,b = (dict((r["sequence"],r) for r in rows[name]) for name in ("shared16-c128","native256-c128"))
paired = sorted(a.keys() & b.keys())
assert all(a[i]["oracle_request_sha256"]==b[i]["oracle_request_sha256"] for i in paired)
screen = read(root/"screen.json")
screen_short = {name:dict(
    native_slots=result["settings"].get("actual_slots"), batch_tokens=result["settings"]["batch"],
    c64=result.get("64"), c128=result.get("128"), ranking_disagreements=result.get("ranking_disagreements"),
    error=result.get("error")
) for name,result in screen.items()}
result = dict(gateway_sha256=gateway, reranker_mode="ROUTECACHE_RERANK_AUTO_SLOTS=native",
              selected_native_slots=256, embedding_gateway_limit=16,
              configured_max_semantic_workflows=256,
              rerank_batch_tokens=1024, tokens_per_slot=256, direct_rerank_screen=screen_short,
              arm_results=stats,
              c128_same_input_prefix=dict(n=len(paired),
                  shared16_ttft_ms=dist([a[i]["ttft_ms"] for i in paired if a[i]["success"]]),
                  native256_ttft_ms=dist([b[i]["ttft_ms"] for i in paired if b[i]["success"]])),
              go_test=(root/"go-test.log").read_text(encoding="utf-8-sig").strip())
tuning = root/"tuning"
if (tuning/"results.json").exists():
    screens = {}
    audited = {}
    assert read(tuning/"closed.json")["lease_released"]
    proof = read(tuning/"manifest.json")
    assert proof["gateway_sha256"] == gateway
    assert len(set(proof["config_sha256"].values()))==1
    for name, value in read(tuning/"results.json").items():
        screens[name], audited[name] = arm_result(name,value,tuning)
    keys = [{r["sequence"]:r["oracle_request_sha256"] for r in rows} for rows in audited.values()]
    assert all(key==keys[0] and len(key)==512 for key in keys)
    result["tuning_c128_512_request_arms"] = screens
    for arm,s in screens.items():
        print("tuning", arm, {k:s[k] for k in ("requests","errors","status","successful_rps","ttft","l3_hits","l3_hit_ttft","wrong_answers","new_reuse","rerank_caller_ms","opening_rerank_caller_ms")})
final = root/"final-profile"
if (final/"results.json").exists():
    name = "native256-c128-final"
    source = read(final/"results.json")[name]
    proof = read(final/"manifest.json")
    assert proof["gateway_sha256"] == gateway
    assert read(final/"closed.json")["lease_released"]
    chosen, _ = arm_result(name,source,final)
    observation = read(final/"runs"/name/"cache-after.json")["body"]["semantic_l3"]["stage"]
    assert observation["speculation_started"] == 0
    chosen["speculative_reranks"] = observation["speculation_started"]
    result["selected_profile_c128_60_second_independent_run"] = chosen
    if chosen["status"] == "PASS":
        profile = dict(
            description="Local native 256-slot rerank with 512-token batches",
            gateway_binary=str(root/"gateway.exe"), gateway_sha256=gateway,
            gateway_env={"ROUTECACHE_RERANK_AUTO_SLOTS":"native","ROUTECACHE_RERANK_NO_SPECULATION":"1"},
            gateway_config=str(final/"configs"/f"{name}.json"),
            reranker=read(final/"runtimes"/f"{name}.json"),
            embedding_gateway_limit=16, semantic_workflow_limit=256,
            measured_profile=chosen,
        )
        (root/"selected-profile.json").write_text(json.dumps(profile,indent=2)+"\n",encoding="utf-8")
    print("selected", {k:chosen[k] for k in ("requests","errors","status","successful_rps","ttft",
        "l3_hits","l3_hit_ttft","wrong_answers","new_reuse","rerank_caller_ms","rerank_gate_ms",
        "rerank_rpc_ms","opening_rerank_caller_ms","native_observed_peak_reserved")})
(root/"validation.json").write_text(json.dumps(result,indent=2)+"\n",encoding="utf-8")
for arm,s in stats.items():
    print(arm, {k:s[k] for k in ("requests","errors","status","native_observed_peak_reserved",
                                 "successful_rps","ttft","l3_hits","l3_hit_ttft","wrong_answers","new_reuse",
                                 "rerank_caller_ms","rerank_l3_hit_caller_ms","rerank_gate_ms","rerank_rpc_ms",
                                 "opening_l3_hit_ttft","opening_rerank_caller_ms")})
