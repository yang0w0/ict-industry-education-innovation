"""Public-HTTP local simulation; defaults to one 60-second C32 window."""
import argparse
import collections
import concurrent.futures
import hashlib
import http.client
import http.server
import json
import math
import os
from pathlib import Path
import socket
import shutil
import subprocess
import sys
import threading
import time
import urllib.request
import yaml

ROOT=Path(__file__).resolve().parent
parser=argparse.ArgumentParser(description=__doc__)
parser.add_argument('--repo',required=True,type=Path)
parser.add_argument('--arm',required=True,choices=['baseline','candidate'])
parser.add_argument('--gateway',required=True,type=Path)
parser.add_argument('--mock',required=True,type=Path)
parser.add_argument('--output-root',type=Path,default=ROOT/'minute-tests')
parser.add_argument('--seconds',type=float,default=60)
parser.add_argument('--concurrency',type=int,default=32)
parser.add_argument('--vector-query-ms',type=float,default=20,help='Simulated vector query delay in milliseconds; does not change gateway code')
parser.add_argument('--tail-race',choices=['off'],default='off',help='89594e7 has no tail race implementation')
parser.add_argument('--source-manifest',type=Path,help='Optional build manifest; retained verbatim with its hash')
parser.add_argument('--source-root',type=Path,help='Frozen production source tree verified by source-manifest; config still comes from repo')
args=parser.parse_args()
if args.source_root and not args.source_manifest:parser.error('source-root requires source-manifest')
if not math.isfinite(args.seconds) or args.seconds<=0 or args.concurrency<=0:parser.error('seconds and concurrency must be finite and positive')
if not math.isfinite(args.vector_query_ms) or args.vector_query_ms<0:parser.error('vector-query-ms must be finite and nonnegative')
REPO=args.repo.resolve()
gateway=args.gateway.resolve();mock=args.mock.resolve()
for path in [gateway,mock,REPO/'config/config.l3-complete.example.yaml']:
    if not path.is_file():parser.error('missing file: '+str(path))
OUT=args.output_root.resolve()/(time.strftime('%Y%m%d-%H%M%S')+'-'+args.tail_race+'-'+str(os.getpid()))
OUT.mkdir(parents=True,exist_ok=False)
shutil.copy2(Path(__file__),OUT/'minute_probe.executed.py')
if args.source_manifest:shutil.copy2(args.source_manifest.resolve(),OUT/'build-manifest.supplied.json')
if args.source_manifest:
    build=json.loads(args.source_manifest.read_text(encoding='utf-8'))
    assert hashlib.sha256(gateway.read_bytes()).hexdigest() in {item['sha256'] for item in build['builds']}, 'binary is not in supplied build manifest'
    source_root=args.source_root.resolve() if args.source_root else REPO
    assert all(hashlib.sha256((source_root/name).read_bytes()).hexdigest()==digest for name,digest in build['source_files'].items()), 'build source has drifted'
KEY='sk-minute-local-only'
counts=collections.Counter()
lock=threading.Lock()
embed_slots=threading.Semaphore(4)
class Dependency(http.server.BaseHTTPRequestHandler):
    protocol_version='HTTP/1.1'
    def log_message(self,*args):pass
    def handle(self):
        try:super().handle()
        except ConnectionError:
            with lock:counts['connection_closed']+=1
    def run_request(self):
        raw=self.rfile.read(int(self.headers.get('Content-Length',0)))
        path=self.path.split('?')[0]
        with lock:counts['active']+=1;counts[path]+=1
        try:
            if path=='/embed':
                with embed_slots:time.sleep(.04)
                result={'data':[{'embedding':[1.,0.,0.],'index':0}]}
            elif path=='/rerank':
                time.sleep(.08)
                result={'results':[{'index':0,'relevance_score':4.}]}
            elif path.endswith('/points/query'):
                time.sleep(args.vector_query_ms/1000)
                result={'result':{'points':[]},'status':'ok'}
            elif path.endswith('/points/scroll'):
                result={'result':{'points':[],'next_page_offset':None},'status':'ok'}
            elif path.endswith('/points') or path.endswith('/index'):
                result={'result':{'status':'completed'},'status':'ok'}
            else:
                result={'result':{'status':'green','points_count':0,'config':{'params':{'vectors':{'size':3,'distance':'Cosine'}}}},'status':'green'}
            body=json.dumps(result).encode()
            self.send_response(200);self.send_header('Content-Type','application/json');self.send_header('Content-Length',str(len(body)));self.end_headers()
            self.wfile.write(body)
        except (ConnectionError,OSError):
            with lock:counts['peer_closed']+=1
        finally:
            with lock:counts['active']-=1
    do_POST=do_GET=do_PUT=do_DELETE=run_request

def port():
    with socket.socket() as s:s.bind(('127.0.0.1',0));return s.getsockname()[1]
def save(name,data):
    (OUT/name).write_text(json.dumps(data,ensure_ascii=False,indent=2),encoding='utf-8')
def get(path):
    req=urllib.request.Request(base+path,headers={'Authorization':'Bearer '+KEY})
    with urllib.request.urlopen(req,timeout=10) as r:return r.read()

source_root=args.source_root.resolve() if args.source_root else REPO
source_paths=list(build['source_files']) if args.source_root else subprocess.check_output(['git','ls-files','-c','-o','--exclude-standard','-z','--','*.go','go.mod','go.sum'],cwd=REPO).decode('utf-8').split('\0')
source_files={name:hashlib.sha256((source_root/name).read_bytes()).hexdigest() for name in sorted(set(source_paths)) if name and (source_root/name).is_file()}
source_manifest={'kind':'frozen Go-resolved production files verified against supplied build manifest' if args.source_root else 'workspace Go-source hashes at probe startup; not independent proof of binary build provenance','files':source_files,
                 'git_head':None if args.source_root else subprocess.check_output(['git','rev-parse','HEAD'],cwd=REPO,text=True).strip()}
save('source-manifest.json',source_manifest)
source_sha=hashlib.sha256(json.dumps(source_files,sort_keys=True,separators=(',',':')).encode()).hexdigest()

class DependencyServer(http.server.ThreadingHTTPServer):
    request_queue_size=max(64,args.concurrency*2)
deps=DependencyServer(('127.0.0.1',0),Dependency)
threading.Thread(target=deps.serve_forever,daemon=True).start()
gateway_port=port();mock_ports=[port() for _ in range(4)]
base=f'http://127.0.0.1:{gateway_port}'
cfg=yaml.safe_load((REPO/'config/config.l3-complete.example.yaml').read_text(encoding='utf-8'))
cfg['server']['listen']=f'127.0.0.1:{gateway_port}'
cfg['auth']={'api_keys':[KEY],'admin_api_keys':['sk-minute-admin-only']}
cfg['models'][0]['cache_revision']='v5-minute-unique-seed'
cfg['models'][0]['endpoints']=[{'id':f'node-{i+1}','url':f'http://127.0.0.1:{p}','weight':1} for i,p in enumerate(mock_ports)]
cfg['routing']['max_concurrency_per_instance']=64
cfg['collector']={'health_interval_ms':1000,'metrics_interval_ms':1000,'metrics_label_filters':['model_name=mock']}
cfg['metrics']['latency_phases']={'enabled':True,'capacity':8192,'slow_fraction':.01}
l3=cfg['cache']['l3']
# Preserve the prior slow-MISS workload without injecting unsupported config.
tail_race={'enabled':False,'max_concurrent':0,'supported':False}
l3['knowledge_revision']='local-miss-only'
l3['stage1']['enabled']=False
l3['profile_queue_capacity']=64
for name in ['embedding','reranker']:
    l3[name].update(endpoint=f'http://127.0.0.1:{deps.server_port}/'+('embed' if name=='embedding' else 'rerank'),model='fixture-'+name,api_key='')
l3['vector_store'].update(address=f'http://127.0.0.1:{deps.server_port}',collection='l3',api_key='',search_concurrency=32)
save('gateway.json',cfg)
processes=[];handles=[]
plan={'kind':'local simulated L3 MISS + Mock generation; no real-model quality/performance claim','duration_seconds':args.seconds,'concurrency':args.concurrency,
      'gateway_sha256':hashlib.sha256(gateway.read_bytes()).hexdigest(),'mock_sha256':hashlib.sha256(mock.read_bytes()).hexdigest(),'source_manifest_sha256':source_sha,'tail_race':tail_race,
      'model_slots':l3['max_concurrent_queries'],'complete_workflows':l3['complete_lookup_max_workflows'],'vector_slots':l3['vector_store']['search_concurrency'],'embedding_ms':40,'embedding_service_parallelism':4,
      'vector_query_ms':args.vector_query_ms,'vector_result':'empty (all complete misses)','rerank_ms':80,'rerank_expected_calls':0,
      'dependency_tcp_backlog':deps.request_queue_size,
      'mock_replicas':4,'mock_base_latency_ms':120,'mock_tpot_ms':8,'mock_output_work_units':32,'mock_prefix_cache_capacity':0,
      'unique_seed_per_request':True,'prompt':'跨副本共享缓存层里的条目，默认会保留多长时间？','gomaxprocs':4,
      'initial_burst_retained':True,'comparison_arm':args.arm,'embedding_cold_at_window_start':True,'smoke_prompt':'readiness-only: separate embedding input','socket_timeout_seconds':10,'processes':[],
      'historical_workload_reproduction':False,'config_overrides':'Stage1 off; unique seed; profiles64; vector slots32; vector latency set by --vector-query-ms; not the historical 50% REPEAT truth workload',
      'source_manifest_note':source_manifest['kind'],'command':sys.argv,
      'supplied_build_manifest_sha256':hashlib.sha256((OUT/'build-manifest.supplied.json').read_bytes()).hexdigest() if args.source_manifest else None}
save('plan.json',plan)

def one(conn,index,started,prompt=None):
    begin=time.perf_counter()
    payload={'model':'mock','messages':[{'role':'user','content':plan['prompt'] if prompt is None else prompt}],'stream':True,'temperature':0,'seed':index,'max_tokens':32}
    row={'index':index,'start_offset_ms':(begin-started)*1000,'status':None,'ttft_ms':None,'e2e_ms':None,'complete':False,'correct':False}
    contents=[];finish=None;units=None;seen_done=False;visible=[]
    try:
        conn.request('POST','/v1/chat/completions',json.dumps(payload).encode(),{'Authorization':'Bearer '+KEY,'Content-Type':'application/json'})
        response=conn.getresponse();row.update(status=response.status,request_id=response.getheader('X-Request-Id'),cache=response.getheader('X-Cache-Status'))
        data=[]
        while line:=response.readline():
            if line.strip()==b'':
                if not data:continue
                event=b'\n'.join(data).strip();data=[]
                if event==b'[DONE]':seen_done=True;continue
                obj=json.loads(event)
                if 'error' in obj:raise RuntimeError('SSE error event')
                if obj.get('usage'):units=obj['usage'].get('completion_tokens')
                for choice in obj.get('choices',[]):
                    text=choice.get('delta',{}).get('content')
                    if text:
                        contents.append(text);visible.append(time.perf_counter())
                        if row['ttft_ms'] is None:row['ttft_ms']=(visible[-1]-begin)*1000
                    if choice.get('finish_reason') is not None:finish=choice['finish_reason']
            elif line.startswith(b'data:'):data.append(line[5:].strip())
        row.update(complete=seen_done,finish_reason=finish,completion_units=units,visible_events=len(visible),body_sha256=hashlib.sha256(''.join(contents).encode()).hexdigest())
        row['correct']=response.status==200 and seen_done and finish=='stop' and bool(contents) and units==32
        row['tpot_mock_unit_ms']=(visible[-1]-visible[0])*1000/(units-1) if len(visible)>1 and units and units>1 else None
    except Exception as e:
        row['error']=type(e).__name__+': '+str(e)
        conn.close()
    row['e2e_ms']=(time.perf_counter()-begin)*1000
    return row

try:
    subprocess.run([str(gateway),'-config',str(OUT/'gateway.json'),'-check-config'],check=True,cwd=REPO,creationflags=subprocess.CREATE_NO_WINDOW if os.name=='nt' else 0)
    env=dict(os.environ,GOMAXPROCS='4')
    cmds=[]
    for i,p in enumerate(mock_ports):
        cmds.append((f'mock-{i}',[str(mock),'-addr',f'127.0.0.1:{p}','-node-id',f'node-{i+1}','-rng-seed',str(1801+i),'-base-latency-ms','120','-tpot-ms','8','-tokens-min','32','-tokens-max','32','-prefix-cache-capacity','0']))
    cmds.append(('gateway',[str(gateway),'-config',str(OUT/'gateway.json')]))
    for name,cmd in cmds:
        handle=(OUT/(name+'.log')).open('wb');handles.append(handle)
        p=subprocess.Popen(cmd,cwd=REPO,env=env,stdout=handle,stderr=subprocess.STDOUT,creationflags=subprocess.CREATE_NO_WINDOW if os.name=='nt' else 0)
        processes.append(p);plan['processes'].append({'name':name,'pid':p.pid,'command':cmd})
    save('plan.json',plan)
    limit=time.monotonic()+20
    while True:
        if any(p.poll() is not None for p in processes):raise RuntimeError('startup process exited')
        try:get('/healthz');break
        except Exception:
            if time.monotonic()>limit:raise
            time.sleep(.1)
    smoke_conn=http.client.HTTPConnection('127.0.0.1',gateway_port,timeout=10)
    smoke=one(smoke_conn,-1,time.perf_counter(),plan['smoke_prompt']);smoke_conn.close();save('smoke.json',smoke)
    if not smoke['correct']:raise RuntimeError('smoke protocol failed: '+str(smoke))
    smoke_logs=[json.loads(x) for x in (OUT/'gateway.log').read_text(encoding='utf-8').splitlines() if x.startswith('{')]
    smoke_row=next(x for x in smoke_logs if x.get('msg')=='request' and x.get('request_id')==smoke['request_id'])
    save('smoke-access.json',smoke_row)
    if args.tail_race=='on' and not smoke_row.get('semantic_tail_race_started'):raise RuntimeError('smoke did not exercise tail race')
    if args.tail_race=='off' and smoke_row.get('semantic_tail_race_started'):raise RuntimeError('tail race ran while disabled')
    (OUT/'cache-before.json').write_bytes(get('/debug/cache'))
    with lock:save('dependency-before.json',dict(counts))
    rows=[];next_id=0;barrier=threading.Barrier(args.concurrency+1);began=[0.]
    output=(OUT/'requests.jsonl').open('w',encoding='utf-8')
    def worker():
        global next_id
        conn=http.client.HTTPConnection('127.0.0.1',gateway_port,timeout=10)
        try:
            barrier.wait()
            while time.perf_counter()<began[0]+args.seconds:
                with lock:index=next_id;next_id+=1
                row=one(conn,index,began[0])
                with lock:rows.append(row);output.write(json.dumps(row,ensure_ascii=False)+'\n');output.flush()
        finally:conn.close()
    with concurrent.futures.ThreadPoolExecutor(max_workers=args.concurrency) as pool:
        futures=[pool.submit(worker) for _ in range(args.concurrency)]
        began[0]=time.perf_counter();barrier.wait()
        print(json.dumps({'state':'issuing','seconds':args.seconds,'concurrency':args.concurrency,'output':str(OUT)},ensure_ascii=False),flush=True)
        for future in futures:future.result(timeout=args.seconds+20)
    drained=time.perf_counter();output.close()
    # Post-window drain does not alter the measured issue/completion window.
    deadline=time.monotonic()+10;stable_since=None;previous=None
    while True:
        state=json.loads(get('/debug/cache'));semantic=state['semantic_l3']
        slots=semantic['slot_observation']['classes']
        idle=state['in_flight']==0 and all(s['active']==0 and s['hold_started']==s['hold_finished'] for s in slots)
        signature=(semantic['stores'],semantic['dropped_profiles'],json.dumps(semantic.get('rpc',{}),sort_keys=True))
        now=time.monotonic()
        if idle and signature==previous:
            if stable_since is None:stable_since=now
            if now-stable_since>=1:break
        else:stable_since=None
        previous=signature
        if now>=deadline:break
        time.sleep(.1)
    save('drain.json',{'post_window_wait_seconds':time.perf_counter()-drained,'observed_stable_idle':idle and stable_since is not None and now-stable_since>=1})
    for name,path in [('instances-after.json','/debug/instances'),('cache-after.json','/debug/cache'),('metrics-after.txt','/metrics')]:
        (OUT/name).write_bytes(get(path))
    logs=[json.loads(x) for x in (OUT/'gateway.log').read_text(encoding='utf-8').splitlines() if x.startswith('{')]
    access=[r for r in logs if r.get('msg')=='request' and r.get('request_id') and r['request_id']!=smoke['request_id']]
    (OUT/'access-requests.jsonl').write_text(''.join(json.dumps(r,ensure_ascii=False)+'\n' for r in access),encoding='utf-8')
    def stats(key,success_only=False):
        values=sorted(r[key] for r in rows if r.get(key) is not None and (not success_only or r['correct']))
        if not values:return None
        return {'count':len(values),'p50':values[math.ceil(len(values)*.5)-1],'p95':values[math.ceil(len(values)*.95)-1],'p99':values[math.ceil(len(values)*.99)-1],'max':values[-1]}
    with lock:dependency_counts=dict(counts)
    summary={'valid':None,'audit_pending':True,'duration_seconds':args.seconds,'concurrency':args.concurrency,'attempts':len(rows),'success':sum(r['correct'] for r in rows),
             'errors':sum(not r['correct'] for r in rows),'drain_seconds':max(0,drained-began[0]-args.seconds),
             'success_rps_during_issue':sum(r['correct'] and r['start_offset_ms']+r['e2e_ms']<=args.seconds*1000 for r in rows)/args.seconds,
             'ttft_ms':stats('ttft_ms',True),'e2e_ms':stats('e2e_ms'),'tpot_mock_unit_ms':stats('tpot_mock_unit_ms',True),
             'cache_states':dict(collections.Counter(r.get('cache') for r in rows)),
             'tail_dispatch':dict(collections.Counter(r.get('semantic_tail_race_dispatch','not_eligible') for r in access)),
             'tail_started':sum(bool(r.get('semantic_tail_race_started')) for r in access),
             'tail_content_won':sum(r.get('request_execution_lookup_abandoned') is True for r in access),
             'lookup_joined':sum(bool(r.get('request_execution_lookup_joined')) for r in access),
             'access_rows':len(access),'dependency_counts':dependency_counts,
             'slowest':sorted((r for r in rows if r['correct']),key=lambda r:r.get('ttft_ms') or 0,reverse=True)[:5],
             'scope':plan['kind'],'baseline':'separate on/off runs are sequential observations, not concurrent paired samples'}
    save('summary.json',summary)
    print(json.dumps(summary,ensure_ascii=False),flush=True)
finally:
    for p in reversed(processes):
        if p.poll() is None:
            p.terminate()
            try:p.wait(timeout=8)
            except subprocess.TimeoutExpired:p.kill();p.wait(timeout=8)
    for handle in handles:handle.close()
    deps.shutdown();deps.server_close()
    until=time.monotonic()+2
    while counts['active'] and time.monotonic()<until:time.sleep(.05)
    save('cleanup.json',{'owned_processes_exited':all(p.poll() is not None for p in processes),'dependency_active_at_stop':counts['active'],
                         'process_exit_codes':[{'pid':p.pid,'exit_code':p.poll()} for p in processes],
                         'gateway_hash_unchanged':hashlib.sha256(gateway.read_bytes()).hexdigest()==plan['gateway_sha256']})
    files={p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in OUT.iterdir() if p.is_file()}
    save('files.json',files)
