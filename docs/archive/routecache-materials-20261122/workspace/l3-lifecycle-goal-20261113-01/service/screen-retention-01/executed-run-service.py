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
parser=argparse.ArgumentParser()
parser.add_argument('name')
parser.add_argument('--policies',default='G0,G0')
parser.add_argument('--partition',choices=['full','tuning','holdout'],default='full')
args=parser.parse_args()
root=b.ROOT/'service'/args.name
root.mkdir(parents=True,exist_ok=False)
window_path=b.ROOT/'performance-window.json'
if window_path.exists():
    previous=a.read(window_path)
    if previous.get('state')=='ACTIVE' and psutil.pid_exists(previous['pid']):
        raise RuntimeError('another owned performance window is still live')
window=dict(state='ACTIVE',pid=__import__('os').getpid(),root=str(root),started_unix=time.time(),
    note='Serial C32 benchmark window; please avoid concurrent service benchmarks and CPU-heavy builds. Release requires observed process shutdown, not elapsed ETA.')
window_path.write_text(json.dumps(window,indent=2),encoding='utf-8')
template=b.ROOT/'banks/tagged-template'
assert b.a.read(template/'TAG-RECEIPT.json')['semantic_fields_and_vectors_unchanged']
policies={
 'G0':None,
 'B':None,
 'retention':dict(delete_ratio=.05,low_watermark=.79,weight_age=.8,weight_frequency=0,weight_never=.2),
 'middle':dict(delete_ratio=.5,low_watermark=.45,weight_age=.1,weight_frequency=.7,weight_never=.2),
 'small':dict(delete_ratio=1,low_watermark=.2,weight_age=.3,weight_frequency=.5,weight_never=.2),
}
order=args.policies.split(',')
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
    template_receipt_sha256=a.sha(template/'TAG-RECEIPT.json'),
    concurrency=32,dispatch_seconds=60,grace_seconds=120,
    policy_fixed=dict(capacity=35000,high_watermark=.8,new_grace_ms=60000,hit_grace_ms=30000,age_scale_ms=240000,
        frequency_half_life_ms=600000,frequency_scale=4,interval_ms=1000,batch_size=128,work_budget_ms=100),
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
        arm=root/f'{number:02d}-{name}';arm.mkdir()
        face='baseline' if name=='B' else 'gateway'
        q=None;ql=None
        try:
            if face=='gateway':
                bank=arm/'bank';bank.mkdir()
                for role in ('storage_path','snapshots_path','temp_path'):shutil.copytree(template/role,bank/role)
                b.qconfig(bank);q,ql=b.start_q(bank)
                assert a.h.count(b.COLLECTION)==33000
            for filename in ('inputs.jsonl','labels.jsonl'):shutil.copyfile(root/filename,arm/filename)
            configs={f:b.bound_config(copy.deepcopy(b.PROFILE['face_configs'][f])) for f in ('baseline','gateway')}
            if policies[name] is not None:
                configs['gateway']['cache']['l3']['eviction']=dict(enabled=True,owner=b.OWNER,exclusive_collection=True,
                    capacity=35000,high_watermark=.8,strategy='weighted',new_grace_ms=60000,hit_grace_ms=30000,
                    age_scale_ms=240000,frequency_half_life_ms=600000,frequency_scale=4,interval_ms=1000,batch_size=128,work_budget_ms=100,**policies[name])
            manifest=dict(schema='lifecycle-real-c32-v1',collection=b.COLLECTION,configs=configs,nodes=original['nodes'],
                gateway_sha256=a.sha(a.GATEWAY),mock_sha256=a.sha(a.MOCK),aiperf_executable_sha256=a.sha(a.AIPERF),
                inputs_sha256=a.sha(arm/'inputs.jsonl'),labels_sha256=a.sha(arm/'labels.jsonl'),
                positive_queries_sha256=original['positive_queries_sha256'],partition=args.partition,policy=name)
            b.save(arm/'manifest.json',manifest)
            b.save(arm/'judge-before.json',httpx.get('http://127.0.0.1:29115/status',trust_env=False).json())
            print(f'{number}/{len(order)} {name}: starting',flush=True)
            with Sampler(arm/'process-samples.jsonl',dependencies):a.run_arm(arm,manifest,face)
            summary=a.analyze_arm(arm,face,{row['session_id']:row for row in a.rows(arm/'labels.jsonl')})
            b.save(arm/'judge-after.json',httpx.get('http://127.0.0.1:29115/status',trust_env=False).json())
            result=dict(arm=arm.name,policy=name,checks_pass=summary['all_checks_pass'],
                requests=summary['groups']['ALL']['dispatched'],errors=summary['groups']['ALL']['errors'],
                correct_l3_hit_rate=summary['positive_correct_l3_hit_rate'],native_ttft=summary['native']['time_to_first_token'],
                lifecycle=summary['cache_after'].get('semantic_l3',{}).get('lifecycle'))
            results.append(result)
            (root/'results.json').write_text(json.dumps(results,indent=2,ensure_ascii=False),encoding='utf-8')
            print(json.dumps(result),flush=True)
            if not summary['all_checks_pass']:raise RuntimeError('arm correctness/accounting checks failed')
        finally:
            if q is not None:b.a.close_owned(q,ql,arm/'bank/qdrant-closed.json')
    b.save(root/'COMPLETE.json',dict(all_checks_pass=True,arms=len(results)))
except BaseException as error:
    b.save(root/'FAILED.json',dict(error=str(error),traceback=traceback.format_exc()))
    raise
finally:
    for role,proc,log in reversed(dependencies):a.close_owned(proc,log,root/(role+'-closed.json'))
    window.update(state='RELEASED',released_unix=time.time(),shared_dependencies_stopped=all(proc.poll() is not None for _,proc,_ in dependencies))
    window_path.write_text(json.dumps(window,indent=2),encoding='utf-8')
