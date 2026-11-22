"""Closed-arm resource/correctness report; unavailable evidence stays UNKNOWN."""
import json,math,pathlib
from cpu_bounds891 import cpu_interval_bounds
def read(p):return json.loads(p.read_text(encoding='utf-8-sig'))
def rows(p):return [json.loads(x) for x in p.read_text(encoding='utf-8-sig').splitlines() if x.strip()]
def finite(v):return type(v) in (int,float) and math.isfinite(v)
def ratio(a,b):return a/b if b else None
def summary(values):
    values=sorted(x for x in values if finite(x));n=len(values)
    return {'n':n,'mean':sum(values)/n if n else None,'p99':values[max(0,math.ceil(n*.99)-1)] if n else None}
def delta(a,b):
    if not isinstance(a,dict) or not isinstance(b,dict) or set(a)!=set(b):return None
    out={}
    for k,v in b.items():
        if isinstance(v,dict):out[k]=delta(a[k],v)
        else:out[k]=v-a[k] if finite(v) and finite(a[k]) and v>=a[k] else None
        if out[k] is None:return None
    return out
def per_success(v,n):
    if isinstance(v,dict):return {k:per_success(x,n) for k,x in v.items()}
    return ratio(v,n)
def analyze(arm):
    folder=arm/'gateway';requests=read(folder/'requests-audited.json');analysis=read(folder/'analysis.json')
    successful=[x for x in requests if x['success']];n=len(successful)
    before=read(folder/'cache-before.json').get('semantic_l3',{});after=read(folder/'cache-after.json').get('semantic_l3',{})
    rpc=delta(before.get('rpc'),after.get('rpc'))
    life0,life1=before.get('lifecycle') or {},after.get('lifecycle') or {}
    keys=['memo_hits','memo_misses','memo_positive_hits','memo_negative_hits','memo_invalidations']
    memo=delta({k:life0.get(k) for k in keys},{k:life1.get(k) for k in keys})
    if memo is not None:memo.update(probe_successes=memo['memo_hits'],probe_nonhits=memo['memo_misses'],probe_hit_rate=ratio(memo['memo_hits'],memo['memo_hits']+memo['memo_misses']))
    samples=rows(arm/'process-samples.jsonl')
    if (arm/'cpu-boundaries.jsonl').exists():samples+=rows(arm/'cpu-boundaries.jsonl')
    samples.sort(key=lambda x:x['monotonic_ns'])
    valid=[r for r in requests if finite(r.get('http_start_perf_ns')) and finite(r.get('http_end_perf_ns'))]
    births={}
    for s in samples:
        for p in s['processes']:births.setdefault(p['pid'],set()).add(p.get('create_time'))
    if len(valid)!=len(requests) or not requests or any(len(v)!=1 or None in v for v in births.values()):cpu={'status':'UNKNOWN: request interval or process birth identity missing/changed'}
    else:cpu=cpu_interval_bounds(samples,min(r['http_start_perf_ns'] for r in valid),max(r['http_end_perf_ns'] for r in valid),n)
    full_tpot=[r.get('full_request_receive_tpot_ms') for r in requests]
    config=read(arm/'manifest.json')['configs']['gateway']['cache']['l3']['query_memo']
    obs=rows(arm/'lifecycle-observations.jsonl');resident=[x['lifecycle'] for x in obs if x.get('lifecycle')]
    elapsed=(max(x['http_end_perf_ns'] for x in valid)-min(x['http_start_perf_ns'] for x in valid))/1e9 if valid else None
    result={'arm':arm.name,'all_requests':len(requests),'complete_business_success':n,'errors':len(requests)-n,'error_rate':ratio(len(requests)-n,len(requests)),'cancelled':sum(bool(x.get('cancelled')) for x in requests),'timeout_error_text_matches':sum('timeout' in str(x.get('error','')).lower() or 'timed out' in str(x.get('error','')).lower() for x in requests),'timeout_classification_limit':'Observed error text matches only; missing client error types remain UNKNOWN, not zero timeouts.','correctreuse':analysis['groups']['ALL']['correct_reuses'],'NEW_reuse':sum(x.get('cohort')=='NEW' and x.get('cache_status') in ('HIT','MERGED') for x in requests),'wrong_reuse':analysis['groups']['ALL']['wrong_reuse'],'correct_repeat_L3_rate':analysis['positive_correct_l3_hit_rate'],'all_request_TTFT_ms':summary(r.get('native_ttft_ms') for r in requests),'all_request_native_TPOT_ms':summary(full_tpot),'TPOT_missing_request_count':sum(not finite(x) for x in full_tpot),'TPOT_replay_zero_count':sum(x.get('cache_status') in ('HIT','MERGED') and x.get('native_request_tpot_ms')==0 for x in requests),'TPOT_policy':'Native per-request inter-token latency across ALL requests, real zeros preserved. Missing values remain UNKNOWN and are counted; do not replace missing replay values by0 or restrict denominator to origin.','origin_server_work_TPOT':summary(r.get('mock_decode_wall_per_work_unit_ms') for r in requests if r.get('generated_origin')),'native_RPS':analysis['native'].get('request_throughput'),'complete_success_RPS_over_observed_HTTP_envelope':ratio(n,elapsed),'RPC_attempt_delta':rpc if rpc is not None else 'UNKNOWN','RPC_attempts_per_complete_business_success':per_success(rpc,n) if rpc is not None else 'UNKNOWN','memo_probe_delta':memo if memo is not None else 'UNKNOWN','probe_denominator_limit':'hits+misses are eligible probes, not all business requests; nonhits are not necessarily failed RPCs; later business cancel may follow a probe success.','CPU':cpu,'CPU_scope':'gateway/Qdrant/embedding/reranker/judge only. Mock/client/helper outside sum, not zero. Remote lookup/background CPU UNKNOWN, never apportioned by RPC counts.','RPC_envelope':read(folder/'RPC-SNAPSHOTS.json'),'memory':{'sampled_max_entries':max((x.get('memo_entries',0) for x in resident),default=None),'sampled_max_value_bytes':max((x.get('memo_value_bytes',0) for x in resident),default=None),'capacity':config['capacity'],'payload_budget_bytes':config['max_bytes'],'heap_bound':'NOT_CLAIMED; value/payload budget is not total Go heap/RSS bound'},'actual_Go_identity_and_publish_timing':'UNKNOWN: canonical891 exposes aggregate probes but no per-key publish trace. Do not infer TTL opportunity from4000 rows or historical visible-repeat0.','shutdown_tail':read(arm/'WRITE-DRAIN.json'),'correctness_health_checks':analysis['checks']}
    result['all_request_native_TPOT_ms']=summary(r.get('native_request_tpot_ms') for r in requests)
    result['all_request_receive_TPOT_ms']=summary(full_tpot)
    result['TPOT_replay_zero_count']=sum(x.get('cache_status') in ('HIT','MERGED') and x.get('full_request_receive_tpot_ms')==0 for x in requests)
    result['TPOT_policy']='ALL requests: receive content-span/(declared completion_units-1), including observed single-packet replay span0; missing span/units staysUNKNOWN. Native per-request ITL separately reported. Mock work units and replay units are not real-model generation speed.'
    result['TTFT_missing_request_count']=sum(not finite(r.get('native_ttft_ms')) for r in requests)
    boundaries=(min(x['http_start_perf_ns'] for x in valid),max(x['http_end_perf_ns'] for x in valid)) if valid else None
    probe={}
    for phase in ('warm_before_HTTP','HTTP_envelope','tail_after_HTTP'):
        selected=[x for x in obs if boundaries and ('warm_before_HTTP' if x['monotonic_ns']<boundaries[0] else 'tail_after_HTTP' if x['monotonic_ns']>boundaries[1] else 'HTTP_envelope')==phase]
        probe[phase]={'attempts':len(selected),'success':sum(x.get('ok') is True for x in selected),'failed':sum(x.get('ok') is False for x in selected),'unknown':sum('ok' not in x for x in selected)}
    result['debug_probe_observations']=probe if boundaries else 'UNKNOWN missing HTTP boundary'
    heap={}
    for name in ('metrics-before.txt','metrics-after.txt'):
        p=folder/name;fields={}
        if p.exists():
            for line in p.read_text(encoding='utf-8').splitlines():
                parts=line.split()
                if len(parts)==2 and parts[0] in ('go_memstats_heap_alloc_bytes','go_memstats_heap_inuse_bytes','go_memstats_heap_sys_bytes','go_memstats_alloc_bytes'):
                    try:fields[parts[0]]=float(parts[1])
                    except ValueError:pass
        heap[name]=fields if fields else 'UNKNOWN: metrics missing or not exported'
    result['memory']['Go_heap_snapshots']=heap
    (arm/'MEMO891-ANALYSIS.json').write_text(json.dumps(result,ensure_ascii=False,indent=2,allow_nan=False),encoding='utf-8')
    return result
