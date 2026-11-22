"""Serial owned C32 measurements with immutable inputs and ordinary bank copies."""
import argparse
import copy
import json
import shutil
import subprocess
import sys
import threading
import time
import traceback

import httpx
import psutil
import benchlib as b

a=b.a
from pathlib import Path
MEMO_ROOT=Path(__file__).resolve().parents[1]
plan=json.loads((MEMO_ROOT/'PROTOCOL.json').read_text(encoding='utf-8'))
check=json.loads(Path(__import__('os').environ['MEMO_CHECK_RECEIPT']).read_text(encoding='utf-8'))
a.GATEWAY=Path(__import__('os').environ['MEMO_GATEWAY'])
assert a.sha(a.GATEWAY)==check['binary_sha256']
parser=argparse.ArgumentParser()
parser.add_argument('name')
parser.add_argument('--policies',default='G0,G0')
parser.add_argument('--partition',choices=['full','tuning','holdout'],default='full')
parser.add_argument('--batch-size',type=int,default=16)
parser.add_argument('--qualified',help='Use this immutable qualified binary and verify its receipt')
parser.add_argument('--profiles',help='Frozen complete control/candidate profile manifest')
args=parser.parse_args()
b.require_no_parallel_jobs()
if args.qualified:
    qualified=b.ROOT/'qualified'/args.qualified
    qualification=a.read(qualified/'QUALIFIED.json')
    assert a.sha(qualified/'gateway.exe')==qualification['binary_sha256']
    assert a.sha(qualified/'tested-source.zip')==qualification['source_zip_sha256']
    a.GATEWAY=qualified/'gateway.exe'
peer_window=b.ROOT.parent/'routecache-origin-routing-goal-20261113-01/performance-window.json'
if peer_window.exists() and a.read(peer_window).get('state')!='RELEASED':
    raise RuntimeError('peer owns coordinated performance window; wait for verified release')
assert args.batch_size>0
root=MEMO_ROOT/'native'/args.name
root.parent.mkdir(exist_ok=True)
root.mkdir(parents=True,exist_ok=False)
window_path=MEMO_ROOT/'performance-window.json'
if window_path.exists():
    previous=a.read(window_path)
    if previous.get('state')=='ACTIVE' and psutil.pid_exists(previous['pid']) and previous['pid']!=__import__('os').getppid():
        raise RuntimeError('another owned performance window is still live')
window=dict(state='ACTIVE',pid=__import__('os').getpid(),root=str(root),started_unix=time.time(),
    note='Serial C32 benchmark window; please avoid concurrent service benchmarks and CPU-heavy builds. Release requires observed process shutdown, not elapsed ETA.')
window_path.write_text(json.dumps(window,indent=2),encoding='utf-8')
template=b.ROOT/'banks/tagged-template'
assert b.a.read(template/'TAG-RECEIPT.json')['semantic_fields_and_vectors_unchanged']
def bank_hashes(bank):
    return {p.relative_to(bank).as_posix():a.sha(p) for role in ('storage_path','snapshots_path','temp_path')
            for p in sorted((bank/role).rglob('*')) if p.is_file()}
initial_bank_hashes=bank_hashes(template)
b.save(root/'initial-bank-sha256.json',initial_bank_hashes)
policies={
 'G0':None,
 'B':None,
 'retention':dict(delete_ratio=.05,low_watermark=.79,weight_age=.8,weight_frequency=0,weight_never=.2),
 'middle':dict(delete_ratio=.5,low_watermark=.45,weight_age=.1,weight_frequency=.7,weight_never=.2),
 'small':dict(delete_ratio=1,low_watermark=.2,weight_age=.3,weight_frequency=.5,weight_never=.2),
}
policies['guard']=None
policies['retention-guard']=dict(policies['retention'])
policies['retention-wait-guard']=dict(policies['retention'],publication_wait=True)
guard_policies={'guard','retention-guard','retention-wait-guard'}
external_profiles={}
if args.profiles:
    profile_path=b.ROOT/args.profiles
    profile_binding=a.read(profile_path)
    for name,record in profile_binding['profiles'].items():
        path=profile_path.parent/record['path']
        assert a.sha(path)==record['sha256'],'frozen full configuration changed'
        external_profiles[name]=a.read(path)
        eviction=external_profiles[name]['cache']['l3'].get('eviction',{})
        assert not eviction.get('enabled') or eviction['batch_size']==args.batch_size,'batch-size disagrees with frozen config'
        policies[name]=None
policies={name:None for name in ('guard-only','memo-only','Gref','Gref-memo')}
guard_policies=set(policies)
phase=plan['phases'][__import__('os').environ.get('MEMO_PHASE','memo-only')]
order=args.policies.split(',')
assert order==phase['order']
assert all(name in policies for name in order)
split=a.read(b.ROOT/'dataset-split.json')
allowed=set(split.get(args.partition+'_intents',[]))
frozen=b.PRIOR/'r1'
original=a.read(frozen/'manifest.json')
labels=list(a.rows(frozen/'labels.jsonl'))
inputs=list(a.rows(frozen/'inputs.jsonl'))
assert len(labels)==len(inputs)==65536
assert a.sha(frozen/'labels.jsonl')==original['labels_sha256'] and a.sha(frozen/'inputs.jsonl')==original['inputs_sha256']
selected=[]
for index in range(0,len(labels),2):
    assert labels[index]['cohort']=='NEW' and labels[index+1]['cohort']=='REPEAT'
    if args.partition=='full' or labels[index+1]['intent_id'] in allowed:selected.extend([index,index+1])
for filename,rows in [('inputs.jsonl',inputs),('labels.jsonl',labels)]:
    with (root/filename).open('x',encoding='utf-8') as stream:
        for seq,index in enumerate(selected):
            row=copy.deepcopy(rows[index])
            if filename=='labels.jsonl':row.update(original_sequence=row['sequence'],sequence=seq)
            stream.write(json.dumps(row,ensure_ascii=False)+'\n')
b.save(root/'protocol.json',dict(order=order,partition=args.partition,records=len(selected),
    source_profile_sha256=a.sha(b.PRIOR/'full-profile.json'),gateway_sha256=a.sha(a.GATEWAY),
    qualified_version=args.qualified,runner_sha256=a.sha(__import__('pathlib').Path(__file__)),
    complete_profiles_manifest_sha256=a.sha(profile_path) if args.profiles else None,
    complete_profiles=profile_binding['profiles'] if args.profiles else None,
    initial_bank_manifest_sha256=a.sha(root/'initial-bank-sha256.json'),
    template_receipt_sha256=a.sha(template/'TAG-RECEIPT.json'),
    memo_protocol=plan,cpu_profile_enabled=__import__('os').environ.get('MEMO_CPU_PROFILE')=='1',
    concurrency=32,dispatch_seconds=60,grace_seconds=120,
    policy_fixed=None if args.profiles else dict(capacity=35000,high_watermark=.8,new_grace_ms=60000,hit_grace_ms=30000,age_scale_ms=240000,
        frequency_half_life_ms=600000,frequency_scale=4,interval_ms=1000,batch_size=args.batch_size,work_budget_ms=100),
    background_scope='CPU-only BGE4/4 and judge shared within batch; each arm fresh gateway, four fresh Mocks, independent initial bank; no concurrent performance job',
    CPU_basis='0.5 second cumulative process CPU samples; use interval between first HTTP start and last HTTP DONE with sample bracketing uncertainty',
    native_metrics='original native request TTFT/ITL (replay zeros retained); observation-window throughput; exact GT for every reuse'))

def wait_index(self,expected,timeout=90):
    deadline=time.monotonic()+timeout
    while time.monotonic()<deadline:
        stats=self.stats()['semantic_l3']
        index=stats.get('stage1_index',{})
        lifecycle=stats.get('lifecycle',{})
        enabled=bool(self.config['cache']['l3'].get('eviction',{}).get('enabled'))
        disabled=self.config['cache']['l3'].get('disable_vector_snapshot_warm',False)
        result=stats.get('vectorwarm_result')
        terminal=result in {'ready','disabled','timeout','canceled','too_large','incomplete','invalid','error','superseded'}
        if index.get('ready') and index.get('entries',0)>=expected and terminal and (not enabled or lifecycle.get('ready')):
            b.save(self.folder/'index-ready.json',index)
            b.save(self.folder/'vector-warm-settled.json',dict(disabled=disabled,stats={k:v for k,v in stats.items() if k.startswith('vectorwarm_')},lifecycle=lifecycle))
            return
        time.sleep(.2)
    b.save(self.folder/'readiness-failure.json',stats)
    raise TimeoutError('index/vectorwarm/lifecycle startup not settled')
a.Gateway.wait_index=wait_index

profile_threads=[]
original_aiperf_command=a.aiperf_command
def profile_load_command(folder):
    command=original_aiperf_command(folder)
    if __import__('os').environ.get('MEMO_CPU_PROFILE')=='1':
        def capture():
            before=dict(unix=time.time(),monotonic_ns=time.monotonic_ns())
            try:
                with httpx.Client(trust_env=False,timeout=75) as client:
                    response=client.get(a.h.BASE+'/debug/pprof/profile?seconds=60',headers={'Authorization':'Bearer '+a.h.KEY})
                    response.raise_for_status()
                    (folder/'semantic-cpu.pprof').write_bytes(response.content)
                before.update(ok=True,sha256=a.sha(folder/'semantic-cpu.pprof'))
            except Exception as error:before.update(ok=False,error=str(error))
            before.update(end_unix=time.time(),end_monotonic_ns=time.monotonic_ns())
            (folder/'semantic-cpu-profile.json').write_text(json.dumps(before,indent=2),encoding='utf-8')
        thread=threading.Thread(target=capture);thread.start();profile_threads.append(thread)
    return command
a.aiperf_command=profile_load_command


class Sampler:
    def __init__(self,path,dependencies):self.path=path;self.dependencies=dependencies;self.stop=threading.Event();self.thread=None
    def sample(self):
        candidates={proc.pid:role for role,proc,_ in self.dependencies}
        for proc in psutil.process_iter(['name','cmdline']):
            try:
                command=proc.info['cmdline'] or []
                if str(root) not in ' '.join(command):continue
                name=(proc.info['name'] or '').lower()
                if name=='gateway.exe':candidates[proc.pid]='gateway'
                elif name=='mock-backend.exe':candidates[proc.pid]='mock'
                elif name=='qdrant.exe':candidates[proc.pid]='qdrant'
                elif 'aiperf' in name or any('multiprocessing' in item for item in command):candidates[proc.pid]='load_client'
            except (psutil.NoSuchProcess,psutil.AccessDenied):pass
        sample=dict(monotonic_ns=time.monotonic_ns(),unix=time.time(),processes=[])
        for pid,role in candidates.items():
            try:
                proc=psutil.Process(pid);cpu=proc.cpu_times();io=proc.io_counters();mem=proc.memory_info()
                sample['processes'].append(dict(pid=pid,role=role,cpu_seconds=cpu.user+cpu.system,rss_bytes=mem.rss,
                    read_bytes=io.read_bytes,write_bytes=io.write_bytes,threads=proc.num_threads()))
            except (psutil.NoSuchProcess,psutil.AccessDenied):pass
        return sample
    def work(self):
        lifecycle=self.path.with_name('lifecycle-observations.jsonl')
        with self.path.open('x',encoding='utf-8') as stream, lifecycle.open('x',encoding='utf-8') as observations:
            next_stats=0
            while True:
                stream.write(json.dumps(self.sample())+'\n');stream.flush()
                if time.monotonic()>=next_stats:
                    try:
                        with httpx.Client(trust_env=False,timeout=.2) as client:
                            response=client.get(a.h.BASE+'/debug/cache',headers={'Authorization':'Bearer '+a.h.KEY})
                            if response.status_code==200:
                                value=response.json().get('semantic_l3',{})
                                observations.write(json.dumps(dict(unix=time.time(),monotonic_ns=time.monotonic_ns(),
                                    lifecycle=value.get('lifecycle'),rpc=value.get('rpc'),
                                    vectorwarm={k:v for k,v in value.items() if k.startswith('vectorwarm_')}))+'\n')
                                observations.flush()
                    except httpx.HTTPError:pass
                    next_stats=time.monotonic()+1
                if self.stop.wait(.5):break
    def __enter__(self):self.thread=threading.Thread(target=self.work);self.thread.start();return self
    def __exit__(self,*unused):self.stop.set();self.thread.join()

dependencies=[];results=[]
try:
    for item in a.read(b.OLD/'dependencies/processes.json'):
        if item['role'] not in ('embedding','reranker'):continue
        command=list(item['command'])
        if '-tb' not in command:command.extend(['-tb','4'])
        port=28181 if item['role']=='embedding' else 28182
        proc,log=b.start(root,item['role'],command,f'http://127.0.0.1:{port}/health',[port])
        dependencies.append((item['role'],proc,log))
    judge=root/'mock_judge.py'
    shutil.copyfile(b.PRIOR/'mock_judge.py',judge)
    assert a.sha(judge)==a.sha(b.OLD/'aiperf-hit30-c64-20261112-01/mock_judge.py')
    proc,log=b.start(root,'judge',[sys.executable,'-B','-u',str(judge),'--host','127.0.0.1','--port','29115','--output',str(root/'judge-audit')],'http://127.0.0.1:29115/health',[29115])
    dependencies.append(('judge',proc,log))
    for number,name in enumerate(order,1):
        b.require_no_parallel_jobs()
        if peer_window.exists() and a.read(peer_window).get('state')!='RELEASED':
            raise RuntimeError('peer window became ACTIVE; stop before admitting another arm')
        arm=root/f'{number:02d}-{name}';arm.mkdir()
        face='baseline' if name=='B' else 'gateway'
        q=None;ql=None
        try:
            if face=='gateway':
                bank=arm/'bank';bank.mkdir()
                for role in ('storage_path','snapshots_path','temp_path'):shutil.copytree(template/role,bank/role)
                copied=bank_hashes(bank)
                b.save(arm/'initial-copy-sha256.json',dict(files=copied,matched=copied==initial_bank_hashes))
                assert copied==initial_bank_hashes,'private initial bank differs bytewise from template'
                b.qconfig(bank);q,ql=b.start_q(bank)
                assert a.h.count(b.COLLECTION)==33000
            for filename in ('inputs.jsonl','labels.jsonl'):shutil.copyfile(root/filename,arm/filename)
            configs={f:b.bound_config(copy.deepcopy(b.PROFILE['face_configs'][f])) for f in ('baseline','gateway')}
            if name in external_profiles:
                configs['gateway']=copy.deepcopy(external_profiles[name])
            elif policies[name] is not None:
                configs['gateway']['cache']['l3']['eviction']=dict(enabled=True,owner=b.OWNER,exclusive_collection=True,
                    capacity=35000,high_watermark=.8,strategy='weighted',new_grace_ms=60000,hit_grace_ms=30000,
                    age_scale_ms=240000,frequency_half_life_ms=600000,frequency_scale=4,interval_ms=1000,batch_size=args.batch_size,work_budget_ms=100,**policies[name])
            if name not in external_profiles and name in guard_policies:
                configs['gateway']['cache']['l3']['answer_guard']=dict(enabled=True,max_answer_bytes=4096)

            control_name='Gref' if name.startswith('Gref') else 'guard-only'
            control_spec=plan['frozen_controls'][control_name]
            control_path=MEMO_ROOT/control_spec['path']
            assert a.sha(control_path)==control_spec['sha256']
            configs['gateway']=b.bound_config(json.loads(control_path.read_text(encoding='utf-8-sig')))
            l3=configs['gateway']['cache']['l3']
            if not l3['eviction'].get('enabled'):
                l3['eviction'].update(owner=plan['owner'],exclusive_collection=True,publication_wait=False)
            l3['query_memo']=dict(plan['query_memo'],enabled=name in ('memo-only','Gref-memo'))
            manifest=dict(schema='lifecycle-real-c32-v1',collection=b.COLLECTION,configs=configs,nodes=original['nodes'],
                gateway_sha256=a.sha(a.GATEWAY),mock_sha256=a.sha(a.MOCK),aiperf_executable_sha256=a.sha(a.AIPERF),
                inputs_sha256=a.sha(arm/'inputs.jsonl'),labels_sha256=a.sha(arm/'labels.jsonl'),
                positive_queries_sha256=original['positive_queries_sha256'],partition=args.partition,policy=name)
            b.save(arm/'manifest.json',manifest)
            b.save(arm/'judge-before.json',httpx.get('http://127.0.0.1:29115/status',trust_env=False).json())
            print(f'{number}/{len(order)} {name}: starting',flush=True)
            with Sampler(arm/'process-samples.jsonl',dependencies):a.run_arm(arm,manifest,face)
            summary=a.analyze_arm(arm,face,{row['session_id']:row for row in a.rows(arm/'labels.jsonl')})
            semantic=summary['cache_after'].get('semantic_l3',{})
            life=semantic.get('lifecycle')
            shutdown=[]
            for line in (arm/face/'instance/gateway.log').open(encoding='utf-8'):
                try:record=json.loads(line)
                except ValueError:continue
                if record.get('msg')=='semantic_shutdown_drained':shutdown.append(record)
            runtime_checks=dict(maintenance_errors_zero=life is None or life['errors']==0,
                managed_capacity_bounded=life is None or life['groups']<=configs['gateway']['cache']['l3'].get('eviction',{}).get('capacity',35000),
                point_metadata_bounded=life is None or life['points']<=50000,
                worker_joined_empty_within_8s=face=='baseline' or bool(shutdown) and all(
                    r.get('worker_joined') and r.get('active_work_after_join')==0 and r.get('pending_semantic_tasks')==0
                    and not r.get('forced_cancel') and r.get('elapsed_ms',8001)<=8000 for r in shutdown))
            b.save(arm/'runtime-health.json',dict(checks=runtime_checks,passed=all(runtime_checks.values()),
                eviction_deleted=life is not None and life['deleted_groups']>0,
                coverage_note='Deletion totals alone do not prove sufficient exposure during HTTP load; timeline and per-window observations must be checked.'))
            b.save(arm/'judge-after.json',httpx.get('http://127.0.0.1:29115/status',trust_env=False).json())
            result=dict(arm=arm.name,policy=name,checks_pass=summary['all_checks_pass'] and all(runtime_checks.values()),
                requests=summary['groups']['ALL']['dispatched'],errors=summary['groups']['ALL']['errors'],
                correct_l3_hit_rate=summary['positive_correct_l3_hit_rate'],native_ttft=summary['native']['time_to_first_token'],
                lifecycle=summary['cache_after'].get('semantic_l3',{}).get('lifecycle'))
            results.append(result)
            (root/'results.json').write_text(json.dumps(results,indent=2,ensure_ascii=False),encoding='utf-8')
            print(json.dumps(result),flush=True)
            if not result['checks_pass']:raise RuntimeError('arm correctness/accounting/runtime-health checks failed')
        finally:
            if q is not None:b.a.close_owned(q,ql,arm/'bank/qdrant-closed.json')
    b.save(root/'COMPLETE.json',dict(all_checks_pass=True,arms=len(results)))
except BaseException as error:
    b.save(root/'FAILED.json',dict(error=str(error),traceback=traceback.format_exc()))
    raise
finally:
    for role,proc,log in reversed(dependencies):a.close_owned(proc,log,root/(role+'-closed.json'))
    for thread in profile_threads:thread.join()
    window.update(state='RELEASED',released_unix=time.time(),shared_dependencies_stopped=all(proc.poll() is not None for _,proc,_ in dependencies))
    window_path.write_text(json.dumps(window,indent=2),encoding='utf-8')
