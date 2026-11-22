"""60-second C32 public-HTTP probe of the frozen V5 executable. Local simulation."""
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
import subprocess
import sys
import threading
import time
import urllib.request
import yaml

ROOT=Path(__file__).resolve().parent
REPO=Path(sys.argv[1]).resolve()
OUT=ROOT/'minute-tests'/time.strftime('%Y%m%d-%H%M%S')
OUT.mkdir(parents=True,exist_ok=False)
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
                time.sleep(.6)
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

deps=http.server.ThreadingHTTPServer(('127.0.0.1',0),Dependency)
threading.Thread(target=deps.serve_forever,daemon=True).start()
gateway_port=port();mock_ports=[port() for _ in range(4)]
base=f'http://127.0.0.1:{gateway_port}'
cfg=yaml.safe_load((REPO/'config/config.l3-c32-resource.example.yaml').read_text(encoding='utf-8'))
cfg['server']['listen']=f'127.0.0.1:{gateway_port}'
cfg['auth']={'api_keys':[KEY],'admin_api_keys':['sk-minute-admin-only']}
cfg['models'][0]['cache_revision']='v5-minute-unique-seed'
cfg['models'][0]['endpoints']=[{'id':f'node-{i+1}','url':f'http://127.0.0.1:{p}','weight':1} for i,p in enumerate(mock_ports)]
cfg['routing']['max_concurrency_per_instance']=64
cfg['collector']={'health_interval_ms':1000,'metrics_interval_ms':1000,'metrics_label_filters':['model_name=mock']}
cfg['metrics']['latency_phases']={'enabled':True,'capacity':8192,'slow_fraction':.01}
l3=cfg['cache']['l3']
l3['tail_race']['enabled']=True
l3['knowledge_revision']='local-miss-only'
l3['stage1']['enabled']=False
l3['profile_queue_capacity']=64
for name in ['embedding','reranker']:
    l3[name].update(endpoint=f'http://127.0.0.1:{deps.server_port}/'+('embed' if name=='embedding' else 'rerank'),model='fixture-'+name,api_key='')
l3['vector_store'].update(address=f'http://127.0.0.1:{deps.server_port}',collection='l3',api_key='')
save('gateway.json',cfg)
build=json.loads((ROOT/'build-receipt.json').read_text())
gateway=ROOT/'gateway.exe';mock=ROOT/'local-functional/mock-backend.exe'
assert hashlib.sha256(gateway.read_bytes()).hexdigest()==build['builds'][1]['sha256']
subprocess.run([str(gateway),'-config',str(OUT/'gateway.json'),'-check-config'],check=True,cwd=REPO)
processes=[];handles=[]
plan={'kind':'local simulated L3 slow-MISS + Mock generation; no real-model quality/performance claim','duration_seconds':60,'concurrency':32,
      'gateway_sha256':build['builds'][1]['sha256'],'source_sha256':build['source_archive_sha256'],'tail_race':l3['tail_race'],
      'model_slots':16,'complete_workflows':64,'vector_slots':32,'embedding_ms':40,'embedding_service_parallelism':4,
      'vector_query_ms':600,'vector_result':'empty (all complete misses)','rerank_ms':80,'rerank_expected_calls':0,
      'mock_replicas':4,'mock_base_latency_ms':120,'mock_tpot_ms':8,'mock_output_work_units':32,'mock_prefix_cache_capacity':0,
      'unique_seed_per_request':True,'prompt':'跨副本共享缓存层里的条目，默认会保留多长时间？','gomaxprocs':4,
      'initial_c32_burst_retained':True,'comparison_arm':None,'max_request_seconds':10,'processes':[]}
save('plan.json',plan)

def one(conn,index,started):
    begin=time.perf_counter()
    payload={'model':'mock','messages':[{'role':'user','content':plan['prompt']}],'stream':True,'temperature':0,'seed':index,'max_tokens':32}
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
    env=dict(os.environ,GOMAXPROCS='4')
    cmds=[]
    for i,p in enumerate(mock_ports):
        cmds.append((f'mock-{i}',[str(mock),'-addr',f'127.0.0.1:{p}','-node-id',f'node-{i+1}','-rng-seed',str(1801+i),'-base-latency-ms','120','-tpot-ms','8','-tokens-min','32','-tokens-max','32','-prefix-cache-capacity','0']))
    cmds.append(('gateway',[str(gateway),'-config',str(OUT/'gateway.json')]))
    for name,cmd in cmds:
        handle=(OUT/(name+'.log')).open('wb');handles.append(handle)
        p=subprocess.Popen(cmd,cwd=REPO,env=env,stdout=handle,stderr=subprocess.STDOUT,creationflags=subprocess.CREATE_NO_WINDOW)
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
    smoke=one(smoke_conn,-1,time.perf_counter());smoke_conn.close();save('smoke.json',smoke)
    if not smoke['correct']:raise RuntimeError('smoke protocol failed: '+str(smoke))
    smoke_logs=[json.loads(x) for x in (OUT/'gateway.log').read_text(encoding='utf-8').splitlines() if x.startswith('{')]
    smoke_row=next(x for x in smoke_logs if x.get('request_id')==smoke['request_id'])
    save('smoke-access.json',smoke_row)
    if not smoke_row.get('semantic_tail_race_started'):raise RuntimeError('smoke did not exercise tail race')
    rows=[];next_id=0;barrier=threading.Barrier(33);began=[0.]
    output=(OUT/'requests.jsonl').open('w',encoding='utf-8')
    def worker():
        global next_id
        conn=http.client.HTTPConnection('127.0.0.1',gateway_port,timeout=10)
        try:
            barrier.wait()
            while time.perf_counter()<began[0]+60:
                with lock:index=next_id;next_id+=1
                row=one(conn,index,began[0])
                with lock:rows.append(row);output.write(json.dumps(row,ensure_ascii=False)+'\n');output.flush()
        finally:conn.close()
    with concurrent.futures.ThreadPoolExecutor(max_workers=32) as pool:
        futures=[pool.submit(worker) for _ in range(32)]
        began[0]=time.perf_counter();barrier.wait()
        print(json.dumps({'state':'issuing','seconds':60,'concurrency':32,'output':str(OUT)},ensure_ascii=False),flush=True)
        for future in futures:future.result(timeout=80)
    drained=time.perf_counter();output.close()
    time.sleep(1)
    for name,path in [('instances-after.json','/debug/instances'),('cache-after.json','/debug/cache'),('metrics-after.txt','/metrics')]:
        (OUT/name).write_bytes(get(path))
    logs=[json.loads(x) for x in (OUT/'gateway.log').read_text(encoding='utf-8').splitlines() if x.startswith('{')]
    ids={r.get('request_id') for r in rows};access=[r for r in logs if r.get('request_id') in ids]
    (OUT/'access-requests.jsonl').write_text(''.join(json.dumps(r,ensure_ascii=False)+'\n' for r in access),encoding='utf-8')
    def stats(key):
        values=sorted(r[key] for r in rows if r.get(key) is not None)
        if not values:return None
        return {'count':len(values),'p50':values[math.ceil(len(values)*.5)-1],'p95':values[math.ceil(len(values)*.95)-1],'p99':values[math.ceil(len(values)*.99)-1],'max':values[-1]}
    with lock:dependency_counts=dict(counts)
    summary={'valid':True,'duration_seconds':60,'concurrency':32,'attempts':len(rows),'success':sum(r['correct'] for r in rows),
             'errors':sum(not r['correct'] for r in rows),'drain_seconds':max(0,drained-began[0]-60),
             'success_rps_during_issue':sum(r['correct'] and r['start_offset_ms']+r['e2e_ms']<=60000 for r in rows)/60,
             'ttft_ms':stats('ttft_ms'),'e2e_ms':stats('e2e_ms'),'tpot_mock_unit_ms':stats('tpot_mock_unit_ms'),
             'cache_states':dict(collections.Counter(r.get('cache') for r in rows)),
             'tail_dispatch':dict(collections.Counter(r.get('semantic_tail_race_dispatch','not_eligible') for r in access)),
             'tail_started':sum(bool(r.get('semantic_tail_race_started')) for r in access),
             'tail_content_won':sum(bool(r.get('semantic_tail_race_content_selected')) for r in access),
             'lookup_joined':sum(bool(r.get('request_execution_lookup_joined')) for r in access),
             'access_rows':len(access),'dependency_counts':dependency_counts,
             'slowest':sorted(rows,key=lambda r:r.get('ttft_ms') or 0,reverse=True)[:5],
             'scope':plan['kind'],'baseline':'none; no improvement claim'}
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
    save('cleanup.json',{'owned_processes_exited':all(p.poll() is not None for p in processes),'dependency_active_at_stop':counts['active']})
    files={p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in OUT.iterdir() if p.is_file()}
    save('files.json',files)
