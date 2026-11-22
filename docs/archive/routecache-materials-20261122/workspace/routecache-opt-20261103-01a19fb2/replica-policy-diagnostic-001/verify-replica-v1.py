"""Closed-only native512 full protocol; three original Mock logs stay separate."""
from pathlib import Path
from collections import Counter,defaultdict
import gzip,json,re,sys
BASE=Path(__file__).resolve().parents[1];sys.path.insert(0,str(BASE))
import independent_verify as strict
import matrix_timed_controller_v4 as inherited
from matrix_timed_verify_v2 import rows
from native_phase_log_gate_v1 import verify as phase_verify
from record_end_observation_gate_v2 import verify as marker_verify
from helpers import sha as _sha
COUNT=512
def sha(p):return _sha(Path(p))

def owned_resources_closed(batch,base):
    import probe_db_archive_001 as closed
    life=[json.loads(s) for s in (base/'lifecycle.jsonl').read_text('utf-8').splitlines()];starts=[r for r in life if r.get('event')=='PROCESS_STARTED'];backend={(r['pid'],r['create_time']) for r in starts}
    if len(starts)!=7 or len(backend)!=7:raise ValueError('Exact seven backend producer identities missing')
    window=json.loads((batch/'window.json').read_text('utf-8'));native=(window.get('aiperf_pid'),window.get('aiperf_create_time'));identities={};witnesses={}
    for sample in rows(batch/'resources.jsonl'):
        for r in sample['processes']:
            key=(r['pid'],r['create_time']);o=r.get('ownership') or {};kind=o.get('kind');root=(o.get('root_pid'),o.get('root_create_time'))
            if kind=='controller_capture':continue
            if kind not in ('native_root','native_descendant','backend_root','backend_descendant') or not o.get('witness') or o.get('reason') is not None:raise ValueError('Observed process lacks actual ownership witness')
            if (kind.startswith('native_') and root!=native) or (kind.startswith('backend_') and root not in backend):raise ValueError('Observed ancestry is not bound to original native/backend producer')
            if kind in ('native_root','backend_root') and key!=root:raise ValueError('Producer PID/creation identity mismatch')
            state=closed.original_process_state(*key)
            if state['state'] not in ('original_exited','pid_absent_original_exited','pid_reused_original_exited'):raise ValueError('Observed original native/backend/launcher remains live or unknown')
            identities[key]=state;witnesses[key]=o
    if native not in identities or not backend.issubset(identities):raise ValueError('Original native root or backend producer absent from sampled closure set')
    return {'passed':True,'source_sha256':{'resources':sha(batch/'resources.jsonl'),'lifecycle':sha(base/'lifecycle.jsonl'),'window':sha(batch/'window.json')},'actual_observed_identities':[{'pid':pid,'create_time':ct,'ownership':witnesses[(pid,ct)],'current_original_process_observation':state} for (pid,ct),state in identities.items()],'unobserved_worker_facts':None,'scope':'Every actually observed non-controller PID/ctime with explicit source-bound ancestry witness; no creation-age or role-only inference. Not a universal process creation trace.'}

def write_new(p,v):
    with Path(p).open('x',encoding='utf-8') as f:json.dump(v,f,ensure_ascii=False,indent=2)

def stage_union(batch,traces,full):
    headers={};units={}
    for row in traces:
        head={str(k).lower():v for k,v in row['trace_data']['response_headers'].items()};rid=head['x-request-id']
        if rid in headers:raise ValueError('Duplicate Gateway request ID across actual client UUIDs')
        headers[rid]=row['metadata']['conversation_id'];units[rid]=row['metrics']['usage_completion_tokens']['value']
    primes={};prime_sources={}
    for i in range(1,5):
        path=batch/f'native/prime/source-{i:02d}.json';p=json.loads(path.read_text('utf-8'));rid=p.get('response_request_id')
        if type(rid) is not str or not rid or rid in headers or rid in primes or p.get('status')!=200 or p.get('sse_done') is not True:raise ValueError('Each of four prime response request IDs must be witnessed and disjoint')
        primes[rid]=p;prime_sources[str(path)]=sha(path)
    audit=strict.Audit();access={};prime_access={}
    for _,r in audit.lines(strict.choose_file(batch/'native/gateway.stdout.log'),allow_banner=True):
        if isinstance(r,dict) and r.get('msg')=='request' and r.get('request_id') in headers:
            if r['request_id'] in access:raise ValueError('Duplicate selected Gateway access request')
            access[r['request_id']]=r
        elif isinstance(r,dict) and r.get('msg')=='request' and r.get('path')=='/v1/chat/completions':
            rid=r.get('request_id')
            if rid not in primes or rid in prime_access:raise ValueError('Unexpected/duplicate non-native business RPC, cannot silently exclude as a prime')
            prime_access[rid]=r
    if set(access)!=set(headers):raise ValueError('Incomplete selected Gateway stage population')
    if set(prime_access)!=set(primes):raise ValueError('Four prime Gateway access IDs incomplete')
    stages=defaultdict(list);prime_stages=defaultdict(list);sources={**prime_sources};node_counts=Counter()
    for name,node in [('mock','mock-a'),('mock-2','mock-b'),('mock-3','mock-c')]:
        path=strict.choose_file(batch/f'native/{name}.stderr.log');sources[str(path)]=sha(path)
        opener=gzip.open if strict.gzip_encoded(path) else open
        with opener(path,'rt',encoding='utf-8') as stream:
            for line in stream:
                text=re.sub(r'^\d{4}/\d{2}/\d{2} \d{2}:\d{2}:\d{2} ','',line, count=1)
                if not text.lstrip().startswith('{'):continue
                r=json.loads(text)
                if not isinstance(r,dict) or r.get('event')!='mock_request_stages':continue
                if r.get('backend_id')!=node:raise ValueError('Mock stage emitter node identity mismatch')
                rid=r.get('request_id')
                if rid in headers:stages[rid].append(r);node_counts[node]+=1
                elif rid in primes:prime_stages[rid].append(r)
                else:raise ValueError('Unexpected Mock RPC outside all512 native IDs and four witnessed prime IDs')
    for rid in primes:
        hits=prime_stages[rid]
        if len(hits)!=1 or hits[0].get('status')!='completed' or hits[0].get('backend_id')!=prime_access[rid].get('backend_id'):raise ValueError('Four prime backend RPC populations do not close')
    selected=[]
    for rid,row in access.items():
        hits=stages.get(rid,[])
        if row.get('cache_status')=='MISS':
            if len(hits)!=1 or hits[0].get('status')!='completed' or hits[0].get('backend_id')!=row.get('backend_id') or hits[0].get('output_work_units')!=units[rid]:raise ValueError('MISS lacks exactly one matching complete original backend stage')
            selected.append({'request_id':rid,'label_id':headers[rid],'backend_id':hits[0]['backend_id'],'client_completion_units':units[rid],'stage':hits[0]})
        elif hits:raise ValueError('Unexpected measured backend attempt behind cache reuse; retain evidence for attribution')
    expected=full['counts']['backend_generation_diagnostic_requests']
    if len(selected)!=expected or sum(node_counts.values())!=expected or audit.issues:raise ValueError('Three-node backend generation population does not close')
    for path,digest in sources.items():
        if sha(path)!=digest:raise ValueError('Original Mock stage source changed during read')
    return {'passed':True,'source_sha256':sources,'selected_backend_generation_requests':len(selected),'per_node_generation_counts':dict(node_counts),'excluded_exact_prime_response_request_ids':list(primes),'requests':selected,'count_scope':'Exact measured request-ID union of three separate original logs; four response-header-witnessed primes excluded individually; all other RPCs rejected, not an arrival rate.'}

def verify_closed(batch,root,base):
    batch=Path(batch);root=Path(root);base=Path(base);owned=owned_resources_closed(batch,base);write_new(batch/'owned-resource-identity-closure.json',owned);phase=phase_verify(batch,cap=COUNT,duration=None);write_new(batch/'native-phase-log-verification.json',phase)
    if phase.get('passed') is not True:raise RuntimeError('Original native count512 phase capture incomplete')
    full=strict.verify(batch,'l3',COUNT,labels=root/'labels.jsonl',inputs=root/'requests.jsonl',protocol=root/'protocol.json');write_new(batch/'independent-verification.json',full)
    if full.get('passed') is not True:raise RuntimeError('Full ID/header/access/cache/SSE/usage/raw/trace verification failed')
    expected={};ordinals=set();planned=[json.loads(s) for s in (root/'requests.jsonl').read_text('utf-8').splitlines()]
    for row in rows(batch/'artifacts/profile_export_raw.jsonl'):
        meta=row['metadata'];uid=meta['x_request_id'];start=row['start_perf_ns'];ordinal=meta['session_num']
        if uid in expected or type(start) is not int or start<=0 or type(ordinal) is not int or ordinal in ordinals or not 0<=ordinal<COUNT or meta['conversation_id']!=planned[ordinal]['session_id'] or meta['was_cancelled'] is not False:raise ValueError('Native raw UUID/start/ordinal/label/cancel mismatch')
        expected[uid]=start;ordinals.add(ordinal)
    if len(expected)!=COUNT or ordinals!=set(range(COUNT)):raise ValueError('Actual fixed512 native population incomplete')
    marker=marker_verify(batch/'artifacts/native-record-end-v1',expected,expected_count=COUNT);write_new(batch/'record-end-observation-verification.json',marker)
    if marker.get('passed') is not True:raise RuntimeError('Original native read-marker coverage incomplete')
    import native_end_functional_pilot as parent_gate
    parent_gate.bind_parent_closure_to_gate(phase['parent_closure'],marker)
    write_new(batch/'native-processor-ownership-verification.json',inherited.processor_links(batch,{'strict_result':full,'expected_UUID_start':expected,'issued_count':COUNT},marker))
    traces=list(rows(batch/'artifacts/profile_export.jsonl'));stage=stage_union(batch,traces,full);write_new(batch/'three-node-stage-verification.json',stage)
    from matrix_timed_verify_v2 import gateway_observations
    observed=gateway_observations(batch,traces);write_new(batch/'gateway-observation-verification.json',observed)
    if observed.get('passed') is not True:raise ValueError('Inherited Gateway/workflow/slot observation contract failed')
    return {'passed':True,'phase':phase,'strict_result':full,'marker':marker,'stage_union':stage,'owned_resource_closure':owned,'gateway_observations':observed,'issued_count':COUNT,'expected_UUID_start':expected,'score_eligible':False,'formal_acceptance':False}
