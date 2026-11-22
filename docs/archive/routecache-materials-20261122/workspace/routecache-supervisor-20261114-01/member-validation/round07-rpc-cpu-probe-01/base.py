"""Single authorized estimated INT4 integration gate then fresh D/G diagnosis."""
import collections,concurrent.futures as cf,copy,hashlib,json,os,re,shutil,socket,subprocess,sys,threading,time,traceback
from pathlib import Path
import helper as h
from owned_native import Owned
R=Path(__file__).resolve().parent;TEAM=R.parent.parent;AS=R.parent/'attempt-02';NATIVE=R.parent/'realism-int4-validation'
PORTS=[50501,50502,50503,50504,50590,50581,50582,50533,50534,50515]
RUNTIME_ROOT=None;GATEWAY_BINARY=None;DISPATCH_SECONDS=10;SAMPLE_HOOK=None;SAMPLE_JOIN=None
MODEL='RedHatAI/Qwen3.8-27B-INT4';START=time.monotonic();END=START+900
def read(p):return json.loads(Path(p).read_text('utf-8-sig'))
def sha(p):
    with Path(p).open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def save(name,o):
    p=R/name;p.parent.mkdir(parents=True,exist_ok=True);p.write_text(json.dumps(o,ensure_ascii=False,indent=2,allow_nan=False),encoding='utf-8')
def canon(x):return json.dumps(x,ensure_ascii=False,sort_keys=True,separators=(',',':')).encode()
def diff(a,b,p=''):
    if isinstance(a,dict) and isinstance(b,dict):return sum((diff(a.get(k),b.get(k),p+'/'+k) for k in a.keys()|b.keys()),[])
    if isinstance(a,list) and isinstance(b,list) and len(a)==len(b):return sum((diff(x,y,p+'/'+str(i)) for i,(x,y) in enumerate(zip(a,b))),[])
    return [] if a==b else [dict(pointer=p,before=a,after=b)]
def budget(reserve=60):
    if END-time.monotonic()<reserve:raise TimeoutError('window reserve')
def metrics(x):
    x=sorted(v for v in x if isinstance(v,(int,float)))
    def q(t):
        if not x:return None
        f=(len(x)-1)*t;i=int(f);return x[i]+(x[min(i+1,len(x)-1)]-x[i])*(f-i)
    return dict(n=len(x),mean=sum(x)/len(x) if x else None,p50=q(.5),p95=q(.95),p99=q(.99),max=max(x) if x else None)
def estimate(payload):return sum(len(m['content'])+4 for m in payload['messages'])//2+1
def model_payload(payload,side):
    p=copy.deepcopy(payload);assert 'mock_input_units' not in p
    if side=='D':p['model']=MODEL
    return p
def audit(row,label,payload,side,cancel=False):
    row['sent_payload']=payload;row['source_logical_model']='test-retrieval-opt';row['mock_input_units_absent']='mock_input_units' not in payload
    row['nonmodel_parameters_sha256']=hashlib.sha256(canon({k:v for k,v in payload.items() if k!='model'})).hexdigest()
    row['messages_sha256']=hashlib.sha256(canon(payload['messages'])).hexdigest()
    row['cohort']=label['cohort'] if label else 'PRIME';row['expected_answer']=label.get('expected_answer') if label else None
    row['reused']=row.get('cache_status') in ('HIT','MERGED');content=[];models=set();ids=set();roles=done=finish=0;usage=None;invalid=False;postdone=False
    for packet in row.get('packets',[]):
        line=packet['line']
        if not line.startswith('data:'):continue
        if done:postdone=True
        v=line[5:].strip()
        if v=='[DONE]':done+=1;continue
        try:b=json.loads(v)
        except ValueError:invalid=True;continue
        if 'error' in b:invalid=True
        if b.get('model'):models.add(b['model'])
        if b.get('id'):ids.add(b['id'])
        if b.get('usage'):usage=b['usage']
        for choice in b.get('choices',[]):
            delta=choice.get('delta') or {}
            if 'role' in delta:roles+=1;invalid|=delta['role']!='assistant'
            if choice.get('finish_reason') is not None:finish+=1;invalid|=choice['finish_reason']!='stop'
            s=delta.get('content')
            if isinstance(s,str) and s:content.append((packet['perf_ns'],s))
    body=''.join(s for t,s in content);reused=row['reused'];valid_transport=row.get('http_status')==200 and not row.get('error') and not invalid and not postdone and len(ids)==1
    correct_reuse=bool(label) and label['cohort']=='REPEAT' and body==str(label['expected_answer'])
    if reused:valid_body=correct_reuse;row['origin_semantic_correctness']='NOT_APPLICABLE_CACHE_FIXTURE_GT_CHECKED'
    else:
        valid_body=body=='x'*len(content) if cancel else body=='x'*payload['max_tokens'] and len(content)==payload['max_tokens'] and usage==dict(prompt_tokens=estimate(payload),completion_tokens=payload['max_tokens'],total_tokens=estimate(payload)+payload['max_tokens'])
        valid_body=valid_body and bool(models) and models<={MODEL,payload['model']}
        row['origin_semantic_correctness']='NOT_APPLICABLE_SYNTHETIC_X_ONLY'
    row.update(response_models=sorted(models),response_ids=sorted(ids),usage=usage,actual_input_units=usage.get('prompt_tokens') if usage else None,expected_input_units=estimate(payload),correct_reuse=reused and correct_reuse,
        wrong_reuse=reused and not correct_reuse,NEW_reuse=reused and bool(label) and label['cohort']=='NEW',intentional_cancel=cancel)
    if cancel:complete=bool(content) and done==finish==0
    else:complete=bool(content) and done==finish==1
    row['success']=valid_transport and valid_body and complete and roles==1
    row['first_nonempty_content_perf_ns']=content[0][0] if content else None;row['last_nonempty_content_perf_ns']=content[-1][0] if content else None
    row['TTFT_ms']=(content[0][0]-row['start_perf_ns'])/1e6 if content else None
    row['TPOT_ms']=0 if reused and correct_reuse and len(content)==1 and not cancel else (content[-1][0]-content[0][0])/1e6/(usage['completion_tokens']-1) if len(content)>1 and usage and usage.get('completion_tokens',0)>1 else None
    row['mean_ITL_ms']=(content[-1][0]-content[0][0])/1e6/(len(content)-1) if len(content)>1 else 0 if reused and correct_reuse and not cancel else None
    return row
def prepare():
    decision=read(TEAM/'int4-dg-diagnostic01-decision.json');assert decision['cache_read_only'] is False
    assert sha(AS/'bin/gateway.exe')==decision['gateway_sha256'];assert sha(NATIVE/'bin/shared-gpu.exe')==decision['shared_gpu_sha256']
    assert sha(NATIVE/'profiles/qwen38-27b-2xa100-int4.json')==decision['profile_sha256']
    assert sha(AS/'inputs/source.zip')=='724d72ab934febe7a2ec2c73d1b0faf4f4082e240cfc1c156cd663454f997985'
    add=read(TEAM/'member-cache/compatibility-addendum.json');assert add['critical_correction']['runtime_cache_read_only'] is False
    base=read(R.parent/'routing-normalize-round02/A.json');cfg=copy.deepcopy(base)
    cfg['server']['listen']='127.0.0.1:50590'
    for m in cfg['models']:
        m['backend_model']=MODEL
        for i,e in enumerate(m['endpoints']):e['url']=f'http://127.0.0.1:{PORTS[i]}'
    cfg['collector']['metrics_label_filters']=['model_name='+MODEL]
    cfg['cache']['l3']['embedding']['endpoint']='http://127.0.0.1:50581/v1/embeddings'
    cfg['cache']['l3']['reranker']['endpoint']='http://127.0.0.1:50582/rerank'
    cfg['cache']['l3']['reuse_shadow']['endpoint']='http://127.0.0.1:50515/judge'
    cfg['cache']['l3']['vector_store']['address']='http://127.0.0.1:50533'
    assert cfg['routing']['ttft_normalize_ms']==3000 and cfg['routing']['log_decisions'] is False and cfg['cache']['read_only'] is False
    assert cfg['cache']['l3']['sync_budget_ms']==1000 and cfg['cache']['l3']['query_memo']=={'enabled':False}
    save('G0.json',cfg)
    if not (R/'profile').exists():shutil.copytree(NATIVE/'profiles',R/'profile')
    profile=read(NATIVE/'profiles/qwen38-27b-2xa100-int4.json');p=copy.deepcopy(profile)
    for i,x in enumerate(p['replicas']):x['listen']=f'127.0.0.1:{PORTS[i]}'
    save('profile/qwen38-27b-2xa100-int4.json',p)
    source=AS/'inputs/inputs.jsonl';labels=AS/'inputs/labels.jsonl'
    assert sha(source)=='62af4a2b35902adcaa381db9625706380421c1c4853c93ed8140a1d5b440bb98' and sha(labels)=='8db1ce143a8fc705391ab09e6e3176306775b02cd32433103c690eddbcbf89c0'
    inputs=[json.loads(x) for x in source.read_text('utf-8').splitlines()];gold=[json.loads(x) for x in labels.read_text('utf-8').splitlines()]
    assert len(inputs)==len(gold)==65536
    digest=hashlib.sha256()
    for rec in inputs:
        payload=rec['payload'];assert payload['model']=='test-retrieval-opt' and 'mock_input_units' not in payload and payload['max_tokens']==128
        d=model_payload(payload,'D');assert {k:v for k,v in d.items() if k!='model'}=={k:v for k,v in payload.items() if k!='model'}
        digest.update(canon({k:v for k,v in payload.items() if k!='model'})+b'\n')
    prior=read(R.parent/'routing-normalize-round02/A1/requests-audited.json');supported=next(x['sequence'] for x in prior if x['correct_reuse'] and x['cache_layer']=='L3')
    assert gold[supported]['cohort']=='REPEAT' and gold[0]['cohort']=='NEW'
    save('target-freeze.json',dict(user_selected=dict(precision='INT4',GPU_count=2,A100_memory_GB_each=80,backends_per_GPU=2),profile_calibration='estimated',representative_checkpoint=profile['model'],old_receipts_unchanged=True))
    save('preparation.json',dict(status='BOUND_FOR_AUTHORIZED_FUNCTIONAL_THEN_DG',decision_sha256=sha(TEAM/'int4-dg-diagnostic01-decision.json'),source_zip_sha256=sha(AS/'inputs/source.zip'),gateway_sha256=sha(AS/'bin/gateway.exe'),shared_gpu_sha256=sha(NATIVE/'bin/shared-gpu.exe'),original_profile_sha256=sha(NATIVE/'profiles/qwen38-27b-2xa100-int4.json'),runtime_profile_sha256=sha(R/'profile/qwen38-27b-2xa100-int4.json'),G_CFG_sha256=sha(R/'G0.json'),CFG_diff=diff(base,cfg),profile_diff=diff(profile,p),inputs_sha256=sha(source),labels_sha256=sha(labels),nonmodel_ordered_payload_sha256=digest.hexdigest(),supported_GT_sequence=supported,
        bank_source=str(h.OLD/'banks/initial'),bank_receipt_sha256=sha(h.OLD/'banks/INITIAL-RECEIPT.json'),runtime_cache_read_only=False,model_mapping=dict(D=MODEL,G_front='test-retrieval-opt',G_upstream=MODEL),mock_input_units='ABSENT_BOTH',seed='NO_SEED_OPTION_IN_SHARED_GPU; fixed cells/no request PRNG; scheduling remains real wall-clock nondeterminism',ports=PORTS,planned_phases=['functional private bank','fresh D32/60+120;4prime excluded','fresh G32/60+120;4prime excluded'],stage_boundaries='quality failure stops later phases; no resets or readonly bypass',wall_cap_seconds=900,normalizer3000=True,MemoOFF=True,loggingOFF=True,cache1000=True,
        owner_bindings={n:dict(path=str(TEAM/n),sha256=sha(TEAM/n)) for n in ['member-cache/int4-gateway-compatibility.json','member-cache/compatibility-addendum.json','member-routing/realism-int4-v1/integration-handoff.json']},no_formal_or_realGPU_claim=True))
    return cfg,inputs,gold,supported
def status(a,label):
    out=[h.get(p,'/admin/status') for p in PORTS[:4]];h.save('backend-'+label+'.json',out)
    for i,s in enumerate(out):
        assert s['replica_id']==f'mock-{i+1}' and s['gpu_id']==('gpu-0' if i<2 else 'gpu-1') and s['model']==MODEL and s['calibration_status']=='estimated'
        assert s['dropped_stage_logs']==0 and s['inflight']==s['running']+s['waiting']
    return out
ZERO=('running','waiting','inflight','cache_used_bytes','kv_used_bytes','recurrent_used_bytes','context_units','pending_output_units')
def idle(s):return all(s[k]==0 for k in ZERO)
def settle(a,label):
    deadline=time.monotonic()+15
    while True:
        s=status(a,label)
        if all(idle(x) for x in s):return s
        if time.monotonic()>deadline:raise TimeoutError('backend resource return')
        time.sleep(.1)
def setup(name,cfg,cache):
    assert RUNTIME_ROOT is not None and GATEWAY_BINARY is not None,'pending handoff and native grant'
    runtime=RUNTIME_ROOT/name;runtime.mkdir(parents=True);(runtime/'temp').mkdir()
    budget(240);a=R/name;a.mkdir();h.ROOT=a;h.WALL_END=END;h.PORTS=PORTS;h.children=[]
    h.RUNTIME_TEMP=str(runtime/'temp')
    for x in ('logs','raw'):(a/x).mkdir(parents=True)
    h.save('G0.json',cfg);h.save('processes.json',[])
    sampler=subprocess.Popen([sys.executable,'-B',str(R/'sample_resources.py'),str(a)],cwd=R,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,creationflags=subprocess.CREATE_NO_WINDOW)
    phase=dict(a=a,sampler=sampler,owned=None,log=None,cache=cache)
    try:
        env={k:v for k,v in os.environ.items() if not k.upper().startswith(('QDRANT__','LLAMA_ARG_','MAAS_GATEWAY_'))};env.update(GOMAXPROCS='2',TEMP=str(runtime/'temp'),TMP=str(runtime/'temp'))
        log=(a/'logs/shared-gpu.log').open('xb');phase['log']=log
        argv=[str(NATIVE/'bin/shared-gpu.exe'),'-profile',str(R/'profile/qwen38-27b-2xa100-int4.json'),'-mode','serve','-allow-estimated']
        owned=Owned(argv,a,env,log,console=True);phase['owned']=owned
        h.EXTERNAL_PROCESSES=[dict(name='shared-gpu',pid=owned.p.pid,argv=argv,exited=None)]
        h.save('processes.json',h.EXTERNAL_PROCESSES);h.save('shared-process.json',dict(argv=argv,pid=owned.p.pid,creation_filetime=owned.creation_filetime,limits=owned.limits))
        deadline=time.monotonic()+15
        while True:
            try:
                for i,p in enumerate(PORTS[:4]):assert h.get(p,'/health')['replica_id']==f'mock-{i+1}'
                break
            except OSError:
                if time.monotonic()>deadline:raise
                time.sleep(.1)
        initial=status(a,'initial');assert all(idle(s) and s['completed']==s['cancelled']==s['failed']==0 for s in initial)
        if cache:
            if shutil.disk_usage(runtime).free<2300000000:raise RuntimeError('insufficient F runtime space for full private bank plus evidence')
            source=h.OLD/'banks/initial';receipt=h.OLD/'banks/INITIAL-RECEIPT.json';expected=read(receipt)['sha256']
            assert sha(receipt)=='9f3eeda76d6f20329e6565c840233e68ef6d34354c583b9e09aa2a320ceeb152'
            st=runtime/'qdrant/storage';shutil.copytree(source,st)
            actual={str(f.relative_to(st)):sha(f) for f in st.rglob('*') if f.is_file()};assert actual==expected and all((st/p).stat().st_nlink==1 for p in expected)
            h.save('bank-binding.json',dict(runtime_storage=str(st),source=str(source),receipt_sha256=sha(receipt),files=len(actual),all_hashes_match=True,no_hardlinks=True,initial_map=actual))
            q=read(AS/'qdrant/config.yaml');q['service'].update(http_port=50533,grpc_port=50534)
            for k,v in [('storage_path','storage'),('snapshots_path','snapshots'),('temp_path','temp')]:q['storage'][k]=str(runtime/'qdrant'/v)
            h.save('qdrant/config.yaml',q)
            for role,file,port,flags in [('embedding','bge-small-zh-v1.5-f16.gguf',50581,['--embedding','-c','4096','-np','8']),('reranker','bge-reranker-base-q4_k_m.gguf',50582,['--reranking','-c','2048','-np','4'])]:
                h.start(role,[str(AS/'bin/llama-server.exe'),'-m',str(AS/'models'/file),'--host','127.0.0.1','--port',str(port),'--no-webui','-t','4','-ngl','0',*flags,'-tb','4'],port)
            h.start('qdrant',[str(AS/'bin/qdrant.exe'),'--config-path',str(a/'qdrant/config.yaml'),'--disable-telemetry'],50533,'/readyz')
            h.start('judge',[sys.executable,'-B','-u',str(R/'mock_judge.py'),'--host','127.0.0.1','--port','50515','--output',str(a/'judge')],50515)
            h.save('collection-before.json',h.get(50533,'/collections/opt_n11000_v4_hnsw32'))
            h.start('gateway',[str(GATEWAY_BINARY),'-config',str(a/'G0.json'),'-semantic-shutdown-drain','8s'],50590,'/readyz')
            deadline=time.monotonic()+40
            while True:
                s=h.get(50590,'/debug/cache');l3=s['semantic_l3']
                if l3['stage1_index']['ready'] and l3['stage1_index']['entries']==33000 and l3['vectorwarm_ready'] and l3['vectorwarm_entries']==33000 and l3['vectorwarm_errors']==0:break
                if time.monotonic()>deadline:raise TimeoutError('metadata/vectorwarm initial state')
                time.sleep(.2)
            h.save('cache-before.json',s);assert s['lookups']==s['hits']==s['stores']==0
        return phase
    except BaseException:
        close(phase,'SETUP_FAILED');raise
def stages(a):
    out=[]
    for i,line in enumerate((a/'logs/shared-gpu.log').read_text('utf-8',errors='replace').splitlines(),1):
        pos=line.find('{')
        if pos<0:continue
        try:o=json.loads(line[pos:])
        except ValueError:continue
        if o.get('event')=='mock_request_stages':o['log_line']=i;out.append(o)
    return out
def close(phase,state):
    a=phase['a'];error=None;closure=None
    try:
        if phase['cache'] and h.children and h.children[-1][0]=='gateway':
            h.stop_to(len(h.children)-1)
            h.save('collection-after-drain.json',h.get(50533,'/collections/opt_n11000_v4_hnsw32'))
        h.stop_to(0)
    except BaseException:error=traceback.format_exc()
    finally:
        if h.children:
            try:h.stop_to(0)
            except BaseException:error=(error or '')+traceback.format_exc()
        owned=phase['owned']
        if owned is not None:
            try:
                from console_control_v5 import interrupt_owned_console
                sig=interrupt_owned_console(owned.p.pid) if owned.p.poll() is None else None
                owned.wait(30);closure=owned.close();closure['signal_helper_exit']=sig
                assert not closure['forced'] and closure['exit_code']==0 and closure['job_after']['active_processes']==0
            except BaseException:
                error=(error or '')+traceback.format_exc()
                if owned.job is not None:closure=owned.close()
        if phase['log'] is not None:phase['log'].close()
        free=[]
        for p in PORTS:
            try:
                with socket.socket() as s:s.bind(('127.0.0.1',p));free.append(p)
            except OSError:pass
        h.save('shared-closure.json',closure);h.save('execution.json',dict(state=state,error=error));h.save('cleanup.json',dict(all_ports_free=free==PORTS,ports_free=free))
        phase['sampler'].wait(timeout=5)
        if phase['cache'] and (a/'bank-binding.json').exists():
            before=read(a/'bank-binding.json')['initial_map'];st=Path(read(a/'bank-binding.json')['runtime_storage']);after={str(f.relative_to(st)):sha(f) for f in st.rglob('*') if f.is_file()}
            h.save('bank-after.json',dict(files=len(after),added={p:v for p,v in after.items() if p not in before},changed={p:v for p,v in after.items() if p in before and v!=before[p]},deleted=[p for p in before if p not in after],source_bank_not_started=True))
        if error or free!=PORTS:raise RuntimeError(error or 'ports not released')
def call(a,side,payload,label,rid,seq,cancel=False):
    sent=model_payload(payload,side);port=50590 if side=='G' else PORTS[seq%4]
    row=h.request(port,sent,rid,seq,side,cancel=cancel);audit(row,label,sent,side,cancel)
    return row
def functional(cfg,inputs,labels,supported):
    p=setup('functional',cfg,True);a=p['a'];records=[];okay=False
    try:
        row=call(a,'G',inputs[0]['payload'],labels[0],'int4-functional-miss',0);records.append(row);h.save('raw/cases.json',records)
        assert row['success'] and not row['reused'] and row['usage']['completion_tokens']==128,row
        direct=call(a,'D',inputs[0]['payload'],labels[0],'int4-functional-direct-witness',0);records.append(direct);h.save('raw/cases.json',records)
        assert direct['success'] and direct['usage']['prompt_tokens']==row['usage']['prompt_tokens'] and direct['nonmodel_parameters_sha256']==row['nonmodel_parameters_sha256']
        hit=call(a,'G',inputs[supported]['payload'],labels[supported],'int4-functional-hit',supported);records.append(hit);h.save('raw/cases.json',records)
        headers={k.lower():v for k,v in hit.get('headers',{}).items()}
        assert hit['success'] and hit['correct_reuse'] and headers.get('x-cache-layer')=='L3',hit
        before=status(a,'pre-cancel')
        cancel=call(a,'G',inputs[2]['payload'],labels[2],'int4-functional-cancel',2,True);records.append(cancel);h.save('raw/cases.json',records)
        assert cancel['success'] and not cancel['reused'] and labels[2]['cohort']=='NEW'
        final=settle(a,'post-cancel');assert sum(s['cancelled'] for s in final)>sum(s['cancelled'] for s in before)
        h.save('cache-after.json',h.get(50590,'/debug/cache'));h.save('debug-instances.json',h.get(50590,'/debug/instances'))
        okay=True
    finally:close(p,'PASS' if okay else 'FAIL')
    parsed=stages(a);h.save('stages.json',parsed);idx=collections.defaultdict(list)
    for st in parsed:idx[st['request_id']].append(st)
    for row in records:
        rid={k.lower():v for k,v in row['headers'].items()}.get('x-request-id');joined=idx[rid]
        row['actual_stages']=joined
        if not row['reused']:assert len(joined)==1 and joined[0]['gpu_id'] in ('gpu-0','gpu-1')
    log=(a/'logs/gateway.log').read_text('utf-8');drains=[json.loads(l) for l in log.splitlines() if l.startswith('{') and '"semantic_shutdown_drained"' in l]
    assert len(drains)==1 and drains[0]['pending_semantic_tasks']==drains[0]['active_work_after_join']==0 and drains[0]['worker_joined'] and not drains[0]['forced_cancel']
    h.save('result.json',dict(status='PASS_FUNCTIONAL_GATE_ONLY',records=records,drains=drains,supported_original_label_sequence=supported,read_only=False,backend_model_accepted_by_exact_model_service=True))
    return read(a/'result.json')
def arm(name,cfg,inputs,labels):
    p=setup(name,cfg,name=='G');a=p['a'];okay=False;count=0;lock=threading.Lock();failed=threading.Event()
    try:
        primes=[]
        for i in range(4):
            payload=dict(model='test-retrieval-opt',messages=[dict(role='user',content=f'prime diagnostic neutral {i}')],stream=True,max_tokens=128,temperature=0)
            row=call(a,name,payload,None,f'int4-{name}-prime-{i}',i);primes.append(row);h.save('raw/primes.json',primes);assert row['success'] and not row['reused']
        deadline=time.monotonic()+DISPATCH_SECONDS
        business_start_ns=time.perf_counter_ns();h.save('business-clock.json',dict(dispatch_begin_perf_ns=business_start_ns,dispatch_seconds=DISPATCH_SECONDS))
        if SAMPLE_HOOK is not None:SAMPLE_HOOK(a,business_start_ns)
        with (a/'raw/requests.jsonl').open('x',encoding='utf-8') as f:
            def worker(_):
                nonlocal count
                while time.monotonic()<deadline and not failed.is_set():
                    with lock:i=count;count+=1
                    if i>=len(inputs):break
                    row=call(a,name,inputs[i]['payload'],labels[i],f'int4-{name}-{i:06d}',i)
                    with lock:f.write(json.dumps(row,ensure_ascii=False,separators=(',',':'))+'\n');f.flush()
                    if not row['success']:failed.set()
            with cf.ThreadPoolExecutor(max_workers=32) as pool:list(pool.map(worker,range(32)))
        if SAMPLE_JOIN is not None:SAMPLE_JOIN()
        settle(a,'final')
        if name=='G':h.save('cache-after.json',h.get(50590,'/debug/cache'));h.save('debug-instances.json',h.get(50590,'/debug/instances'))
        assert not failed.is_set(),'HTTP/SSE/identity/GT failure: stop later dispatch'
        okay=True
    finally:close(p,'PASS' if okay else 'FAIL')
    parsed=stages(a);h.save('stages.json',parsed);index=collections.defaultdict(list)
    for st in parsed:index[st['request_id']].append(st)
    data=[json.loads(l) for l in (a/'raw/requests.jsonl').read_text('utf-8').splitlines()];audited=[]
    for row in data:
        headers={k.lower():v for k,v in row['headers'].items()};rid=headers.get('x-request-id');actual=index[rid]
        if not row['reused']:
            assert len(actual)==1 and actual[0]['status']=='completed' and actual[0]['output_work_units']==128
            backend=actual[0]['backend_id'];i=int(backend.split('-')[-1])-1
            assert actual[0]['gpu_id']==('gpu-0' if i<2 else 'gpu-1')
            assert row['response_ids']==[f'chatcmpl-mock-{backend}-{rid}']
            if name=='G':assert headers['x-backend-id'] in (f'bench-0-{i+1}',f'bench-1-{i+1}')
        audited.append(dict(sequence=row['sequence'],cohort=row['cohort'],request_id=row['request_id'],actual_request_id=rid,success=row['success'],reused=row['reused'],correct_reuse=row['correct_reuse'],wrong_reuse=row['wrong_reuse'],NEW_reuse=row['NEW_reuse'],cache_status=row.get('cache_status'),cache_layer=headers.get('x-cache-layer'),TTFT_ms=row['TTFT_ms'],TPOT_ms=row['TPOT_ms'],mean_ITL_ms=row['mean_ITL_ms'],actual_input_units=row['actual_input_units'],expected_input_units=row['expected_input_units'],messages_sha256=row['messages_sha256'],nonmodel_parameters_sha256=row['nonmodel_parameters_sha256'],actual_stages=actual))
    h.save('requests-audited.json',audited)
    if name=='G':
        log=(a/'logs/gateway.log').read_text('utf-8');ds=[json.loads(l) for l in log.splitlines() if l.startswith('{') and '"semantic_shutdown_drained"' in l]
        assert len(ds)==1 and ds[0]['pending_semantic_tasks']==ds[0]['active_work_after_join']==0 and ds[0]['worker_joined'] and not ds[0]['forced_cancel']
        h.save('drain.json',ds[0])
    origin=[x for x in audited if not x['reused']];seconds=(max(x['end_perf_ns'] for x in data)-min(x['start_perf_ns'] for x in data))/1e9
    out=dict(arm=name,n=len(data),cohorts=dict(collections.Counter(x['cohort'] for x in data)),TTFT_ms=metrics(x['TTFT_ms'] for x in data),all_request_TPOT_ms=metrics(x['TPOT_ms'] for x in data),origin_TPOT_ms=metrics(x['TPOT_ms'] for x in origin),origin_ITL_ms=metrics(x['mean_ITL_ms'] for x in origin),RPS=len(data)/seconds,receive_seconds=seconds,replay_n=sum(x['correct_reuse'] for x in data),wrong_reuse=sum(x['wrong_reuse'] for x in data),NEW_reuse=sum(x['NEW_reuse'] for x in data),errors=sum(not x['success'] for x in data),origin_replicas=dict(collections.Counter(st['backend_id'] for x in origin for st in x['actual_stages'])),status='PASS_ENGINEERING_ONLY')
    h.save('summary.json',out);return out
def run():
    assert not (R/'functional').exists(),'single-use new window'
    result=dict(status='FAILED_RETAINED',functional=None,arms=[],formal_pairs=0,real_GPU=False)
    try:
        cfg,inputs,labels,supported=prepare()
        for p in PORTS:
            with socket.socket() as s:s.bind(('127.0.0.1',p))
        for name,argv in [('gateway-config',[str(AS/'bin/gateway.exe'),'-config',str(R/'G0.json'),'-check-config']),('runtime-profile',[str(NATIVE/'bin/shared-gpu.exe'),'-profile',str(R/'profile/qwen38-27b-2xa100-int4.json'),'-mode','check','-allow-estimated'])]:
            with (R/(name+'.log')).open('xb') as f:
                job=Owned(argv,R,dict(os.environ,GOMAXPROCS='2'),f)
                try:code=job.wait(15)
                finally:closed=job.close()
            save(name+'.json',dict(argv=argv,exit_code=code,closure=closed));assert code==0 and not closed['forced']
        print('functional START',flush=True);result['functional']=functional(cfg,inputs,labels,supported);print('functional PASS',flush=True)
        for name in ('D','G'):
            print(name+' START',flush=True);result['arms'].append(arm(name,cfg,inputs,labels));save('progress.json',result);print(name+' PASS',flush=True)
        d,g=result['arms'];result['status']='COMPLETE_NEW_ESTIMATED_DG_DIAGNOSIS';result['diagnostic_reductions']=dict(TTFT_P99=1-g['TTFT_ms']['p99']/d['TTFT_ms']['p99'],all_request_mean_TPOT=1-g['all_request_TPOT_ms']['mean']/d['all_request_TPOT_ms']['mean'])
    except BaseException:result['error']=traceback.format_exc()
    finally:
        result['elapsed_seconds']=time.monotonic()-START;result['calibration']='estimated';result['runtime_cache_read_only']=False
        result['limitations']=['new isolated resource scenario; no comparison to old Mock scores','GT independent synthetic fixture; origin x is not semantic answer correctness','no true GPU/model weights/calibration','shared-profile resource/alias effects observed under current G0, no strategy optimization']
        save('result.json',result);print(json.dumps(dict(status=result['status'],arms=[a['arm'] for a in result['arms']],error=result.get('error')),ensure_ascii=False),flush=True)
    return 0 if result['status']=='COMPLETE_NEW_ESTIMATED_DG_DIAGNOSIS' else 1
if __name__=='__main__':
    raise SystemExit('Library only; use prepared controller after handoff and grant')
