"""Offline B1/B2 only; no runtime, configuration or source mutation."""
import collections, hashlib, json
from pathlib import Path
OUT=Path(__file__).resolve().parent
BASE=OUT.parent
RUN=BASE/'member-validation/int4-gpuweight-trial03'
def load(p): return json.loads(p.read_text(encoding='utf-8-sig'))
def jl(p):
    for n,t in enumerate(p.read_text(encoding='utf-8-sig').splitlines(),1):
        try: yield n,json.loads(t[t.index('{'):])
        except (ValueError,TypeError): pass
def q(a):
    a=sorted(a);k=(len(a)-1)*.99;i=int(k)
    return a[i]+(a[min(i+1,len(a)-1)]-a[i])*(k-i)
def dt(r,e,b):
    x,y=r.get(e),r.get(b)
    return (x-y)/1e6 if isinstance(x,(int,float)) and isinstance(y,(int,float)) else None
ind=load(BASE/'integration/trial03-independent.json')
result={}
for arm in ('B1','B2'):
    root=RUN/arm/'G'
    rawpath=root/'raw/requests.jsonl'
    sha=hashlib.sha256(rawpath.read_bytes()).hexdigest()
    assert sha==ind['arms'][arm]['raw_sha256']
    raw=[(n,r) for n,r in jl(rawpath) if not r['prime']]
    assert len(raw)==ind['arms'][arm]['n']
    logs={r['request_id']:(n,r) for n,r in jl(root/'logs/gateway.log') if r.get('msg')=='request'}
    stages={}
    for n,s in jl(root/'logs/shared-gpu.log'):
        if s.get('event')=='mock_request_stages': stages.setdefault(s['request_id'],[]).append((n,s))
    rows=[]
    missing=collections.Counter()
    wanted=('semantic_query_ms','semantic_reason','semantic_timeout','semantic_sync_budget_ms','semantic_overlap_do_calls','semantic_overlap_do_start_elapsed_ns','semantic_overlap_do_return_elapsed_ns','semantic_overlap_lookup_start_elapsed_ns','semantic_overlap_lookup_done_elapsed_ns','semantic_overlap_cancel_requested_elapsed_ns','semantic_overlap_response_close_elapsed_ns','semantic_overlap_work_released_elapsed_ns','first_visible_ttft_ns','ttft_ns','cache_first_write_unix_ns','request_execution_cleanup_ns','request_execution_selected_outcome','request_execution_lookup_joined','semantic_observation','l3_diagnostic','gateway_observation','route_decision_evidence','cache_stored')
    for line,r in raw:
        gid=r['headers']['X-Request-Id']; ln,g=logs[gid]
        assert len(stages[gid])==1
        sn,s=stages[gid][0]
        reused=r['reused']
        assert r['success'] and not r['wrong_reuse'] and not r['NEW_reuse']
        if reused: assert r['answer']==r['expected_answer'] and r['correct_reuse']
        row=dict(sequence=r['sequence'],raw_line=line,gateway_log_line=ln,stage_log_line=sn,request_id=gid,reused=reused,cohort=r['cohort'],TTFT_ms=r['TTFT_ms'],gateway={k:g[k] for k in wanted if k in g},stage=s,lookup_span_ms=dt(g,'semantic_overlap_lookup_done_elapsed_ns','semantic_overlap_lookup_start_elapsed_ns'),lookup_after_headers_ms=dt(g,'semantic_overlap_lookup_done_elapsed_ns','semantic_overlap_do_return_elapsed_ns'),lookup_done_to_cache_first_write_ms=dt(g,'ttft_ns','semantic_overlap_lookup_done_elapsed_ns') if reused else None,lookup_done_to_origin_first_body_ms=dt(g,'first_visible_ttft_ns','semantic_overlap_lookup_done_elapsed_ns') if not reused else None,cancel_to_release_ms=dt(g,'semantic_overlap_work_released_elapsed_ns','semantic_overlap_cancel_requested_elapsed_ns'))
        row['missing_fields']=[k for k in wanted if k not in g]
        rows.append(row)
    p99=q([r['TTFT_ms'] for r in rows])
    tail=[r for r in rows if r['TTFT_ms']>=p99]
    fives=[r for r in rows if r['reused'] and r['sequence'] in (7,51,53,57,59)] if arm=='B1' else []
    if arm=='B1': assert len(fives)==5 and all(r in tail for r in fives)
    if arm=='B2': assert not any(r['reused'] for r in tail)
    c0=load(root/'cache-before.json');c1=load(root/'cache-after.json')
    rpc={lane:{k:c1['semantic_l3']['rpc'][lane][k]-c0['semantic_l3']['rpc'][lane][k] for k in c1['semantic_l3']['rpc'][lane]} for lane in ('lookup','background')}
    col=load(root/'collection-after-drain.json')
    dep={}
    for depname in ('embedding','reranker','judge'):
        p=root/f'logs/{depname}.log'
        dep[depname]=dict(file=str(p),sha256=hashlib.sha256(p.read_bytes()).hexdigest(),bytes=p.stat().st_size)
    result[arm]=dict(n=len(rows),p99_ms=p99,tail_n=len(tail),tail=tail,B1_five_hit_details=fives,all_reason_counts=dict(collections.Counter(r['gateway'].get('semantic_reason','UNKNOWN') for r in rows)),all_correct_HIT=sum(r['reused'] for r in rows),B1_five_hit_zero_fixed_denominator_p99_ms=q([0 if r in fives else r['TTFT_ms'] for r in rows]) if fives else None,cache_pre_shutdown={k:c1.get(k) for k in ('lookups','stores','store_errors','singleflight_merged','in_flight')},semantic_pre_shutdown={k:c1['semantic_l3'].get(k) for k in ('lookups','hits','stores','dropped_profiles','failures','timeouts','stage','stage1_index','reuse_shadow')},rpc_delta=rpc,collection_after_drain={k:col.get('result',{}).get(k) for k in ('status','points_count','indexed_vectors_count')},drain=load(root/'drain.json'),dependency_logs=dep,raw_sha256=sha,gateway_log_sha256=hashlib.sha256((root/'logs/gateway.log').read_bytes()).hexdigest())
(OUT/'trial03-B-cache-measurements.json').write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
for arm,x in result.items():
    print(json.dumps({k:v for k,v in x.items() if k not in ('tail','B1_five_hit_details','dependency_logs','drain')},ensure_ascii=False,indent=2))
    print(json.dumps([dict(sequence=r['sequence'],reused=r['reused'],raw_line=r['raw_line'],gwline=r['gateway_log_line'],stageline=r['stage_log_line'],TTFT_ms=r['TTFT_ms'],lookup_ms=r['lookup_span_ms'],lookup_after_headers_ms=r['lookup_after_headers_ms'],cache_first_write_gap_ms=r['lookup_done_to_cache_first_write_ms'],origin_body_gap_ms=r['lookup_done_to_origin_first_body_ms'],cancel_release_ms=r['cancel_to_release_ms'],stage_first_ms=r['stage']['first_content_elapsed_ms'],stage_units=r['stage']['output_work_units'],reason=r['gateway'].get('semantic_reason'),missing=r['missing_fields']) for r in x['tail']],ensure_ascii=False))
