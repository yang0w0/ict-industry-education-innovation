"""C32 embedding/reranking placement screen; not a gateway benchmark."""
import concurrent.futures
import hashlib
import http.client
import json
import math
import os
from pathlib import Path
import socket
import statistics
import subprocess
import threading
import time
import traceback
import urllib.request

R=Path(__file__).resolve().parent
W=R.parent
read=lambda p:json.loads(p.read_text(encoding='utf-8-sig'))
save=lambda p,v:p.write_text(json.dumps(v,ensure_ascii=False,indent=2),encoding='utf-8')
queries=read(R/'probe-inputs.json')
reference=W/'rc4030-perf/l3-tail-observe17'
commands={p['name']:p['args'] for p in read(reference/'runs/C32B/processes.json')}
manifest=read(reference/'manifest.json')
for name in [commands['embedding'][0],commands['embedding'][2],commands['reranker'][2]]:
    with Path(name).open('rb') as f:
        assert hashlib.file_digest(f,'sha256').hexdigest()==manifest['artifacts'][name],name
assert not (R/'pipeline-results.json').exists(),'Retain previous attempts'
lock=W/'routecache-performance-runtime.lock.json'
owner=dict(pid=os.getpid(),root=str(R),request='User-approved L3 tail optimization; embedding placement screen')
for port in [19481,19482]:
    with socket.socket() as s:s.bind(('127.0.0.1',port))
with lock.open('x',encoding='utf-8') as f:json.dump(owner,f)
results=[]

def post(port,path,payload):
    conn=http.client.HTTPConnection('127.0.0.1',port,timeout=30)
    start=time.perf_counter_ns()
    try:
        conn.request('POST',path,json.dumps(payload,ensure_ascii=False).encode(),{'Content-Type':'application/json'})
        response=conn.getresponse();raw=response.read()
        assert response.status==200,(response.status,raw[:300])
        return (time.perf_counter_ns()-start)/1e6,json.loads(raw)
    finally:conn.close()

def request(i):
    start=time.perf_counter_ns()
    ems,embedding=post(19481,'/v1/embeddings',dict(model='BAAI/bge-small-zh-v1.5',input=queries[i]['query'],encoding_format='float'))
    vector=embedding['data'][0]['embedding']
    assert len(vector)==512 and all(math.isfinite(v) for v in vector),embedding
    rms,result=post(19482,'/rerank',queries[i])
    scores=result if isinstance(result,list) else result.get('results',result.get('data',[]))
    field='relevance_score' if isinstance(result,dict) and 'results' in result else 'score'
    assert len(scores)==2 and {s['index'] for s in scores}=={0,1} and all(math.isfinite(s[field]) for s in scores),result
    return dict(i=i,total_ms=(time.perf_counter_ns()-start)/1e6,embedding_ms=ems,rerank_ms=rms,embedding=embedding,rerank=result)

try:
    for index,placement in enumerate(['gpu','cpu','gpu'],1):
        args={role:list(commands[role]) for role in ['embedding','reranker']}
        for flag in ['-t','-tb']:args['reranker'][args['reranker'].index(flag)+1]='8'
        if placement=='cpu':
            args['embedding'][args['embedding'].index('-ngl')+1]='0'
            args['embedding'][args['embedding'].index('--device')+1]='none'
            args['embedding'].extend(['-tb','4'])
        processes=[];logs=[]
        try:
            for role,port in [('embedding',19481),('reranker',19482)]:
                log=(R/f'pipeline-{index}-{placement}-{role}.log').open('wb');logs.append(log)
                p=subprocess.Popen(args[role],stdout=log,stderr=subprocess.STDOUT,creationflags=subprocess.CREATE_NO_WINDOW)
                processes.append(p)
                deadline=time.monotonic()+40
                while True:
                    assert p.poll() is None,role+' exited'
                    try:
                        with urllib.request.urlopen(f'http://127.0.0.1:{port}/health',timeout=1) as response:
                            if response.status==200:break
                    except Exception:
                        if time.monotonic()>deadline:raise
                        time.sleep(.1)
            for i in range(4):request(i)
            rounds=[]
            for repeat in range(3):
                barrier=threading.Barrier(32)
                def run(i):
                    barrier.wait(timeout=10)
                    return request(i)
                with concurrent.futures.ThreadPoolExecutor(max_workers=32) as pool:rows=list(pool.map(run,range(32)))
                summary={key:dict(mean=statistics.mean(r[key] for r in rows),p99=max(r[key] for r in rows))
                         for key in ['total_ms','embedding_ms','rerank_ms']}
                rounds.append(dict(repeat=repeat,rows=rows,summary=summary))
            entry=dict(index=index,placement=placement,args=args,pids=[p.pid for p in processes],rounds=rounds,
                       median_burst_p99_ms=statistics.median(r['summary']['total_ms']['p99'] for r in rounds))
            results.append(entry)
            save(R/'pipeline-results.json',results)
            print(json.dumps({k:v for k,v in entry.items() if k not in ['args','rounds','pids']}),flush=True)
        finally:
            for p in reversed(processes):
                if p.poll() is None:p.terminate()
                try:p.wait(timeout=10)
                except subprocess.TimeoutExpired:p.kill();p.wait(timeout=5)
            for log in logs:log.close()
except BaseException:
    (R/'pipeline-failure.txt').write_text(traceback.format_exc(),encoding='utf-8')
    raise
finally:
    if lock.exists() and read(lock)==owner:lock.unlink()
    free=[]
    for port in [19481,19482]:
        try:
            with socket.socket() as s:s.bind(('127.0.0.1',port))
            free.append(port)
        except OSError:pass
    save(R/'pipeline-ended.json',dict(complete=len(results)==3,ports_free=free,lease_released=not lock.exists()))
