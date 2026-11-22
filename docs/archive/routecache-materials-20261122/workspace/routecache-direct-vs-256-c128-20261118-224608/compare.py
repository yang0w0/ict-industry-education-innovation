
import hashlib
import json
import statistics
import math
from pathlib import Path


def read(path):
    return json.loads(Path(path).read_text(encoding="utf-8-sig"))


def stats(values):
    rows=sorted(x for x in values if x is not None)
    if not rows:
        return {"n":0}
    return dict(n=len(rows),mean=statistics.fmean(rows),p50=statistics.median(rows),
                p95=rows[math.ceil(.95*len(rows))-1],p99=rows[math.ceil(.99*len(rows))-1],max=rows[-1])


m=read("manifest.json")
summary=read("results.json")
assert m["aiperf_version"]=="0.13.0"
assert hashlib.sha256(Path("gateway.exe").read_bytes()).hexdigest()==m["gateway_sha256"]
assert read("closed.json")["lease_released"]
result=dict(order=[a["name"] for a in m["arms"]],concurrency=128,send_seconds_per_arm=60,
            gateway_sha256=m["gateway_sha256"],
            setup="AIPerf native direct round robin vs local 256-slot gateway. Four equal zero-queue Mock backends, 50/50 semantic rewrites and new requests.")
audited={}
for a in m["arms"]:
    name=a["name"]
    direct=a["mode"]=="direct"
    scope=Path("runs")/name
    r=summary[name]
    receipt=read(scope/"receipt.json")
    native=read(scope/"aiperf/profile_export_aiperf.json")
    assert receipt["state"]=="complete" and native["is_complete"] and native["request_count"]["avg"]==r["requests"]
    processes=read(scope/"processes.json")
    assert sum(p["name"].startswith("mock-") for p in processes)==4
    gateways=[p for p in processes if p["name"]=="gateway" or p["name"]=="baseline"]
    assert len(gateways)==(0 if direct else 1)
    command=receipt["aiperf_command"]
    urls=[command[i+1] for i,arg in enumerate(command) if arg=="--url"]
    assert urls==([f"http://127.0.0.1:{p}" for p in (19401,19402,19403,19404)] if direct else ["http://127.0.0.1:19490"])
    assert command[command.index("--concurrency")+1]=="128"
    assert command[command.index("--benchmark-duration")+1]=="60"
    assert r["timings"]["receive_span_seconds"]>=60 and r["requests"] < a["limit"]
    assert r["audit"]["peak_client_inflight"]==128 and r["audit"]["complete_input_prefix"]==1
    assert r["audit"]["cohort_count_difference"]<=1
    assert all(node["queue_threshold"]==0 and node["tokens_range"]==[128,128]
               for node in read(scope/"nodes-before.json"))
    rows=read(scope/"requests-audited.json")
    assert len(rows)==r["requests"]
    audited[name]={row["sequence"]:row for row in rows}
    arm=dict(status=r["status"],requests=r["requests"],success=r["successes"],errors=r["errors"],cancelled=r["cancelled"],
             peak_wire_inflight=r["audit"]["peak_client_inflight"],peak_metadata_inflight=r["audit"]["metadata_epoch_peak"],
             metadata_over_limit_total_ms=r["audit"]["metadata_epoch_over_limit_total_ms"],
             benchmark_seconds=r["native_benchmark_seconds"],dispatch_span_seconds=r["timings"]["request_dispatch_span_seconds"],
             receive_seconds=r["timings"]["receive_span_seconds"],successful_rps=r["success_rps_receive_span"],
             native_aiperf_rps=r["native_request_rps"],rewrites=r["cohort_counts"]["REPEAT"],new=r["cohort_counts"]["NEW"],
             l3_hits=r["l3_hits"],correct_l3_hits=r["correct_l3_hits"],l3_hit_rate_all=r["l3_hit_rate_all"],
             l3_hit_rate_among_rewrites=r["l3_hit_among_repeat"],wrong_answers=r["audit"]["truth_answer_mismatch"],
             new_reuse=r["audit"]["new_reused"],all=r["all"],origin=r["origin"],cohorts=r["cohorts"],
             native_aiperf_ttft_ms=native["time_to_first_token"],nodes=r["nodes"],
             output_mock_units_per_second=r["output_work_units_per_second"])
    if not direct:
        assert read(scope/"native-slot-count.json")["count"]==256
        state=read(scope/"cache-after.json")["body"]["semantic_l3"]
        assert state["stage"]["speculation_started"]==0
        observations=[]
        measured_ids={row["request_id"] for row in rows if row["success"]}
        for line in (scope/"gateway.log").open(encoding="utf-8"):
            if line.startswith("{"):
                entry=json.loads(line)
                if entry.get("msg")=="request" and entry.get("request_id") in measured_ids:
                    rank=entry.get("semantic_observation",{}).get("rerank")
                    if rank:
                        observations.append(rank)
        arm.update(native_reranker_slots=256,reranker_batch_tokens=512,
                   l3_ttft_ms=r["cache_group"].get("HIT/L3",{}).get("ttft_ms"),
                   rerank_caller_ms=stats(o["caller_ns"]/1e6 for o in observations if o.get("caller_ns") is not None),
                   rerank_slot_wait_ms=stats(o["gate_wait_ns"]/1e6 for o in observations if o.get("gate_wait_ns") is not None))
    result[name]=arm

baseline,gateway=(audited[n] for n in ("direct-c128","native256-c128-final"))
common=baseline.keys()&gateway.keys()
assert common == set(range(len(common)))
assert all(baseline[i]["oracle_request_sha256"]==gateway[i]["oracle_request_sha256"] for i in common)
result["common_prefix"]=dict(requests=len(common),
    direct_ttft_ms=stats(baseline[i]["ttft_ms"] for i in common if baseline[i]["success"]),
    gateway_ttft_ms=stats(gateway[i]["ttft_ms"] for i in common if gateway[i]["success"]),
    direct_tpot_ms=stats(baseline[i]["tpot_ms"] for i in common if baseline[i]["success"]),
    gateway_tpot_ms=stats(gateway[i]["tpot_ms"] for i in common if gateway[i]["success"]))
d,g=(result[n] for n in ("direct-c128","native256-c128-final"))
result["change_pct"]=dict(
    successful_rps=100*(g["successful_rps"]/d["successful_rps"]-1),
    ttft_p99=100*(g["all"]["ttft_ms"]["p99"]/d["all"]["ttft_ms"]["p99"]-1),
    tpot_all_mean=100*(g["all"]["tpot_ms"]["mean"]/d["all"]["tpot_ms"]["mean"]-1),
    tpot_origin_mean=100*(g["origin"]["tpot_ms"]["mean"]/d["origin"]["tpot_ms"]["mean"]-1))
Path("comparison.json").write_text(json.dumps(result,indent=2)+"\n",encoding="utf-8")
for name in ("direct-c128","native256-c128-final"):
    print(name,json.dumps({k:v for k,v in result[name].items() if k not in ("cohorts","nodes","native_aiperf_ttft_ms")}))
print("changes",json.dumps(result["change_pct"]))
print("common",json.dumps(result["common_prefix"]))
