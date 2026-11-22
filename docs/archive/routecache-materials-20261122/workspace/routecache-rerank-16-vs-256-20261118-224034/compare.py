
import hashlib
import json
import math
import statistics
from pathlib import Path

root = Path.cwd()


def read(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def dist(values):
    samples=sorted(x for x in values if x is not None)
    n=len(samples)
    if not n:
        return {"n":0}
    return dict(n=n,mean=statistics.fmean(samples),p50=statistics.median(samples),
                p95=samples[math.ceil(.95*n)-1],p99=samples[math.ceil(.99*n)-1],max=samples[-1])


def stages(logs, rows):
    obs=[logs[r["request_id"]].get("semantic_observation",{}).get("rerank",{})
         for r in rows]
    def ns(field):
        return dist(o[field]/1e6 for o in obs if o.get(field) is not None)
    return dict(caller_ms=ns("caller_ns"),gateway_slot_wait_ms=ns("gate_wait_ns"),
                observed_rpc_work_ms=ns("work_ns"))


m=read(root/"manifest.json")
assert hashlib.sha256((root/"gateway.exe").read_bytes()).hexdigest()==m["gateway_sha256"]
assert read(root/"closed.json")["lease_released"]
assert len(set(m["config_sha256"].values()))==1
result = dict(
    gateway_sha256=m["gateway_sha256"], aiperf_version=m["aiperf_version"],
    order=[a["name"] for a in m["arms"]], concurrency=128, send_seconds_per_arm=60,
    setup="Four matching Mock backends; zero queue delay; 50/50 interleaved semantic rewrites and new requests.",
    embed_gateway_limit=16, vector_search_gateway_limit=16, reranker_batch_tokens=512,
    quantile="Nearest rank on audited request timings. Native AIPerf metrics in each run folder.",
    arms={}
)
rows_by_arm={}
summaries=read(root/"results.json")
for arm in m["arms"]:
    name=arm["name"]
    scope=root/"runs"/name
    summary=summaries[name]
    cfg=read(root/"configs"/f"{name}.json")
    assert cfg["cache"]["l3"]["vector_store"]["search_concurrency"]==16
    assert cfg["cache"]["l3"]["max_concurrent_queries"]==16
    native=read(scope/"aiperf/profile_export_aiperf.json")
    assert native["is_complete"]
    assert native["request_count"]["avg"]==summary["requests"]
    assert summary["audit"]["peak_client_inflight"]==128
    assert summary["audit"]["complete_input_prefix"]==1
    assert summary["audit"]["cohort_count_difference"]<=1
    assert summary["timings"]["receive_span_seconds"]>=60
    assert summary["requests"]<arm["limit"]
    assert all(n["queue_threshold"]==0 for n in read(scope/"nodes-before.json"))
    assert read(scope/"native-slot-count.json")["count"]==arm["slots"]
    state=read(scope/"cache-after.json")["body"]["semantic_l3"]
    if arm["no_speculative_rerank"]:
        assert state["stage"]["speculation_started"]==0
    rows=sorted(read(scope/"requests-audited.json"),key=lambda r:r["start_perf_ns"])
    rows_by_arm[name]={r["sequence"]:r for r in rows}
    assert len(rows_by_arm[name])==len(rows)==summary["requests"]
    launch=rows[0]["start_perf_ns"]
    assert 0 < summary["timings"]["request_dispatch_span_seconds"] <= 60.2
    good=[r for r in rows if r["success"]]
    hits=[r for r in good if r["cache_layer"]=="L3"]
    post=[r for r in good if r["start_perf_ns"]-launch>=1_000_000_000]
    tail_open=[r for r in rows[:128] if r["success"]]
    logs={}
    start_info=[]
    for line in (scope/"gateway.log").open(encoding="utf-8"):
        if "semantic_rerank_slots_selected" in line:
            start_info.append(line.strip())
        if line.startswith("{"):
            log=json.loads(line)
            if log.get("msg")=="request":
                logs[log["request_id"]]=log
    assert len(start_info)==1 and f'native_slots={arm["slots"]} selected_slots={arm["slots"]}' in start_info[0]
    workflow_pool=[logs[r["request_id"]].get("semantic_observation",{}).get("rerank_pool") for r in good]
    result["arms"][name]=dict(
        service_slots=arm["slots"], mode_switch=arm["mode_switch"], speculative_rerank=not arm["no_speculative_rerank"],
        gateway_slot_selection=start_info[0],
        peak_observed_gateway_reserved_slots=max((x["used"] for x in workflow_pool if x), default=None),
        status=summary["status"], success=summary["successes"], failed=summary["errors"], cancelled=summary["cancelled"],
        rewrites=summary["cohort_counts"]["REPEAT"], new=summary["cohort_counts"]["NEW"],
        l3_hits=len(hits), correct_l3_hits=summary["correct_l3_hits"],
        l3_hit_pct_among_rewrites=100*len(hits)/summary["cohort_counts"]["REPEAT"],
        wrong_answers=summary["audit"]["truth_answer_mismatch"], new_reuse=summary["audit"]["new_reused"],
        actual_rerank_lookup_rpc_attempts=state["rpc"]["lookup"]["rerank"],
        speculative_rerank_started=state["stage"]["speculation_started"],
        benchmark_seconds=summary["native_benchmark_seconds"],
        successful_rps=summary["success_rps_receive_span"], dispatch_span_seconds=summary["timings"]["request_dispatch_span_seconds"],
        ttft_ms=dist(r["ttft_ms"] for r in good), ttft_l3_ms=dist(r["ttft_ms"] for r in hits),
        latency_ms=dist(r["latency_ms"] for r in good), tpot_ms_per_mock_work_unit=dist(r["tpot_ms"] for r in good),
        tpot_origin_ms_per_mock_work_unit=dist(r["tpot_ms"] for r in good if r["origin"]),
        rerank=stages(logs,good), opening_rerank=stages(logs,tail_open), after_first_second_rerank=stages(logs,post),
        opening_l3_ttft_ms=dist(r["ttft_ms"] for r in tail_open if r["cache_layer"]=="L3"),
        after_first_second_l3_ttft_ms=dist(r["ttft_ms"] for r in post if r["cache_layer"]=="L3"),
        native_aiperf_ttft=native["time_to_first_token"], audit=summary["audit"]
    )
original,candidate=(rows_by_arm[n] for n in ("shared16-c128","native256-c128-final"))
common=original.keys()&candidate.keys()
assert common==set(range(len(common)))
assert all(original[i]["oracle_request_sha256"]==candidate[i]["oracle_request_sha256"] for i in common)
result["common_input_prefix"]=dict(
    requests=len(common),baseline_ttft_ms=dist(original[i]["ttft_ms"] for i in common if original[i]["success"]),
    native256_ttft_ms=dist(candidate[i]["ttft_ms"] for i in common if candidate[i]["success"])
)
(root/"comparison.json").write_text(json.dumps(result,indent=2)+"\n",encoding="utf-8")
for name,row in result["arms"].items():
    print(name, json.dumps({k:row[k] for k in (
        "status","success","failed","cancelled","rewrites","new","l3_hits","correct_l3_hits","wrong_answers","new_reuse",
        "l3_hit_pct_among_rewrites","benchmark_seconds","successful_rps","ttft_ms","ttft_l3_ms","latency_ms",
        "rerank","opening_rerank","after_first_second_rerank","opening_l3_ttft_ms","after_first_second_l3_ttft_ms",
        "tpot_origin_ms_per_mock_work_unit","tpot_ms_per_mock_work_unit",
        "actual_rerank_lookup_rpc_attempts","peak_observed_gateway_reserved_slots"
    )}))
print("common input", json.dumps(result["common_input_prefix"]))
