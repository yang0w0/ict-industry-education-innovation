"""Offline recheck of native JSON, direct raw SSE, stage and resource receipts."""
import hashlib,json
from pathlib import Path
R=Path(__file__).resolve().parent
def read(p):return json.loads(Path(p).read_text('utf-8-sig'))
def sha(p):
    with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
result=read(R/'result.json');native=read(R/'native-result.json');rows=[]
for i in range(4):
    rid=f'int4-functional-mock-{i+1}';raw=read(R/'raw'/(rid+'.json'));contents=[];first=last=None;done=finish=roles=usage_count=0;ids=set()
    for p in raw['packets']:
        if not p['line'].startswith('data:'):continue
        s=p['line'][5:].strip()
        if s=='[DONE]':done+=1;continue
        b=json.loads(s);ids.add(b['id'])
        if 'usage' in b:usage_count+=1
        for choice in b.get('choices',[]):
            delta=choice.get('delta') or {}
            if 'role' in delta:roles+=1;assert delta['role']=='assistant'
            if 'content' in delta:
                assert delta['content']=='x';contents.append(delta['content']);first=p['perf_ns'] if first is None else first;last=p['perf_ns']
            if choice.get('finish_reason') is not None:finish+=1;assert choice['finish_reason']=='stop'
    assert ids=={f'chatcmpl-mock-mock-{i+1}-{rid}'}
    assert len(contents)==8 and done==finish==roles==usage_count==1 and raw['usage']==dict(prompt_tokens=256,completion_tokens=8,total_tokens=264)
    assert abs((first-raw['start_perf_ns'])/1e6-raw['TTFT_ms'])<1e-8
    assert abs((last-first)/1e6/7-raw['TPOT_ms'])<1e-8
    rows.append(dict(case=rid,complete=True,content_events=8,input_mock_units=256,output_mock_units=8,first_content_timer_exact=True,raw_sha256=sha(R/'raw'/(rid+'.json'))))
negative=read(R/'raw/wrong-model.json');assert negative['http_status']==400 and json.loads(negative['body'])['error']['type']=='mock_error'
cancel=read(R/'raw/int4-cancel-mock-1.json');assert cancel['client_socket_closed'] and cancel['planned_cancel'] and cancel['content_events']==1 and not cancel['done'] and not cancel['finish']
initial=read(R/'snapshots/initial.json');active=read(R/'snapshots/cancel-active.json');final=read(R/'snapshots/final.json')
assert active[0]['running']>0 and active[0]['cache_used_bytes']>0
for i,s in enumerate(final):
    assert s['replica_id']==f'mock-{i+1}' and s['gpu_id']==('gpu-0' if i<2 else 'gpu-1')
    assert all(s[k]==0 for k in ('running','waiting','inflight','cache_used_bytes','kv_used_bytes','recurrent_used_bytes','context_units','pending_output_units','failed','dropped_stage_logs'))
    assert s['completed']==1 and s['cancelled']==(1 if i==0 else 0)
assert result['all_ports_free'] and not result['service_closure']['forced'] and result['service_closure']['exit_code']==0 and result['service_closure']['job_after']['active_processes']==0
assert all(s['exit_code']==0 and not s['closure']['forced'] and s['closure']['job_after']['active_processes']==0 for s in native['steps'])
assert sha(R/'bin/shared-gpu.exe')==native['binary_sha256']
out=dict(status='OFFLINE_RECOMPUTATION_PASS',complete_rows=rows,wrong_model_expected_400=True,intentional_cancel_verified_by_active_and_final_native_counters=True,
    all_resources_zero=True,all_native_jobs_terminal=True,all_ports_free=True,cache_reuse_correctness='NOT_APPLICABLE_NO_GATEWAY_OR_CACHE',real_GPU_performance='NOT_MEASURED')
(R/'recomputed.json').write_text(json.dumps(out,ensure_ascii=False,indent=2),encoding='utf-8')
print(json.dumps(dict(status=out['status'],complete=4,negative400=1,cancel=1),ensure_ascii=False))
