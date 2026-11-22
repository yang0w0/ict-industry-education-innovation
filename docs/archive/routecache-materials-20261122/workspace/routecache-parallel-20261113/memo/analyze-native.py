"""Offline, read-only recomputation of owned native memo arms."""
import argparse
import json
import math
from pathlib import Path


def read(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def rows(path):
    return [json.loads(line) for line in path.read_text(encoding="utf-8-sig").splitlines() if line.strip()]


def ratio(n, d):
    return n/d if d else None


def quantile(values, q):
    values=sorted(values)
    if not values:return None
    pos=(len(values)-1)*q; lo=math.floor(pos); hi=math.ceil(pos)
    return values[lo]+(values[hi]-values[lo])*(pos-lo)


def counter_delta(before, after):
    if not isinstance(before,dict) or not isinstance(after,dict):return None
    result={}
    for key,value in after.items():
        if key not in before:return None
        if isinstance(value,dict):
            result[key]=counter_delta(before[key],value)
            if result[key] is None:return None
        else:
            if value<before[key]:return None
            result[key]=value-before[key]
    return result


def cpu_bounds(samples, start, end, success):
    def select(pred, key):
        eligible=[s for s in samples if pred(s["monotonic_ns"])]
        return key(eligible,key=lambda r:r["monotonic_ns"]) if eligible else None
    bounds=[select(lambda t:t<=start,max),select(lambda t:t>=end,min),select(lambda t:t>=start,min),select(lambda t:t<=end,max)]
    if any(r is None for r in bounds):return dict(status="UNKNOWN: missing bracketing samples")
    outerleft,outerright,innerleft,innerright=bounds
    roles=("gateway","qdrant","embedding","reranker","judge")
    def delta(left,right):
        if right["monotonic_ns"]<left["monotonic_ns"]:return None
        a={p["pid"]:p for p in left["processes"]};b={p["pid"]:p for p in right["processes"]}
        out={}
        for role in roles:
            pids={p["pid"] for p in left["processes"]+right["processes"] if p["role"]==role}
            if not pids or any(pid not in a or pid not in b or b[pid]["cpu_seconds"]<a[pid]["cpu_seconds"] for pid in pids):out[role]=None
            else:out[role]=sum(b[pid]["cpu_seconds"]-a[pid]["cpu_seconds"] for pid in pids)
        return out
    lower,upper=delta(innerleft,innerright),delta(outerleft,outerright)
    def per_success(value):
        return 1000*sum(value.values())/success if value and success and all(v is not None for v in value.values()) else None
    return dict(lower_seconds=lower,upper_seconds=upper,service_ms_per_success_lower=per_success(lower),service_ms_per_success_upper=per_success(upper),
                boundary_undershoot_ms=(innerleft["monotonic_ns"]-start+end-innerright["monotonic_ns"])/1e6,
                boundary_overshoot_ms=(start-outerleft["monotonic_ns"]+outerright["monotonic_ns"]-end)/1e6,
                max_rss_bytes_by_role={role:max((sum(p["rss_bytes"] for p in s["processes"] if p["role"]==role) for s in samples),default=0) for role in roles},
                remote_CPU_by_lookup_background="UNKNOWN: process sampler cannot attribute remote CPU lanes")


def analyze_arm(arm):
    folder=arm/"gateway"
    requests=read(folder/"requests-audited.json")
    successful=[r for r in requests if r["success"]]
    before=read(folder/"cache-before.json").get("semantic_l3",{})
    analysis=read(folder/"analysis.json");after=analysis["cache_after"].get("semantic_l3",{})
    beforelife,afterlife=before.get("lifecycle") or {},after.get("lifecycle") or {}
    keys=("memo_hits","memo_misses","memo_positive_hits","memo_negative_hits","memo_invalidations")
    memo=counter_delta({k:beforelife[k] for k in keys if k in beforelife},{k:afterlife[k] for k in keys if k in afterlife})
    if memo:
        memo["eligible_probes"]=memo["memo_hits"]+memo["memo_misses"]
        memo["probe_hit_rate"]=ratio(memo["memo_hits"],memo["eligible_probes"])
        assert memo["memo_hits"]==memo["memo_positive_hits"]+memo["memo_negative_hits"]
    observations=rows(arm/"lifecycle-observations.jsonl")
    resident=[r["lifecycle"] for r in observations if r.get("lifecycle")]
    config=read(arm/"manifest.json")["configs"]["gateway"]["cache"]["l3"]["query_memo"]
    memory=dict(max_entries=max((r.get("memo_entries",0) for r in resident),default=None),max_value_bytes=max((r.get("memo_value_bytes",0) for r in resident),default=None),capacity=config["capacity"],max_bytes=config["max_bytes"],scope="sampled resident entries/value only; total heap and between-sample peaks not proven")
    memory["sampled_bound_pass"]=all(r.get("memo_entries",0)<=config["capacity"] and r.get("memo_value_bytes",0)<=config["max_bytes"] for r in resident) if resident else None
    start=min(r["http_start_perf_ns"] for r in requests);end=max(r["http_end_perf_ns"] for r in requests)
    rpc=counter_delta(before.get("rpc"),after.get("rpc"))
    per_success={lane:{kind:ratio(count,len(successful)) for kind,count in value.items()} for lane,value in rpc.items()} if rpc else None
    return dict(arm=arm.name,requests=len(requests),successful=len(successful),
                native_ttft_ms={f"p{p}":quantile([r["native_ttft_ms"] for r in successful],p/100) for p in (50,95,99)},
                CPU=cpu_bounds(rows(arm/"process-samples.jsonl"),start,end,len(successful)),rpc_delta=rpc,rpc_per_success=per_success,memo=memo,memory=memory,
                wrong_reuse=analysis["groups"]["ALL"]["wrong_reuse"],NEW_reuse=analysis["groups"]["NEW"]["correct_reuses"],
                correct_repeat_l3_rate=analysis["positive_correct_l3_hit_rate"],checks=analysis["checks"],runtime_health=read(arm/"runtime-health.json"),
                profile=read(folder/"semantic-cpu-profile.json") if (folder/"semantic-cpu-profile.json").exists() else "NOT_RUN")


def main():
    parser=argparse.ArgumentParser();parser.add_argument("batch",type=Path);args=parser.parse_args()
    reports=[analyze_arm(p) for p in sorted(args.batch.glob("[0-9][0-9]-*")) if (p/"gateway/analysis.json").exists()]
    result=dict(arms=reports,scope="engineering memo isolation; no formal D/G or real-model acceptance",all_six_arms_present=len(reports)==6)
    pairs=[]
    for offset in (0,2,4):
        if len(reports)<offset+2:break
        a,b=reports[offset:offset+2]
        control,candidate=(a,b) if a["arm"].split("-",1)[1] in ("G0","guard-only","Gref") else (b,a)
        baseline=control["native_ttft_ms"]["p99"];memo=candidate["native_ttft_ms"]["p99"]
        pairs.append(dict(control=control["arm"],candidate=candidate["arm"],p99_reduction=1-memo/baseline if baseline and memo is not None else None))
    result["paired_units"]=pairs
    (args.batch/"MEMO-SUMMARY.json").write_text(json.dumps(result,ensure_ascii=False,indent=2,allow_nan=False),encoding="utf-8")
    print(json.dumps(dict(arms=len(reports),pairs=pairs)))


if __name__=="__main__":main()
