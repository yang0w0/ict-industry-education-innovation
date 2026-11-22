"""Recompute native quantiles and bracket service CPU using recorded clocks."""
import json
import math
from pathlib import Path
import sys
import argparse

_binding=json.loads((Path(__file__).resolve().parent/'BINDINGS.json').read_text(encoding='utf-8-sig'))
sys.path.insert(0,_binding['legacy_root'])
import benchlib as b

parser=argparse.ArgumentParser()
parser.add_argument('batch')
parser.add_argument('--out',help='New derived-report directory, preserving historical summaries')
args=parser.parse_args()
root=Path(args.batch).resolve()
destination=Path(args.out).resolve() if args.out else root
if args.out:destination.mkdir(exist_ok=False,parents=True)
def quantile(values,q):
    values=sorted(values)
    if not values:return None
    pos=(len(values)-1)*q;lo=math.floor(pos);hi=math.ceil(pos)
    return values[lo]+(values[hi]-values[lo])*(pos-lo)
summaries=[]
for arm in sorted(root.glob('[0-9][0-9]-*')):
    face='baseline' if arm.name.endswith('-B') else 'gateway'
    folder=arm/face
    if not (folder/'analysis.json').exists():continue
    analysis=b.a.read(folder/'analysis.json')
    requests=b.a.read(folder/'requests-audited.json')
    successful=[r for r in requests if r['success']]
    start=min(r['http_start_perf_ns'] for r in requests);end=max(r['http_end_perf_ns'] for r in requests)
    native=list(b.a.rows(folder/'aiperf/profile_export.jsonl'))
    itl=[r['metrics']['inter_token_latency']['value'] for r in native if 'inter_token_latency' in r.get('metrics',{})]
    export=b.a.read(folder/'aiperf/profile_export_aiperf.json')
    samples=list(b.a.rows(arm/'process-samples.jsonl'))
    outerleft=max((r for r in samples if r['monotonic_ns']<=start),key=lambda r:r['monotonic_ns'])
    outerright=min((r for r in samples if r['monotonic_ns']>=end),key=lambda r:r['monotonic_ns'])
    innerleft=min((r for r in samples if r['monotonic_ns']>=start),key=lambda r:r['monotonic_ns'])
    innerright=max((r for r in samples if r['monotonic_ns']<=end),key=lambda r:r['monotonic_ns'])
    def delta(left,right):
        before={(r['pid'],r.get('create_time')):r for r in left['processes']};totals={}
        for row in right['processes']:
            if (row['pid'],row.get('create_time')) in before:
                role=row['role'];totals[role]=totals.get(role,0)+row['cpu_seconds']-before[(row['pid'],row.get('create_time'))]['cpu_seconds']
        return totals
    lower=delta(innerleft,innerright);upper=delta(outerleft,outerright)
    missing_cpu_roles=[role for role in ['gateway','qdrant','embedding','reranker','judge'] if role not in lower or role not in upper]
    roles=['gateway','qdrant','embedding','reranker','judge']
    cpu=dict(lower_seconds=lower,upper_seconds=upper,service_roles=roles,
        missing_roles=missing_cpu_roles,
        nonservice_role_cpu_seconds={role:{'lower':lower.get(role),'upper':upper.get(role)} for role in ('mock','client')},
        service_ms_per_success_lower=None if missing_cpu_roles else 1000*sum(lower.get(role,0) for role in roles)/len(successful),
        service_ms_per_success_upper=None if missing_cpu_roles else 1000*sum(upper.get(role,0) for role in roles)/len(successful),
        boundary_undershoot_ms=(innerleft['monotonic_ns']-start+end-innerright['monotonic_ns'])/1e6,
        boundary_overshoot_ms=(start-outerleft['monotonic_ns']+outerright['monotonic_ns']-end)/1e6,
        max_rss_bytes_by_role={role:max((sum(r['rss_bytes'] for r in s['processes'] if r['role']==role) for s in samples),default=0) for role in roles})
    stats=analysis['cache_after'].get('semantic_l3',{})
    before=b.a.read(folder/'cache-before.json').get('semantic_l3',{})
    rpc=None
    if 'rpc' in stats:
        rpc={lane:{kind:count-before.get('rpc',{}).get(lane,{}).get(kind,0) for kind,count in values.items()} for lane,values in stats['rpc'].items()}
    ttft=[r['native_ttft_ms'] for r in successful]
    replay=[r for r in successful if r['cache_status'] in ('HIT','MERGED')]
    origin=[r for r in successful if r['cache_status'] not in ('HIT','MERGED')]
    missing_tpot=sum(r['receive_tpot_ms'] is None for r in origin)
    full_tpot=dict(requests=len(successful),replay_zeros=len(replay),missing_origin=missing_tpot,
        mean_ms=None if missing_tpot else sum(r['receive_tpot_ms'] for r in origin)/len(successful),
        unit='ms per Mock output work unit, arithmetic mean per successful request; complete replay is zero; not real-model tokens')
    cohorts={cohort+'/'+status:[] for cohort in ['NEW','REPEAT'] for status in ['HIT','MISS']}
    for r in successful:
        name=r['cohort']+'/'+('HIT' if r['cache_status'] in ('HIT','MERGED') else 'MISS')
        cohorts.setdefault(name,[]).append(r)
    split_tail={}
    for name,rows in cohorts.items():
        threshold=quantile([r['native_ttft_ms'] for r in rows],.99)
        tail=[r for r in rows if r['native_ttft_ms']>=threshold]
        split_tail[name]=dict(requests=len(rows),native_ttft_ms={f'p{p}':quantile([r['native_ttft_ms'] for r in rows],p/100) for p in [50,95,99]},
            l3_elapsed_p99_ms=quantile([r['l3_ms'] for r in rows if r.get('l3_ms') is not None],.99),
            tail=[{k:r.get(k) for k in ['sequence','gateway_request_id','cache_status','cache_layer','native_ttft_ms','l3_ms','generated_origin','mock_stage_backend','mock_stage_status','body_origin_node','e2e_ms']} for r in tail])
    diagnostic=b.a.read(arm/'DIAGNOSTIC-METRICS.json') if (arm/'DIAGNOSTIC-METRICS.json').exists() else None
    additional=b.a.read(arm/'ADDITIONAL-METRICS.json')
    rpc_per_success=None if rpc is None or not successful else {lane:{kind:count/len(successful) for kind,count in values.items() if type(count) in (int,float)} for lane,values in rpc.items()}
    report=dict(arm=arm.name,requests=len(requests),success=len(successful),
        diagnostic=diagnostic,
        overhead_scope='Service CPU includes gateway logging and fixed admin polling, retrieval dependencies, Qdrant and judge; Mock/client/controller/wholeJob costs separately reported or UNKNOWN, never inferred from RPC proportions.',
        single_factor_comparison='Same new90002 actual build, fullG0-derived CFG pair differs only sync_budget_ms1000/400; diagnosticsOFF, original inputs/reset fixed. Engineering ABBA, no formal/adoption claim.',
        origin_load=b.a.read(arm/'ORIGIN-LOAD.json'),
        initial32_steady=b.a.read(arm/'PARTITION-METRICS.json'),
        runtime_health=b.a.read(arm/'runtime-health.json') if (arm/'runtime-health.json').exists() else None,
        native_ttft_ms={f'p{p}':quantile(ttft,p/100) for p in [50,95,99]},
        native_export_ttft=export['time_to_first_token'],native_export_rps=export['request_throughput'],
        native_export_observation_seconds=export['benchmark_duration'],
        native_itl_ms=dict(count=len(itl),zeros=sum(v==0 for v in itl),missing=len(native)-len(itl),mean=sum(itl)/len(itl) if itl else None),
        full_request_receive_tpot=full_tpot,
        full_request_server_tpot=additional.get("server_full_request_tpot"),
        error_cancel_timeout={k:additional.get(k) for k in ("HTTP_errors","cancelled","timeouts_observed_in_error_metadata")},
        RPC_observed_counter_delta_per_success=rpc_per_success,
        RPC_scope="Counter window includes business and background activity between cache-before/after; late-drain RPC remainsUNKNOWN, not a pure per-request invocation count.",
        observation_rps=len(successful)/((end-start)/1e9),
        observation_seconds=(end-start)/1e9,
        cohort_hit_miss=split_tail,
        split_definition='Successful requests; HIT includes HIT/MERGED across all layers; MISS includes other statuses. Raw status/layer retained. Mock backend metadata can be replayed; generated_origin distinguishes a live origin. L3 elapsed is not a causal RPC-stage decomposition.',
        correct_repeat_l3_rate=analysis['positive_correct_l3_hit_rate'],
        correct_full_reuse_rate=analysis['groups']['ALL']['correct_reuses']/len(requests),
        wrong_reuse=analysis['groups']['ALL']['wrong_reuse'],NEW_reuse=analysis['groups']['NEW']['correct_reuses'],
        checks=analysis['checks'],CPU=cpu,rpc_invocation_delta=rpc,lifecycle=stats.get('lifecycle'),
        answer_guard=stats.get('answer_guard'),semantic_stores=stats.get('stores'),
        dropped_profiles=stats.get('dropped_profiles'),semantic_failures=stats.get('failures'),semantic_timeouts=stats.get('timeouts'),
        vectorwarm={k:v for k,v in stats.items() if k.startswith('vectorwarm_')})
    arm_destination=destination/arm.name
    if args.out:arm_destination.mkdir()
    (arm_destination/'measurement-summary.json').write_text(json.dumps(report,indent=2),encoding='utf-8')
    summaries.append(report)
pooled={}
for arm in sorted(root.glob('[0-9][0-9]-*')):
    for path in arm.glob('*/requests-audited.json'):
        pooled.setdefault(arm.name[3:],[]).extend(r['native_ttft_ms'] for r in b.a.read(path) if r['success'])
pooled_reports={}
for name,values in pooled.items():
    rows=[r for r in summaries if r['arm'][3:]==name]
    durations=[r['native_export_observation_seconds']['avg'] for r in rows]
    seconds=sum(r['observation_seconds'] for r in rows)
    itl_count=sum(r['native_itl_ms']['count'] for r in rows)
    pooled_reports[name]=dict(requests=len(values),native_ttft_p99_ms=quantile(values,.99),
        native_rps_duration_weighted=sum(r['native_export_rps']['avg']*d for r,d in zip(rows,durations))/sum(durations),
        native_observation_seconds=sum(durations),http_observation_seconds=seconds,
        http_observation_rps=sum(r['success'] for r in rows)/seconds,
        native_itl_count=itl_count,
        native_itl_zeros=sum(r['native_itl_ms']['zeros'] for r in rows),
        native_itl_missing=sum(r['native_itl_ms']['missing'] for r in rows),
        native_itl_mean_ms=sum((r['native_itl_ms']['mean'] or 0)*r['native_itl_ms']['count'] for r in rows)/itl_count if itl_count else None)
result=dict(arms=summaries,pooled_by_policy=pooled_reports,
    batch_failure_retained=(root/'FAILED.json').exists(),
    pooling_limitation='Pool only identical policy labels. Pooled summaries are descriptive; independent paired batches are inference units, not requests.')
(destination/'measurement-summary.json').write_text(json.dumps(result,indent=2),encoding='utf-8')
print(json.dumps(dict(arms=[dict(arm=r['arm'],p99=r['native_ttft_ms']['p99'],cpu_ms=[r['CPU']['service_ms_per_success_lower'],r['CPU']['service_ms_per_success_upper']],itl=r['native_itl_ms']) for r in summaries],pooled_by_policy=result['pooled_by_policy'])))
