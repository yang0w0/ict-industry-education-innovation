"""Offline rejected round06 A1/B1 exact native tails only."""
import hashlib,json
from pathlib import Path
OUT=Path(__file__).resolve().parent
BASE=OUT.parent
RUN=BASE/'member-validation/round06-query-facts-native'
def load(p):return json.loads(p.read_text(encoding='utf-8-sig'))
def lines(p):
    for n,t in enumerate(p.read_text(encoding='utf-8-sig').splitlines(),1):
        try:yield n,json.loads(t[t.index('{'):])
        except (ValueError,TypeError):pass
def q99(a):
    a=sorted(a);k=(len(a)-1)*.99;i=int(k)
    return a[i]+(a[min(i+1,len(a)-1)]-a[i])*(k-i)
def delta(g,end,start):
    a,b=g.get(end),g.get(start)
    return (a-b)/1e6 if isinstance(a,(int,float)) and isinstance(b,(int,float)) else None
ind=load(BASE/'integration/round06-independent.json')
result={}
for arm in ('A1','B1'):
    root=RUN/arm
    rawpath=root/'G/raw/requests.jsonl'
    assert hashlib.sha256(rawpath.read_bytes()).hexdigest()==ind['arms'][arm]['raw_sha256']
    raw=[(n,r) for n,r in lines(rawpath) if not r['prime']]
    assert len(raw)==ind['arms'][arm]['n']
    joined={r['actual_request_id']:(n,r) for n,r in enumerate(load(root/'requests-joined.json'))}
    logs={r['request_id']:(n,r) for n,r in lines(root/'G/logs/gateway.log') if r.get('msg')=='request'}
    stages={}
    for n,r in lines(root/'G/logs/shared-gpu.log'):
        if r.get('event')=='mock_request_stages':stages.setdefault(r['request_id'],[]).append((n,r))
    cutoff=q99([r['TTFT_ms'] for _,r in raw])
    tail=[]
    for rawline,r in sorted(raw,key=lambda pair:pair[1]['TTFT_ms'],reverse=True):
        if r['TTFT_ms']<cutoff:continue
        rid=r['headers']['X-Request-Id'];jindex,j=joined[rid];gline,g=logs[rid]
        assert j['sequence']==r['sequence'] and j['TTFT_ms']==r['TTFT_ms'] and len(stages[rid])==1
        sline,stage=stages[rid][0]
        assert r['success'] and not r['wrong_reuse'] and not r['NEW_reuse']
        if r['reused']:assert r['answer']==r['expected_answer'] and r['correct_reuse']
        keys=('semantic_reason','semantic_query_ms','semantic_sync_budget_ms','semantic_overlap_lookup_start_elapsed_ns','semantic_overlap_lookup_done_elapsed_ns','semantic_overlap_do_start_elapsed_ns','semantic_overlap_do_return_elapsed_ns','semantic_overlap_cancel_requested_elapsed_ns','semantic_overlap_response_close_elapsed_ns','semantic_overlap_work_released_elapsed_ns','first_visible_ttft_ns','first_visible_ttft_ms','ttft_ns','cache_first_write_unix_ns','request_execution_selected_outcome','request_execution_lookup_joined','request_execution_cleanup_ns','gateway_dispatch_started_elapsed_ms')
        tail.append(dict(sequence=r['sequence'],first32=r['sequence']<32,reused=r['reused'],cohort=r['cohort'],TTFT_ms=r['TTFT_ms'],request_id=rid,pointers=dict(raw_file=str(rawpath),raw_line=rawline,joined_file=str(root/'requests-joined.json'),joined_pointer='/'+str(jindex),gateway_file=str(root/'G/logs/gateway.log'),gateway_line=gline,stage_file=str(root/'G/logs/shared-gpu.log'),stage_line=sline),gateway={k:g[k] for k in keys if k in g},lookup_ms=delta(g,'semantic_overlap_lookup_done_elapsed_ns','semantic_overlap_lookup_start_elapsed_ns'),lookup_done_to_first_write_ms=delta(g,'ttft_ns' if r['reused'] else 'first_visible_ttft_ns','semantic_overlap_lookup_done_elapsed_ns'),cancel_to_release_ms=delta(g,'semantic_overlap_work_released_elapsed_ns','semantic_overlap_cancel_requested_elapsed_ns'),stage=stage,missing_stage_observations=[k for k in ('semantic_observation','gateway_observation','l3_diagnostic','route_decision_evidence') if k not in g]))
    audit=load(root/'clock-and-observer-audit.json')
    assert len(tail)==7 and sum(r['first32'] for r in tail)==ind['arms'][arm]['first32_in_top1pct']
    result[arm]=dict(n=len(raw),P99_ms=cutoff,tail_n=len(tail),first32_in_tail=sum(r['first32'] for r in tail),HIT_in_tail=sum(r['reused'] for r in tail),tail=tail,observer_config_OFF=audit['observer_config_OFF'],observer_fields_absent_in_all_access_rows=audit['observer_fields_absent_in_all_access_rows'],inputs_sha256={str(p):hashlib.sha256(p.read_bytes()).hexdigest() for p in (rawpath,root/'requests-joined.json',root/'G/logs/gateway.log',root/'G/logs/shared-gpu.log')})
(OUT/'round06-negative-tail-measurements.json').write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
for arm,a in result.items():
    print(json.dumps(dict(arm=arm,n=a['n'],P99_ms=a['P99_ms'],first32_in_tail=a['first32_in_tail'],HIT_in_tail=a['HIT_in_tail'],tail=[dict(sequence=t['sequence'],reused=t['reused'],TTFT_ms=t['TTFT_ms'],lookup_ms=t['lookup_ms'],first_write_gap=t['lookup_done_to_first_write_ms'],cancel_release_ms=t['cancel_to_release_ms'],semantic_reason=t['gateway'].get('semantic_reason'),engine_first_ms=t['stage']['first_content_elapsed_ms'],engine_queue_ms=t['stage']['queue_wall_ms'],engine_prefill_ms=t['stage']['prefill_wall_ms'],backend=t['stage']['backend_id'],gpu=t['stage']['gpu_id'],stage_status=t['stage']['status'],raw_line=t['pointers']['raw_line'],gateway_line=t['pointers']['gateway_line'],stage_line=t['pointers']['stage_line']) for t in a['tail']]),ensure_ascii=False))
