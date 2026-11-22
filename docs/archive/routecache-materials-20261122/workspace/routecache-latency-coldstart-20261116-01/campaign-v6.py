"""One owned 60-second C64 AIPerf regression window; existing evidence is read-only."""
import copy, hashlib, importlib.util, json, os, shutil, subprocess, sys, time, traceback, types
from pathlib import Path
import psutil

sys.dont_write_bytecode = True
R = Path(__file__).resolve().parent / sys.argv[2]
W = R.parent.parent
OLD = W / 'rc4030-perf/long01'
FIXTURE = W / 'routecache-l3-fast-design-20261116-01/long-round-06'
SOURCE = Path(sys.argv[1]).resolve(strict=True)
CUDA = FIXTURE.parent / 'gpu-runtime/b11175-cuda124/llama-server.exe'

def read(p): return json.loads(Path(p).read_text(encoding='utf-8-sig'))
def sha(p):
    with Path(p).open('rb') as stream: return hashlib.file_digest(stream, 'sha256').hexdigest()
def save(name, obj): (R/name).write_bytes((json.dumps(obj,ensure_ascii=False,indent=2)+'\n').encode('utf-8'))
def load(name,path):
    spec=importlib.util.spec_from_file_location(name,path)
    module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module);return module
def replace_one(text, old, new):
    assert text.count(old)==1,(old,text.count(old))
    return text.replace(old,new)
def source_files():
    paths=subprocess.check_output(['git','ls-files','-co','--exclude-standard','-z'],cwd=SOURCE).split(b'\0')
    names=sorted({p.decode('utf-8') for p in paths if p})
    return {n:sha(SOURCE/n) for n in names if n.startswith(('cmd/','internal/','services/mock-backend/')) or n in ('go.mod','go.sum')}

def main():
    assert not (R/'manifest.json').exists(), 'Do not overwrite an earlier attempt'
    original=read(OLD/'manifest.json')
    tag=sys.argv[2]; token=tag.split('-')[0]; concurrency=int(token[1:-1]); variant=token[-1]
    assert variant in 'CQEF' and concurrency in (64,256)
    for folder in ('bin','configs','runs','temp','mmap'): (R/folder).mkdir(parents=True,exist_ok=True)
    arm=copy.deepcopy(next(a for a in original['arms'] if a['name']==f'C{concurrency}B'))
    arm.update(name=tag,gateway_binary=str(R/'bin/gateway.exe'),reference=None,sequence_global=1,
               order=1,block='single',block_index=1,pair_id='LATENCY_SCREEN',phase='latency-aware',
               title=tag+' current source, full gateway, 60 seconds')
    shutil.copyfile(OLD/'configs'/f'C{concurrency}B.json',R/'configs'/(tag+'.json'))
    if variant!='C':
        cfg=read(R/'configs'/(tag+'.json'))
        cfg['routing']['latency_aware']={'enabled':variant in 'QEF','wait_enabled':variant in 'QEF','early_feedback_enabled':variant in 'EF','cold_start_enabled':variant=='F','cold_coverage_enabled':variant=='F','min_cluster_inflight':96 if variant=='F' else 0}
        if variant in 'QEF': cfg['routing']['max_concurrency_per_instance']=200
        if variant in 'QEF': cfg['routing']['queue'].update(enabled=True,retry_interval_ms=5)
        (R/'configs'/(tag+'.json')).write_text(json.dumps(cfg,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    shutil.copyfile(OLD/'runtimes/gateway_full.json',R/'reranker-runtime.json')
    runner_text=(FIXTURE/'effective-runner.py').read_text(encoding='utf-8')
    for old,new in [("'--benchmark-duration','600'","'--benchmark-duration','60'"),
                    ("+' 600s START'","+' 60s START'"),('deadline=time.monotonic()+900','deadline=time.monotonic()+260'),
                    ('AIPerf execution cap 900s','AIPerf execution cap 260s')]:
        runner_text=replace_one(runner_text,old,new)
    (R/'effective-runner.py').write_bytes(runner_text.encode('utf-8'))
    analyzer_text=(FIXTURE/'effective-analyzer.py').read_text(encoding='utf-8')
    for old,new in [('configured_dispatch_seconds=600','configured_dispatch_seconds=60'),
                    ('receive_seconds-600','receive_seconds-60'),('dispatch_rps=len(rows)/600','dispatch_rps=len(rows)/60')]:
        analyzer_text=replace_one(analyzer_text,old,new)
    (R/'effective-analyzer.py').write_bytes(analyzer_text.encode('utf-8'))
    prep=types.ModuleType('prepare')
    values=dict(R=R,W=W,SOURCE=Path(original['source']),CLIENT=Path(original['client']),
                INPUT=FIXTURE/'inputs.jsonl',LABELS=FIXTURE/'labels.jsonl',PRIMES=Path(original['primes_path']),
                BIN=Path(original['bin']),gateway_for=lambda a:Path(a['gateway_binary']),save=save,sha=sha)
    for k,v in values.items(): setattr(prep,k,v)
    sys.modules['prepare']=prep
    runner=load('refactor_smoke_runner',R/'effective-runner.py')
    original_start=runner.Arm.start
    def start(owned_arm,role,command):
        command=list(command)
        if role=='embedding':
            command[0]=str(CUDA);command[command.index('-ngl')+1]='99';command.extend(['--device','CUDA0'])
        if role.startswith('mock-'):
            command[0]=str(R/'bin/mock-backend.exe')
            command.extend(['-answer-fixture',str(FIXTURE/'answers.json'),'-answer-fixture-miss','reject'])
        return original_start(owned_arm,role,command)
    runner.Arm.start=start
    before=source_files()
    presaved_cache=W/'routecache-latency-aware-20261116-01/functional-v3/go-cache'
    env=dict(os.environ,PYTHONUTF8='1',CGO_ENABLED='0',GOMAXPROCS='4',GOCACHE=str(presaved_cache),GOFLAGS='-p=4',TEMP=str(R/'temp'),TMP=str(R/'temp'))
    with (R/'build.log').open('xb') as log:
        for binary,package in [('gateway.exe','./cmd/gateway'),('mock-backend.exe','./services/mock-backend')]:
            subprocess.run(['go','build','-o',str(R/'bin'/binary),package],cwd=SOURCE,env=env,stdout=log,stderr=subprocess.STDOUT,check=True)
    assert before==source_files(), 'Source changed while building'
    version=subprocess.check_output([str(prep.CLIENT/'venv/Scripts/python.exe'),'-c',"import importlib.metadata;print(importlib.metadata.version('aiperf'))"],text=True).strip()
    assert version=='0.13.0',version
    manifest=dict(schema='latency-aware-screen-v1',authorization='User requested implementation and validation of C256 routing and beneficial waiting',
                  created_unix=time.time(),source=str(SOURCE),base_commit=subprocess.check_output(['git','rev-parse','HEAD'],cwd=SOURCE,text=True).strip(),
                  source_files=before,gateway_sha256=sha(R/'bin/gateway.exe'),mock_sha256=sha(R/'bin/mock-backend.exe'),
                  aiperf_version=version,arm=arm,window_seconds=60,concurrency=concurrency,grace_seconds=120,
                  config_sha256=sha(R/'configs'/(tag+'.json')),config_reference=f'long01/C{concurrency}B',variant=variant,
                  fixture_sha256=sha(FIXTURE/'answers.json'),input_sha256=sha(prep.INPUT),labels_sha256=sha(prep.LABELS),
                  oracle_sha256=sha(FIXTURE/'oracle.jsonl'),prime_sha256=sha(prep.PRIMES),
                  runtime_sha256=sha(R/'reranker-runtime.json'),runner_sha256=sha(R/'effective-runner.py'),
                  analyzer_sha256=sha(R/'effective-analyzer.py'),harness_sha256=sha(__file__),
                  owned_controller_sha256=sha(prep.SOURCE/'deploy/final/local_stack.py'),
                  baseline_window=False,final_acceptance=False,scope='Fixed truth Mock; real GPU embedding and rerank, no real generation-model claim')
    if variant=='C': assert manifest['config_sha256']==original['config_sha256'][f'C{concurrency}B']
    assert manifest['fixture_sha256']==original['truth_fixture_sha256']
    assert manifest['input_sha256']==original['inputs_sha256'] and manifest['labels_sha256']==original['labels_sha256']
    save('manifest.json',manifest)
    assert runner.free_ports()==runner.PORTS,'Occupied ports; existing processes untouched'
    assert psutil.virtual_memory().available>12*2**30 and psutil.disk_usage(str(R)).free>25*2**30,'Insufficient resource headroom'
    lock=W/'routecache-performance-runtime.lock.json'
    owner=dict(pid=os.getpid(),root=str(R),created_unix=time.time(),request=manifest['authorization'])
    started=time.monotonic();held=[];instance=None;complete=False
    try:
        for path in [lock,R/'runtime.lock.json']:
            with path.open('x',encoding='utf-8') as stream:json.dump(owner,stream)
            held.append(path)
        save('admission.json',dict(owner=owner,ports_free=runner.free_ports(),memory_available=psutil.virtual_memory().available,disk_free=psutil.disk_usage(str(R)).free))
        print('FROZEN '+tag+': current source, full gateway, 60 seconds, original truth fixture',flush=True)
        instance=runner.Arm(arm)
        assert instance.execute(),'Infrastructure failure; attempt retained'
        assert before==source_files(),'Source changed during test'
        analyzer=load('refactor_smoke_analyzer',R/'effective-analyzer.py')
        truth=load('refactor_smoke_truth',FIXTURE.parent/'truth-round-05/make_fixture.py')
        analyzer.truth_request_key=truth.key
        analyzer.truth_fixture_sha256=manifest['fixture_sha256']
        analyzer.truth_oracle={x['session_id']:x for x in analyzer.lines(FIXTURE/'oracle.jsonl')}
        labels={x['session_id']:x for x in analyzer.lines(prep.LABELS)}
        inputs=list(analyzer.lines(prep.INPUT))
        summary,rows=analyzer.analyze_arm(arm,labels,inputs)
        policy=dict(decisions=0,supported=0,redirected=0,voluntary_waits=0,max_samples=0,early_confirmed=0,cold_redirects=0,observe_only=0,coverage=0)
        request_ids={row['request_id'] for row in rows}
        for line in (R/'runs'/tag/'gateway.log').open(encoding='utf-8'):
            try: event=json.loads(line)
            except ValueError: continue
            if event.get('msg')!='request' or event.get('request_id') not in request_ids: continue
            decision=event.get('latency_aware') or {}; prediction=event.get('latency_prediction') or {}
            policy['early_confirmed']+=event.get('latency_early_observation')=='confirmed'
            policy['cold_redirects']+=decision.get('reason')=='cold_start_redirect'
            policy['coverage']+=decision.get('reason')=='cold_start_coverage'
            policy['observe_only']+=decision.get('reason')=='low_load_observe_only'
            policy['decisions']+=bool(decision)
            policy['supported']+=bool(prediction.get('supported'))
            policy['redirected']+=bool(decision.get('redirected'))
            policy['voluntary_waits']+=bool(event.get('latency_wait_recommendation'))
            policy['max_samples']=max(policy['max_samples'],prediction.get('samples',0))
        summary['policy_observation']=policy
        save('policy-observations.json',policy)
        print('POLICY '+json.dumps(policy),flush=True)
        hits=[x for x in rows if x['cached'] and x['truth_correct']]
        summary.update(correct_hits=len(hits),correct_hit_rate=len(hits)/len(rows),
                       correct_repeat_hit_rate=len(hits)/summary['cohort_counts']['REPEAT'],
                       current_binary_sha256=manifest['gateway_sha256'],source_unchanged=True)
        integrity=(summary['status']=='PASS' and 0<summary['timings']['request_dispatch_span_seconds']<=61 and summary['requests']<131072)
        summary['smoke_pass']=integrity
        save('results.json',summary)
        print(json.dumps(dict(status=summary['status'],smoke_pass=integrity,requests=summary['requests'],errors=summary['errors'],
                              correct_hits=len(hits),hit_rate=summary['correct_hit_rate'],repeat_hit_rate=summary['correct_repeat_hit_rate'],
                              ttft=summary['raw_wire_ttft_ms'],tpot=summary['all']['tpot_ms'],rps=summary['native_request_rps'],
                              audit=summary['audit']),ensure_ascii=False),flush=True)
        complete=integrity and (variant not in 'QEF' or policy['supported']>0)
        summary['policy_active_pass']=variant not in 'QEF' or policy['supported']>0
        save('results.json',summary)
    except BaseException:
        save('failure.json',dict(error=traceback.format_exc(),elapsed_seconds=time.monotonic()-started));raise
    finally:
        for path in reversed(held):
            if path.exists() and read(path)==owner:path.unlink()
        live=[] if instance is None else [dict(role=n,pid=p.pid) for n,p,_ in instance.processes if p.poll() is None]
        save('closed.json',dict(complete=complete,elapsed_seconds=time.monotonic()-started,remaining_owned_processes=live,
                               ports_free=runner.free_ports(),global_lease_released=not lock.exists(),
                               owned_process_count=0 if instance is None else len(instance.processes)))
        assert not live and runner.free_ports()==runner.PORTS,'Owned resources not fully closed'
    if not complete:raise SystemExit(2)

if __name__=='__main__':main()
