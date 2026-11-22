"""One serial local engineering D/G baseline. All mutable state stays here."""
import concurrent.futures as cf
import collections
import copy
import hashlib
import http.client
import json
import os
from pathlib import Path
import shutil
import socket
import subprocess
import sys
import threading
import time
import traceback
import zipfile

ROOT = Path(__file__).resolve().parent
BASE = next(p for p in ROOT.parents if (p/'routecache-origin-routing-goal-20261113-01').is_dir())
OLD = BASE / 'routecache-origin-routing-goal-20261113-01'
PORTS = [49111,49112,49113,49114,49090,49181,49182,49333,49334,49115]
MODEL='test-retrieval-opt'
KEY='sk-opt-test-main'
ASSETS = Path(__file__).resolve().parent.parent/'attempt-02'
WALL_END = float('inf')
EXTERNAL_PROCESSES=[]
children=[]
def save(name,value):
    p=ROOT/name;p.parent.mkdir(parents=True,exist_ok=True)
    p.write_text(json.dumps(value,ensure_ascii=False,indent=2,allow_nan=False),encoding='utf-8')
def read(p):return json.loads(Path(p).read_text('utf-8-sig'))
def sha(p):
    with Path(p).open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def get(port,path):
    c=http.client.HTTPConnection('127.0.0.1',port,timeout=3)
    try:
        c.request('GET',path,headers={'Authorization':'Bearer '+KEY});r=c.getresponse();b=r.read()
        if r.status!=200:raise RuntimeError((port,path,r.status,b[:100]))
        try:return json.loads(b)
        except ValueError:return {'raw_text':b.decode('utf-8')}
    finally:c.close()
def start(name,argv,port,path='/health'):
    log=(ROOT/'logs'/f'{name}.log').open('xb')
    info=subprocess.STARTUPINFO();info.dwFlags|=subprocess.STARTF_USESHOWWINDOW;info.wShowWindow=0
    env={k:v for k,v in os.environ.items() if not k.upper().startswith(('QDRANT__','LLAMA_ARG_','MAAS_GATEWAY_'))}
    env.update(GOMAXPROCS='4',MAAS_GATEWAY_ENABLE_TEST_CACHE_FIXTURE='0',MAAS_GATEWAY_ENABLE_L3_DIAGNOSTICS='0',
        NO_PROXY='127.0.0.1,localhost',TEMP=getattr(sys.modules[__name__],'RUNTIME_TEMP',str(ROOT/'runtime/temp')),TMP=getattr(sys.modules[__name__],'RUNTIME_TEMP',str(ROOT/'runtime/temp')),PYTHONDONTWRITEBYTECODE='1')
    save('environment/'+name+'.json',dict(sha256=hashlib.sha256(json.dumps(env,sort_keys=True).encode()).hexdigest(),controlled={k:env[k] for k in ('GOMAXPROCS','MAAS_GATEWAY_ENABLE_TEST_CACHE_FIXTURE','MAAS_GATEWAY_ENABLE_L3_DIAGNOSTICS','NO_PROXY','TEMP','TMP','PYTHONDONTWRITEBYTECODE')},removed_prefixes=['QDRANT__','LLAMA_ARG_','MAAS_GATEWAY_']))
    p=subprocess.Popen(argv,cwd=ROOT,env=env,stdin=subprocess.DEVNULL,stdout=log,stderr=subprocess.STDOUT,
        creationflags=subprocess.CREATE_NEW_CONSOLE,startupinfo=info)
    children.append((name,p,log))
    save('processes.json',EXTERNAL_PROCESSES+[dict(name=n,pid=p.pid,argv=p.args,exited=p.poll()) for n,p,l in children])
    deadline=min(time.monotonic()+90,WALL_END-200)
    while time.monotonic()<deadline:
        if p.poll() is not None:raise RuntimeError(f'{name} exited {p.returncode}')
        try:get(port,path);return p
        except (OSError,ValueError,RuntimeError):time.sleep(.2)
    raise TimeoutError(name+' readiness')
def stop_to(count):
    from console_control_v5 import interrupt_owned_console
    closed=[]
    while len(children)>count:
        n,p,l=children.pop();forced=False
        sig=None
        if p.poll() is None:
            sig=interrupt_owned_console(p.pid)
            try:p.wait(timeout=20)
            except subprocess.TimeoutExpired:forced=True;p.kill();p.wait(timeout=5)
        l.close();closed.append(dict(name=n,pid=p.pid,exit_code=p.returncode,forced=forced,signal_helper=sig))
    existing=read(ROOT/'closures.json') if (ROOT/'closures.json').exists() else []
    save('closures.json',existing+closed)
    if any(x['forced'] or x['exit_code'] not in (0,3221225786) for x in closed):raise RuntimeError('abnormal shutdown '+str(closed))
def remap(x):
    if isinstance(x,dict):return {k:remap(v) for k,v in x.items()}
    if isinstance(x,list):return [remap(v) for v in x]
    if isinstance(x,str):
        for a,b in {28090:49090,28181:49181,28182:49182,28333:49333,29115:49115,29111:49111,29112:49112,29113:49113,29114:49114}.items():x=x.replace(f'127.0.0.1:{a}',f'127.0.0.1:{b}')
    return x
def stage():
    if (ROOT/'plan.json').exists():
        save('qdrant/config.yaml',read(ROOT/'qdrant/config.json'))
        return read(ROOT/'G0.json')
    for p in ['bin','models','source','runtime/temp','logs','raw','inputs','qdrant']:(ROOT/p).mkdir(parents=True,exist_ok=True)
    candidate=BASE/'routecache-parallel-20261113/answer/joint-candidate-891-893-892-c07-02'
    archive=candidate/'delivery/source.zip'
    assert sha(archive)=='724d72ab934febe7a2ec2c73d1b0faf4f4082e240cfc1c156cd663454f997985'
    shutil.copy2(archive,ROOT/'inputs/source.zip')
    with zipfile.ZipFile(ROOT/'inputs/source.zip') as z:
        for item in z.infolist():
            assert (ROOT/'source'/item.filename).resolve().is_relative_to(ROOT/'source')
        z.extractall(ROOT/'source')
    public=BASE/'routecache-parallel-20261113/e2e/versions/joint-public-w1r2-20261114-02/bin'
    for f in ('gateway.exe','mock-backend.exe'):shutil.copy2(public/f,ASSETS/'bin'/f)
    for f in ('console_control_v5.py','mock_judge.py'):shutil.copy2(OLD/'tools'/f,ROOT/f)
    for f in ('inputs.jsonl','labels.jsonl'):shutil.copy2(OLD/'inputs'/f,ROOT/'inputs'/f)
    shutil.copy2(BASE/'tools/l3/qdrant/qdrant.exe',ASSETS/'bin/qdrant.exe')
    for f in (BASE/'tools/l3/llamacpp-cuda').iterdir():
        if f.is_file() and (f.suffix=='.dll' or f.name=='llama-server.exe'):shutil.copy2(f,ASSETS/'bin'/f.name)
    for f in ('bge-small-zh-v1.5-f16.gguf','bge-reranker-base-q4_k_m.gguf'):shutil.copy2(BASE/'tools/l3/models'/f,ROOT/'models'/f)
    initial=OLD/'banks/initial'
    shutil.copytree(initial,ROOT/'qdrant/storage')
    expected=read(OLD/'banks/INITIAL-RECEIPT.json')['sha256']
    assert all(sha(ROOT/'qdrant/storage'/f)==h for f,h in expected.items())
    save('bank-copy.json',dict(files=len(expected),source=str(initial),private_copy_hashes_match=True,no_hardlinks=all((ROOT/'qdrant/storage'/f).stat().st_nlink==1 for f in expected)))
    q=read(OLD/'runs/routing-v12-cap16-screen-02/01-G-R0/qdrant/qdrant.yaml')
    q['service'].update(http_port=49333,grpc_port=49334)
    for k,v in [('storage_path','storage'),('snapshots_path','snapshots'),('temp_path','temp')]:q['storage'][k]=str(ROOT/'qdrant'/v)
    save('qdrant/config.json',q)
    save('qdrant/config.yaml',q)
    g0=BASE/'l3-lifecycle-goal-20261113-01/control-profiles-v13-891-01/G0.json'
    cfg=remap(read(g0));save('G0.json',cfg)
    save('plan.json',dict(status='AUTHORIZED_ENGINEERING_ONLY',source_zip_sha256=sha(archive),gateway_sha256=sha(ASSETS/'bin/gateway.exe'),
        mock_sha256=sha(ASSETS/'bin/mock-backend.exe'),source=str(candidate/'source'),frozen_G0_sha256=sha(g0),private_CFG_sha256=sha(ROOT/'G0.json'),
        inputs_sha256=sha(ROOT/'inputs/inputs.jsonl'),labels_sha256=sha(ROOT/'inputs/labels.jsonl'),
        workload='frozen engineering 65536; formal48K uses different model/answers and is not substituted',
        physical_mock_processes=4,logical_G0_endpoints=8,D_direct_round_robin_physical=4,ports=PORTS,
        order=['D','G'],concurrency=32,dispatch_seconds=60,grace_seconds=120,prime_excluded_per_arm=4,
        timer='HTTP send start perf_counter_ns to first nonempty delta.content; body chunks timestamps retained; TPOT=(last-first)/(completion_units-1); all-request mean, proven replay zero only',
        source_rebuild='not required: reuse actual90002 public-qualified binary, SHA verified',
        limits=dict(total_wall_seconds=900,startup_seconds_per_service=90,per_request_seconds=30,cleanup_seconds_per_process=20,planned_disk_upper_GiB=8,cores_per_Go_process=4),
        changes_from_G0=['loopback ports only; no routing/cache tuning'],
        observation='Mock diagnostic-timings enabled identically D/G for per-request origin stages; no policy change',
        cleanup='retain original Popen handles, CTRL_BREAK hidden-console helper, wait20 then handle kill recorded FAIL; stop all own processes in finally; bind every port after stop',
        exact_entry=[sys.executable,'-B',str(ROOT/'diagnose.py'),'run'],formal_acceptance=False))
    return cfg
def mock_commands(arm):
    return [[str(ASSETS/'bin/mock-backend.exe'),'-addr',f'127.0.0.1:{49111+i}','-node-id',f'mock-{i+1}',
        '-model-name',MODEL,'-base-latency-ms',str(120 if i<2 else 260),'-tpot-ms',str(8 if i<2 else 14),
        '-tokens-min','128','-tokens-max','128','-queue-threshold','16','-queue-slope-ms','40',
        '-max-queue-delay-ms','1500','-max-inflight','200','-prefix-cache-capacity','0','-rng-seed',str(20261111+i),
        '-deterministic-request-seed','-diagnostic-timings'] for i in range(4)]
def request(port,payload,ident,seq,arm,prime=False,cancel=False):
    record=dict(arm=arm,sequence=seq,request_id=ident,prime=prime,port=port)
    c=http.client.HTTPConnection('127.0.0.1',port,timeout=120);r=None;packets=[];content=[];first=last=None;units=None;done=False;finish=False
    began=time.perf_counter_ns();record['start_perf_ns']=began
    try:
        c.request('POST','/v1/chat/completions',json.dumps(payload,ensure_ascii=False).encode(),
            {'Content-Type':'application/json','Authorization':'Bearer '+KEY,'X-Request-ID':ident})
        r=c.getresponse();record.update(http_status=r.status,headers=dict(r.getheaders()),headers_perf_ns=time.perf_counter_ns())
        while True:
            raw=r.readline();stamp=time.perf_counter_ns()
            if not raw:break
            packets.append(dict(perf_ns=stamp,line=raw.decode('utf-8')))
            if not raw.startswith(b'data:'):continue
            value=raw[5:].strip()
            if value==b'[DONE]':done=True;continue
            body=json.loads(value)
            if body.get('usage'):units=body['usage'].get('completion_tokens')
            for choice in body.get('choices',[]):
                finish|=choice.get('finish_reason') is not None
                delta=choice.get('delta') or {};s=delta.get('content')
                if 'role' in delta and delta['role']!='assistant':record['role_error']=True
                if isinstance(s,str) and s:
                    first=stamp if first is None else first;last=stamp;content.append((stamp,s))
            if cancel and first is not None:break
        record.update(answer=''.join(s for t,s in content),done=done,finish=finish,completion_units=units,content_events=len(content),
            ttft_ms=(first-began)/1e6 if first else None,itl_ms=[(content[i][0]-content[i-1][0])/1e6 for i in range(1,len(content))],
            tpot_ms=(last-first)/1e6/(units-1) if first and len(content)>1 and isinstance(units,int) and units>1 else None)
        cache=record['headers'].get('X-Cache-Status',record['headers'].get('x-cache-status',''))
        record['cache_status']=cache
        if len(content)==1 and cache in ('L1_HIT','L2_HIT','L3_HIT','HIT'):record['tpot_ms']=0;record['replay_zero_proof']='complete body single-event cache HIT'
    except BaseException as e:record['error']=repr(e)
    finally:
        if r is not None:r.close()
        c.close();record['end_perf_ns']=time.perf_counter_ns()
    record['packets']=packets
    return record
def arm_run(arm,inputs,labels,cfg):
    prior=len(children)
    try:
        commands=mock_commands(arm);save(f'{arm}/commands.json',commands)
        for i,cmd in enumerate(commands):start(f'{arm}-mock-{i+1}',cmd,49111+i)
        if arm=='G':
            start('G-gateway',[str(ASSETS/'bin/gateway.exe'),'-config',str(ROOT/'G0.json'),'-semantic-shutdown-drain','8s'],49090,'/readyz')
            deadline=time.monotonic()+40
            while time.monotonic()<deadline:
                stats=get(49090,'/debug/cache');l3=stats.get('semantic_l3',{});idx=l3.get('stage1_index',{})
                if idx.get('ready') and idx.get('entries',0)>=33000 and l3.get('vectorwarm_ready') and l3.get('vectorwarm_entries',0)>=33000 and l3.get('vectorwarm_errors')==0:break
                time.sleep(.3)
            else:raise TimeoutError('G0 metadata index readiness')
            save('G/cache-before.json',stats)
        save(f'{arm}/mock-initial.json',[get(p,'/admin/status') for p in PORTS[:4]])
        with (ROOT/f'raw/{arm}-prime.jsonl').open('x',encoding='utf-8') as f:
            for i in range(4):
                prime=dict(model=MODEL,messages=[dict(role='user',content=f'prime diagnostic neutral {i}')],stream=True,max_tokens=128,temperature=0)
                row=request(49090 if arm=='G' else 49111+i,prime,f'{arm}-prime-{i}',-1,arm,True)
                f.write(json.dumps(row,ensure_ascii=False)+'\n')
                assert row.get('http_status')==200 and row.get('done') and row.get('finish'),row
                if arm=='D':
                    assert row['headers'].get('X-Mock-Node')==f'mock-{i+1}' and row['answer'].startswith(f'[mock:mock-{i+1}]'),row
        lock=threading.Lock();counter=0;deadline=time.monotonic()+60;failed=threading.Event()
        with (ROOT/f'raw/{arm}.jsonl').open('x',encoding='utf-8') as f:
            def worker(worker_id):
                nonlocal counter
                while time.monotonic()<deadline and not failed.is_set():
                    with lock:i=counter;counter+=1
                    if i>=len(inputs):break
                    row=request(49090 if arm=='G' else 49111+i%4,inputs[i]['payload'],f'rcdiag-{arm}-{i:06d}',i,arm)
                    expected=labels[i]['expected_answer'];row['cohort']=labels[i]['cohort'];row['expected_answer']=expected
                    reused=row.get('cache_status','') in ('HIT','MERGED')
                    row['answer_correct']=row.get('answer','')==str(expected) if reused else None
                    row['wrong_reuse']=reused and (row['cohort']=='NEW' or not row['answer_correct'])
                    row['new_reuse']=row['cohort']=='NEW' and reused
                    row['origin_mock_body_valid']=row.get('answer','').startswith('[mock:mock-') if not reused else None
                    row['success']=row.get('http_status')==200 and row.get('done') and row.get('finish') and not row['wrong_reuse'] and not row.get('role_error') and not row['new_reuse'] and (reused or row['origin_mock_body_valid'])
                    with lock:f.write(json.dumps(row,ensure_ascii=False,separators=(',',':'))+'\n');f.flush()
                    if not row['success']:failed.set()
            with cf.ThreadPoolExecutor(max_workers=32) as pool:list(pool.map(worker,range(32)))
        save(f'{arm}/mock-final.json',[get(p,'/admin/status') for p in PORTS[:4]])
        if arm=='G':save('G/cache-after.json',get(49090,'/debug/cache'))
        if failed.is_set():raise RuntimeError(arm+' correctness failure; stopped later dispatch')
    finally:stop_to(prior)
def run():
    started=time.monotonic()
    try:
        for port in PORTS:
            with socket.socket() as s:s.bind(('127.0.0.1',port))
        cfg=stage()
        commands=[]
        for role,file,port,flags in [('embedding','bge-small-zh-v1.5-f16.gguf',49181,['--embedding','-c','4096','-np','8']),('reranker','bge-reranker-base-q4_k_m.gguf',49182,['--reranking','-c','2048','-np','4'])]:
            commands.append((role,[str(ASSETS/'bin/llama-server.exe'),'-m',str(ROOT/'models'/file),'--host','127.0.0.1','--port',str(port),'--no-webui','-t','4','-ngl','0',*flags,'-tb','4'],port,'/health'))
        commands.extend([('qdrant',[str(ASSETS/'bin/qdrant.exe'),'--config-path',str(ROOT/'qdrant/config.yaml'),'--disable-telemetry'],49333,'/readyz'),
            ('judge',[sys.executable,'-B','-u',str(ROOT/'mock_judge.py'),'--host','127.0.0.1','--port','49115','--output',str(ROOT/'judge')],49115,'/health')])
        save('dependency-commands.json',commands)
        for name,cmd,port,path in commands:start(name,cmd,port,path)
        save('dependency-probes.json',dict(embedding=get(49181,'/health'),reranker=get(49182,'/health'),qdrant=get(49333,'/collections'),judge=get(49115,'/health')))
        inputs=[json.loads(l) for l in (ROOT/'inputs/inputs.jsonl').read_text('utf-8').splitlines()]
        labels=[json.loads(l) for l in (ROOT/'inputs/labels.jsonl').read_text('utf-8').splitlines()]
        for arm in ['D','G']:
            print('starting '+arm,flush=True);arm_run(arm,inputs,labels,cfg);print('completed '+arm,flush=True)
        save('execution.json',dict(status='COMPLETE_ENGINEERING_ONLY',elapsed_seconds=time.monotonic()-started))
    except BaseException:
        save('execution.json',dict(status='FAILED_RETAINED',error=traceback.format_exc(),elapsed_seconds=time.monotonic()-started));raise
    finally:
        try:stop_to(0)
        finally:
            free=[]
            for port in PORTS:
                try:
                    with socket.socket() as s:s.bind(('127.0.0.1',port));free.append(port)
                except OSError:pass
            save('cleanup.json',dict(ports_free=free,all_ports_free=free==PORTS,retained_processes=len(children),elapsed_seconds=time.monotonic()-started))
if __name__=='__main__':
    assert sys.argv[1:] == ['run']
    run()
