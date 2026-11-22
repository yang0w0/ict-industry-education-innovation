"""Isolated real reranker screening; not a gateway performance result."""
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
import urllib.request

R=Path(__file__).resolve().parent
W=R.parents[1]
import runpy
warm=runpy.run_path(str(R.parent/'warm-reranker.py'))['warm']
read=lambda p:json.loads(p.read_text(encoding='utf-8'))
reference=W/'rc4030-perf/l3-tail-observe17'
command=next(p['args'] for p in read(reference/'runs/C32B/processes.json') if p['name']=='reranker')
manifest=read(reference/'manifest.json')
primes=read(Path(manifest['primes_path']))
queries=[]
with Path(manifest['inputs_path']).open(encoding='utf-8') as f:
    for line in f:
        item=json.loads(line)
        if item['session_id'].startswith('REPEAT'):
            i=len(queries)%4
            documents=[primes[i]['prompt']+'\n',primes[(i+1)%4]['prompt']+'\n']
            queries.append(dict(model='BAAI/bge-reranker-base',query=item['payload']['messages'][0]['content'],
                documents=documents,texts=documents))
        if len(queries)==32:break
(R/'probe-inputs.json').write_text(json.dumps(queries,ensure_ascii=False,indent=2),encoding='utf-8')
assert len(queries)==32
lock=W/'routecache-performance-runtime.lock.json'
owner=dict(pid=os.getpid(),root=str(R),request='User-authorized L3 tail optimization; reranker screening')
with socket.socket() as s:s.bind(('127.0.0.1',19482))
with lock.open('x',encoding='utf-8') as f:json.dump(owner,f)
results=[]

def request(payload):
    conn=http.client.HTTPConnection('127.0.0.1',19482,timeout=20)
    start=time.perf_counter_ns()
    try:
        conn.request('POST','/rerank',json.dumps(payload,ensure_ascii=False).encode(),{'Content-Type':'application/json'})
        response=conn.getresponse();raw=response.read()
        assert response.status==200,(response.status,raw[:300])
        result=json.loads(raw)
        scores=result if isinstance(result,list) else result.get('results',result.get('data',[]))
        assert len(scores)==2,result
        assert {s['index'] for s in scores}=={0,1},result
        field='relevance_score' if isinstance(result,dict) and 'results' in result else 'score'
        assert all(math.isfinite(s[field]) for s in scores),result
        return dict(ms=(time.perf_counter_ns()-start)/1e6,result=result)
    finally:conn.close()

try:
    for index,prewarm in enumerate([False,True,True,False],1):
        threads=16
        args=list(command)
        for flag in ['-t','-tb']:args[args.index(flag)+1]=str(threads)
        process=None
        with (R/f'probe-{index}-t{threads}.log').open('wb') as log:
            try:
                process=subprocess.Popen(args,stdout=log,stderr=subprocess.STDOUT,creationflags=subprocess.CREATE_NO_WINDOW)
                deadline=time.monotonic()+30
                while True:
                    assert process.poll() is None,'reranker exited'
                    try:
                        with urllib.request.urlopen('http://127.0.0.1:19482/health',timeout=1) as response:
                            if response.status==200:break
                    except Exception:
                        if time.monotonic()>deadline:raise
                        time.sleep(.1)
                if prewarm:warm('http://127.0.0.1:19482','BAAI/bge-reranker-base',R/f'warmup-{index}.json')
                for q in queries[:4]:request(q)
                rounds=[]
                for repeat in range(3):
                    barrier=threading.Barrier(32)
                    def run(i):
                        barrier.wait(timeout=10)
                        return dict(i=i,**request(queries[i]))
                    start=time.perf_counter()
                    with concurrent.futures.ThreadPoolExecutor(max_workers=32) as pool:
                        rows=list(pool.map(run,range(32)))
                    ms=sorted(r['ms'] for r in rows)
                    rounds.append(dict(repeat=repeat,rows=rows,mean_ms=statistics.mean(ms),p99_ms=ms[-1],
                        wall_seconds=time.perf_counter()-start))
                results.append(dict(index=index,threads=threads,prewarm=prewarm,args=args,rounds=rounds,
                    median_burst_p99_ms=statistics.median(r['p99_ms'] for r in rounds)))
                (R/'probe-results.json').write_text(json.dumps(results,ensure_ascii=False,indent=2),encoding='utf-8')
                print(json.dumps({k:v for k,v in results[-1].items() if k not in ['args','rounds']}),flush=True)
            finally:
                if process is not None:
                    if process.poll() is None:process.terminate()
                    try:process.wait(timeout=10)
                    except subprocess.TimeoutExpired:process.kill();process.wait(timeout=5)
finally:
    if lock.exists() and read(lock)==owner:lock.unlink()
    with socket.socket() as s:s.bind(('127.0.0.1',19482))
    (R/'probe-ended.json').write_text(json.dumps(dict(complete=len(results)==4,port_free=True,lease_released=not lock.exists())),encoding='utf-8')
