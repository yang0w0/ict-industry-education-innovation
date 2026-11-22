"""Current INT4 pair only: offline raw/access/stage joins and bounded attribution."""
from pathlib import Path
import collections
import hashlib
import json

OUT = Path(__file__).resolve().parent
RUN = OUT.parent / 'member-validation/int4-dg-diagnostic01'
def load(p): return json.loads(p.read_text(encoding='utf-8-sig'))
def jl(p):
    for n, line in enumerate(p.read_text(encoding='utf-8-sig').splitlines(), 1):
        try: yield n, json.loads(line[line.index('{'):])
        except (ValueError, TypeError): pass
def quantile(a, q=.99):
    a = sorted(a)
    rank = (len(a)-1)*q
    i = int(rank)
    return a[i]+(a[min(i+1,len(a)-1)]-a[i])*(rank-i)
def describe(a):
    a = [x for x in a if isinstance(x,(int,float))]
    return dict(n=len(a),min=min(a),p50=quantile(a,.5),p99=quantile(a),max=max(a)) if a else dict(n=0)
def ns_delta(row, end, begin):
    a,b = row.get(end),row.get(begin)
    return (a-b)/1e6 if isinstance(a,(int,float)) and isinstance(b,(int,float)) else None
independent=load(OUT.parent/'integration/int4-dg-independent.json')
raws={}
for arm in ('D','G'):
    p=RUN/arm/'raw/requests.jsonl'
    assert hashlib.sha256(p.read_bytes()).hexdigest()==independent['arms'][arm]['raw_sha256']
    raws[arm]=[(n,r) for n,r in jl(p) if not r['prime']]
    assert len(raws[arm])==independent['arms'][arm]['n']
logs={}
for n,r in jl(RUN/'G/logs/gateway.log'):
    if r.get('msg')=='request':
        assert r['request_id'] not in logs
        logs[r['request_id']]=(n,r)
stages={}
for n,r in jl(RUN/'G/logs/shared-gpu.log'):
    if r.get('event')=='mock_request_stages':
        stages.setdefault(r['request_id'],[]).append((n,r))
threshold=quantile([r['TTFT_ms'] for _,r in raws['D']])*.6
g99=quantile([r['TTFT_ms'] for _,r in raws['G']])
rows=[]
for n,r in raws['G']:
    gid=r['headers']['X-Request-Id']
    ln,log=logs[gid]
    assert log['request_execution_lookup_joined']
    ss=stages[gid]
    assert len(ss)==1 and r['success'] and not r['wrong_reuse'] and not r['NEW_reuse']
    if r['reused']: assert r['answer']==r['expected_answer'] and r['correct_reuse'] and r['cohort']=='REPEAT'
    sn,stage=ss[0]
    keys=('semantic_reason','semantic_query_ms','semantic_sync_budget_ms','semantic_timeout','semantic_failure_open','semantic_overlap_enabled','semantic_overlap_do_calls','semantic_overlap_attempt_backend_id','semantic_overlap_do_start_elapsed_ns','semantic_overlap_do_return_elapsed_ns','semantic_overlap_lookup_start_elapsed_ns','semantic_overlap_lookup_done_elapsed_ns','semantic_overlap_cancel_requested_elapsed_ns','semantic_overlap_response_close_elapsed_ns','semantic_overlap_work_released_elapsed_ns','semantic_overlap_returned_status','semantic_overlap_remote_end_elapsed_ns','semantic_overlap_canceled_output_work_units','first_visible_ttft_ns','ttft_ns','cache_stored','request_execution_selected_outcome','request_execution_lookup_joined','request_execution_lookup_abandoned','request_execution_cleanup_ns','gateway_dispatch_started_elapsed_ms')
    m=dict(raw_line=n,gateway_log_line=ln,stage_log_line=sn,sequence=r['sequence'],actual_request_id=gid,cohort=r['cohort'],reused=r['reused'],TTFT_ms=r['TTFT_ms'],TPOT_ms=r['TPOT_ms'],cache_status=r['cache_status'],semantic_reason=log.get('semantic_reason'),semantic_query_ms=log.get('semantic_query_ms'),gpu_id=stage['gpu_id'],backend_id=stage['backend_id'],stage_status=stage['status'],output_work_units=stage['output_work_units'],engine_first_content_ms=stage['first_content_elapsed_ms'],stage=stage,gateway={k:log.get(k) for k in keys},gateway_field_presence={k:k in log for k in keys},source_logical_model=r['source_logical_model'],response_models=sorted(set(r.get('response_models',[]))))
    m['lookup_span_ms']=ns_delta(log,'semantic_overlap_lookup_done_elapsed_ns','semantic_overlap_lookup_start_elapsed_ns')
    m['lookup_after_headers_ms']=ns_delta(log,'semantic_overlap_lookup_done_elapsed_ns','semantic_overlap_do_return_elapsed_ns')
    m['lookup_done_to_gateway_first_body_ms']=ns_delta(log,'first_visible_ttft_ns','semantic_overlap_lookup_done_elapsed_ns')
    m['cache_cancel_to_work_release_ms']=ns_delta(log,'semantic_overlap_work_released_elapsed_ns','semantic_overlap_cancel_requested_elapsed_ns')
    m['lookup_done_to_cache_first_write_ms']=ns_delta(log,'ttft_ns','semantic_overlap_lookup_done_elapsed_ns') if r['reused'] else None
    rows.append(m)
def summary(rs):
    return dict(n=len(rs),first32=sum(r['sequence']<32 for r in rs),reason=dict(collections.Counter(r['semantic_reason'] for r in rs)),TTFT_ms=describe([r['TTFT_ms'] for r in rs]),semantic_query_ms=describe([r['semantic_query_ms'] for r in rs]),lookup_span_ms=describe([r['lookup_span_ms'] for r in rs]),lookup_after_headers_ms=describe([r['lookup_after_headers_ms'] for r in rs]),lookup_done_to_gateway_first_body_ms=describe([r['lookup_done_to_gateway_first_body_ms'] for r in rs]),cache_cancel_to_work_release_ms=describe([r['cache_cancel_to_work_release_ms'] for r in rs]),spec_output_units=sum(r['output_work_units'] for r in rs if r['reused']),stage_status=dict(collections.Counter(r['stage_status'] for r in rs)),engine_first_content_ms=describe([r['engine_first_content_ms'] for r in rs if r['engine_first_content_ms']>=0]),firstbody_not_observed=sum(r['engine_first_content_ms']<0 for r in rs))
over=[r for r in rows if r['TTFT_ms']>threshold]
tail=[r for r in rows if r['TTFT_ms']>=g99]
hit13=[r for r in over if r['reused']]
steady=[r for r in rows if r['sequence']>=32]
groups=dict(all=rows,overline39=over,own_p99_tail7=tail,overline_hit13=hit13,steady_overline_hit=[r for r in hit13 if r['sequence']>=32],steady_overline_origin=[r for r in over if r['sequence']>=32 and not r['reused']],all_HIT=[r for r in rows if r['reused']],all_origin=[r for r in rows if not r['reused']])
all_stage_records=[s for ss in stages.values() for _,s in ss]
stage_counts=collections.Counter(s['status'] for s in all_stage_records)
cache0=load(RUN/'G/cache-before.json'); cache1=load(RUN/'G/cache-after.json')
backend0=load(RUN/'G/backend-initial.json'); backend1=load(RUN/'G/backend-final.json')
assert [b['replica_id'] for b in backend0]==[b['replica_id'] for b in backend1]
assert sum(s['output_work_units'] for s in all_stage_records)==sum(b['generated_work_units']-a['generated_work_units'] for a,b in zip(backend0,backend1))
counter_fields=('completed','cancelled','failed','generated_work_units','preemptions','dropped_stage_logs')
backend_deltas=[dict(replica_id=b['replica_id'],gpu_id=b['gpu_id'],deltas={k:b[k]-a[k] for k in counter_fields},final_resources={k:b[k] for k in ('running','waiting','inflight','cache_used_bytes','kv_used_bytes','recurrent_used_bytes')}) for a,b in zip(backend0,backend1)]
cell=dict(lookup='lookup',background='background')
rpc_delta={lane:{k:cache1['semantic_l3']['rpc'][lane][k]-cache0['semantic_l3']['rpc'][lane][k] for k in cache1['semantic_l3']['rpc'][lane]} for lane in cell}
config=load(RUN/'G/G0.json')
config_projection=dict(models=[{k:m.get(k) for k in ('name','backend_model','cache_revision')} for m in config['models']],cache_read_only=config['cache'].get('read_only'),knowledge_revision=config['cache']['l3']['knowledge_revision'],sync_budget_ms=config['cache']['l3']['sync_budget_ms'],query_memo=config['cache']['l3']['query_memo']['enabled'],eviction=config['cache']['l3']['eviction']['enabled'],answer_guard=config['cache']['l3']['answer_guard']['enabled'])
result=dict(scope='Current new estimated INT4 pair only; no new runtime',reference_ms=threshold,G_p99_ms=g99,D_after32_p99_ms=quantile([r['TTFT_ms'] for _,r in raws['D'] if r['sequence']>=32]),G_after32_p99_ms=quantile([r['TTFT_ms'] for r in steady]),groups={k:summary(v) for k,v in groups.items()},fixed_denominator_sensitivity=dict(all_G_hit13_set0_P99_ms=quantile([0 if r in hit13 else r['TTFT_ms'] for r in rows]),steady_G_hit13_set0_P99_ms=quantile([0 if r in hit13 else r['TTFT_ms'] for r in steady])),all_actual_stage_counts_including4prime=dict(stage_counts),all_actual_output_units_including4prime=sum(s['output_work_units'] for s in all_stage_records),backend_deltas_including4prime=backend_deltas,rpc_deltas_including4prime=rpc_delta,tail7_details=tail,hit13_details=hit13,all_HIT_speculation_by_gpu={gpu:summary([r for r in rows if r['reused'] and r['gpu_id']==gpu]) for gpu in ('gpu-0','gpu-1')},source_aliases=dict(collections.Counter(r['source_logical_model'] for r in rows)),response_model_sets_by_source={source:dict(collections.Counter('|'.join(r['response_models']) for r in rows if ('HIT' if r['reused'] else 'origin')==source)) for source in ('HIT','origin')},config=config_projection,drain=load(RUN/'G/drain.json'),bank_after=load(RUN/'G/bank-after.json'),collection_before=load(RUN/'G/collection-before.json'),collection_after_drain=load(RUN/'G/collection-after-drain.json'),cache_after=cache1,inputs_sha256={str(p):hashlib.sha256(p.read_bytes()).hexdigest() for p in (RUN/'G/raw/requests.jsonl',RUN/'D/raw/requests.jsonl',RUN/'G/logs/gateway.log',RUN/'G/logs/shared-gpu.log')})
(OUT/'int4-cache-tail-measurements.json').write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
print(json.dumps({k:result[k] for k in ('reference_ms','G_p99_ms','D_after32_p99_ms','G_after32_p99_ms','groups','fixed_denominator_sensitivity','all_actual_stage_counts_including4prime','all_actual_output_units_including4prime','backend_deltas_including4prime','rpc_deltas_including4prime','all_HIT_speculation_by_gpu','source_aliases','response_model_sets_by_source')},ensure_ascii=False,indent=2))
print(json.dumps([{k:r[k] for k in ('raw_line','gateway_log_line','stage_log_line','sequence','TTFT_ms','semantic_reason','semantic_query_ms','lookup_span_ms','lookup_after_headers_ms','lookup_done_to_gateway_first_body_ms','cache_cancel_to_work_release_ms','stage_status','output_work_units')} for r in hit13],ensure_ascii=False))
