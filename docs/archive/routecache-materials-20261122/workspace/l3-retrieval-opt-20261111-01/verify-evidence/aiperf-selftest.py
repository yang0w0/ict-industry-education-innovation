"""Offline counterfeit-export probes for the benchmark's evidence validator."""
from datetime import datetime,timezone
import hashlib
import importlib.util
import json
from pathlib import Path
import sys

HOME=Path(__file__).resolve().parent
sys.path.insert(0,str(HOME.parent))
spec=importlib.util.spec_from_file_location('comparison',HOME.parent/'aiperf_compare.py')
comparison=importlib.util.module_from_spec(spec);spec.loader.exec_module(comparison)
ROOT=HOME/('selftest-'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ'))
ROOT.mkdir()

def save(path,value):comparison.save(path,value)
def jsonl(path,items):path.write_text(''.join(json.dumps(item,ensure_ascii=False)+'\n' for item in items),encoding='utf-8')

def fixture(case,mutation=None,face='gateway'):
    root=ROOT/case;folder=root/face;artifact=folder/'aiperf';artifact.mkdir(parents=True)
    labels={};native=[];raw=[];stages=[]
    for index,cohort in enumerate(('NEW','REPEAT')):
        session=f'{cohort}-00000';client=f'client-{index}';server=f'gateway-{index}'
        prompt='unique large integer addition' if cohort=='NEW' else 'known question paraphrase'
        expected='1700000000000' if cohort=='NEW' else 'known correct gold answer'
        labels[session]=dict(sequence=index,session_id=session,cohort=cohort,expected_answer=expected,
            prompt_sha256=hashlib.sha256(prompt.encode()).hexdigest())
        hit=cohort=='REPEAT' and face=='gateway';layer='L3' if hit else None
        answer=expected if hit else 'synthetic Mock-origin output'
        if mutation=='wrong_positive' and hit:answer='plausible but incorrect cached answer'
        if mutation=='NEW_hit' and cohort=='NEW':hit=True;layer='L3';answer=expected
        if mutation=='L1_disguised' and hit:layer='L1'
        payload=dict(model=comparison.h.MODEL,messages=[dict(role='user',content=prompt)],temperature=0,max_tokens=128,stream=True)
        meta=dict(conversation_id=session,x_request_id=client,benchmark_phase='profiling',was_cancelled=False)
        start=1000000000+index*1000;end=start+1000000
        headers={'X-Request-Id':server,'X-Cache-Status':'HIT' if hit else 'MISS','X-Semantic-Query-Ms':'10'}
        if layer:headers['X-Cache-Layer']=layer
        native.append(dict(metadata=meta,metrics={'time_to_first_token':dict(value=1.0),'request_latency':dict(value=2.0)},
            trace_data=dict(response_headers=headers,request_headers_sent_ns=start,response_receive_end_ns=end)))
        body=dict(id='fixture' if hit else 'chatcmpl-mock-mock-1-abc',choices=[dict(delta=dict(content=answer),finish_reason='stop')],
            usage=dict(completion_tokens=16 if hit else 128))
        raw.append(dict(metadata=meta,status=200,start_perf_ns=start,payload=payload,
            responses=[dict(perf_ns=end,packets=[dict(name='data',value=json.dumps(body))]),dict(perf_ns=end,packets=[dict(name='data',value='[DONE]')])]))
        if not hit:stages.append(dict(event='mock_request_stages',request_id=server,status='completed',output_work_units=128,decode_wall_ms=1024))
    jsonl(artifact/'profile_export.jsonl',native);jsonl(artifact/'profile_export_raw.jsonl',raw)
    save(artifact/'profile_export_aiperf.json',dict(is_complete=True,aiperf_version='0.13.0',request_count=dict(avg=2),completed_request_count=dict(avg=2)))
    manifest=dict(nodes=[dict(node_id=f'mock-{i+1}',base_ms=120 if i<2 else 260,tpot_ms=8 if i<2 else 14,rng_seed=20261111+i) for i in range(4)])
    save(root/'manifest.json',manifest)
    initial=[dict(node_id=node['node_id'],base_latency_ms=node['base_ms'],tpot_ms=node['tpot_ms'],rng_seed=node['rng_seed'],
        queue_threshold=16,queue_slope_ms=40,max_queue_delay_ms=1500,max_inflight=200,tokens_range=[128,128],model_name=comparison.h.MODEL,
        tpot_batch_profile='legacy',tpot_batch_threshold=6,tpot_batch_slope=.08,tpot_max_multiple=4,deterministic_request_seed=True,
        error_rate=0,overload_rate=0,unavailable_rate=0,completed=0,inflight=0) for node in manifest['nodes']]
    final=[dict(node,completed=len(stages) if node['node_id']=='mock-1' else 0) for node in initial]
    save(folder/'receipt.json',dict(state='finished',aiperf_exit_code=0,initial_status=initial,final_status=final))
    save(folder/'cache-after.json',dict(semantic_l3=dict(stores=0),layer_hits=dict(L1=0,L2=0,MERGED=0),l1_admissions=0))
    jsonl(folder/'mock-1.log',stages)
    return comparison.analyze_arm(root,face,labels)

checks={}
for face in ('baseline','gateway'):
    result=fixture('valid-'+face,face=face)
    checks['valid_'+face+'_passes']=result['all_checks_pass']
    if face=='gateway':checks['valid_gold_hit_counted']=result['groups']['REPEAT']['correct_l3_hits']==1
for mutation,field in [('wrong_positive','no_wrong_reuse'),('NEW_hit','no_NEW_reuse'),('L1_disguised','cache_hits_are_L3')]:
    result=fixture(mutation,mutation)
    checks[mutation+'_rejected']=not result['all_checks_pass'] and result['checks'][field] is False
assert all(checks.values()),checks
save(ROOT/'selftest.json',dict(status='PASS',checks=checks,http_requests=0,owned_services_started=0))
print(json.dumps(dict(status='PASS',checks=checks,output=str(ROOT))))
