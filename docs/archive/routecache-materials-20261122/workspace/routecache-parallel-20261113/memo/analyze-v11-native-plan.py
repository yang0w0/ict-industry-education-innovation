"""Offline native-plan report, including real input-order opportunity and CPU bounds."""
import argparse
import json
from pathlib import Path

from analyze_native import analyze_arm
from analyze_original_pool import POOL,normalized_identity


def read(p):return json.loads(p.read_text(encoding="utf-8-sig"))
def rows(p):return [json.loads(l) for l in p.read_text(encoding="utf-8").splitlines() if l.strip()]


def cpu_interval_bounds(samples,start,end,success):
    if not samples or any('cpu_sample_begin_ns' not in r or 'cpu_sample_end_ns' not in r for r in samples):
        return dict(status="UNKNOWN: CPU-read interval not recorded for every sample")
    def select(pred,field,fn):
        candidates=[r for r in samples if pred(r)]
        return fn(candidates,key=lambda r:r[field]) if candidates else None
    outerleft=select(lambda r:r['cpu_sample_end_ns']<=start,'cpu_sample_end_ns',max)
    outerright=select(lambda r:r['cpu_sample_begin_ns']>=end,'cpu_sample_begin_ns',min)
    innerleft=select(lambda r:r['cpu_sample_begin_ns']>=start,'cpu_sample_begin_ns',min)
    innerright=select(lambda r:r['cpu_sample_end_ns']<=end,'cpu_sample_end_ns',max)
    if any(r is None for r in [outerleft,outerright,innerleft,innerright]):return dict(status="UNKNOWN: missing CPU interval brackets")
    roles=['gateway','qdrant','embedding','reranker','judge']
    def delta(left,right):
        if left['cpu_sample_end_ns']>right['cpu_sample_begin_ns']:return None
        a={p['pid']:p for p in left['processes']};b={p['pid']:p for p in right['processes']};values={}
        for role in roles:
            pids={p['pid'] for p in left['processes']+right['processes'] if p['role']==role}
            values[role]=None if not pids or any(pid not in a or pid not in b or b[pid]['cpu_seconds']<a[pid]['cpu_seconds'] for pid in pids) else sum(b[pid]['cpu_seconds']-a[pid]['cpu_seconds'] for pid in pids)
        return values
    lower,upper=delta(innerleft,innerright),delta(outerleft,outerright)
    def total(v):return 1000*sum(v.values())/success if v and success and all(x is not None for x in v.values()) else None
    return dict(lower_seconds=lower,upper_seconds=upper,service_ms_per_success_lower=total(lower),service_ms_per_success_upper=total(upper),
                boundary_undershoot_ms_max=(innerleft['cpu_sample_end_ns']-start+end-innerright['cpu_sample_begin_ns'])/1e6,
                boundary_overshoot_ms_max=(start-outerleft['cpu_sample_begin_ns']+outerright['cpu_sample_end_ns']-end)/1e6,
                sampled_max_rss_bytes_by_role={role:max((sum(p['rss_bytes'] for p in s['processes'] if p['role']==role) for s in samples),default=0) for role in roles},
                remote_CPU_by_lookup_background="UNKNOWN; process counters do not assign remote CPU to request lanes")


def actual_opportunity(requests,identities):
    observed=[];missing=0
    for r in requests:
        sid=r.get("session_id")
        if sid not in identities:missing+=1;continue
        observed.append((r["http_start_perf_ns"],r["http_end_perf_ns"],identities[sid]))
    observed.sort();last={};gaps=[];after_completed=[]
    for start,end,key in observed:
        if key in last:
            previous_start,previous_end=last[key];gaps.append((start-previous_start)/1e6);after_completed.append((start-previous_end)/1e6)
        last[key]=(start,end)
    return dict(mapped_requests=len(observed),unmapped_requests=missing,exact_revisit_pairs=len(gaps),
                repeated_start_gap_ms_min=min(gaps,default=None),start_gap_le_hitTTL500ms=sum(0<=x<=500 for x in gaps),start_gap_le_missTTL100ms=sum(0<=x<=100 for x in gaps),
                repeats_after_previous_HTTP_done_le500ms=sum(0<=x<=500 for x in after_completed),
                limits="Whole HTTP done is not L3 decision publish time. Timing counts ignore exact-cache filtering, memo eligibility/eviction, global invalidations and cancellation; not memo hit counts.")


def main():
    p=argparse.ArgumentParser();p.add_argument("batch",type=Path);a=p.parse_args()
    identities={r["session_id"]:normalized_identity(r["payload"]) for r in rows(POOL)}
    reports=[]
    for arm in sorted(a.batch.glob("[0-9][0-9]-*")):
        if not (arm/"gateway/analysis.json").exists():continue
        report=analyze_arm(arm);requests=read(arm/"gateway/requests-audited.json")
        samples=rows(arm/"process-samples.jsonl")
        if (arm/"cpu-boundaries.jsonl").exists():samples+=rows(arm/"cpu-boundaries.jsonl")
        samples.sort(key=lambda r:r["monotonic_ns"])
        report["CPU"]=cpu_interval_bounds(samples,min(r["http_start_perf_ns"] for r in requests),max(r["http_end_perf_ns"] for r in requests),sum(bool(r["success"]) for r in requests))
        report["actual_input_opportunity"]=actual_opportunity(requests,identities)
        before=read(arm/"gateway/cache-before.json").get("semantic_l3",{}).get("lifecycle") or {}
        after=read(arm/"gateway/analysis.json")["cache_after"].get("semantic_l3",{}).get("lifecycle") or {}
        report["invalidation_delta"]=after["memo_invalidations"]-before["memo_invalidations"] if "memo_invalidations" in before and "memo_invalidations" in after else None
        report["invalidation_scope"]="Raw global clear count, not independent publication intervals (Put clears twice under one write gate). Other-tenant mutations also clear all local memo."
        reports.append(report)
    pairs=[]
    for offset in range(0,len(reports)-1,2):
        left,right=reports[offset:offset+2]
        off,on=(left,right) if left["arm"].split("-",1)[1] in ("guard-only","Gref") else (right,left)
        p99base=off["native_ttft_ms"]["p99"];p99on=on["native_ttft_ms"]["p99"]
        pairs.append(dict(off=off["arm"],on=on["arm"],P99_reduction=1-p99on/p99base if p99base and p99on is not None else None))
    result=dict(scope="v11 original-pool engineering, not formal D/G or private holdout",arms=reports,pairs=pairs,
                inference="pilot4 is one pair per comparison. Adoption needs three independent reversed pairs plus correctness/health/resource evidence; no hits means unidentifiable benefit for actual workload, not global impossibility.",
                CPU_scope="Explicit retrieval-service set: gateway/Qdrant/embedding/reranker/judge load-window CPU per successful business request. Mock generation/client/console-helper CPU are outside this sum, not zero. Foreground-background CPU split and shutdown-tail CPU are UNKNOWN without separate observations; not whole-machine CPU.")
    (a.batch/"V11-MEMO-SUMMARY.json").write_text(json.dumps(result,ensure_ascii=False,indent=2,allow_nan=False),encoding="utf-8")
    print(json.dumps(dict(arms=len(reports),pairs=pairs)))


if __name__=="__main__":main()
