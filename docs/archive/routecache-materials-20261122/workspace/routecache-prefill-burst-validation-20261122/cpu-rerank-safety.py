import concurrent.futures, json, math, os, socket, statistics, subprocess, sys, time, urllib.request
from collections import Counter
from pathlib import Path
root=Path(__file__).resolve().parent
exe=Path.home()/'routecache-b7626-ab'/'llama-b7626'/'llama-server'
model=Path(sys.argv[1])
cases=json.loads((root/'cpu-rerank-sustained-cases.json').read_text())
gateway_deadline_ms=130
def quantile(vals,p):
    vals=sorted(vals); x=(len(vals)-1)*p; lo=int(x); hi=math.ceil(x)
    return round(vals[lo]+(x-lo)*(vals[hi]-vals[lo]),3)
def measure(label,th,batch_th,poll):
    with socket.socket() as src:
        src.bind(('127.0.0.1',0)); port=src.getsockname()[1]
    url=f'http://127.0.0.1:{port}'
    args=[exe,'-m',model,'--host','127.0.0.1','--port',str(port),'--no-webui','--reranking','-c','8192','-np','8','-t',str(th),'-tb',str(batch_th),'-ngl','0','-b','512','-ub','512']
    if poll is not None: args+=['--poll',str(poll),'--poll-batch',str(poll)]
    with (root/f'cpu-rerank-{label}.log').open('wb') as log:
        child=subprocess.Popen(args,stdout=log,stderr=subprocess.STDOUT,env={**os.environ,'LD_LIBRARY_PATH':str(exe.parent)})
        try:
            for _ in range(160):
                try:
                    with urllib.request.urlopen(url+'/health',timeout=.3) as response:
                        if response.status==200: break
                except OSError: time.sleep(.1)
                if child.poll() is not None: raise RuntimeError(f'exit {child.returncode}')
            else: raise RuntimeError('health timeout')
            def send(row):
                payload=json.dumps(row,ensure_ascii=False).encode()
                started=time.monotonic()
                with urllib.request.urlopen(urllib.request.Request(url+'/rerank',data=payload,headers={'Content-Type':'application/json'}),timeout=5) as res:
                    reply=json.load(res)
                latency=(time.monotonic()-started)*1000
                scores=sorted((x['index'],x.get('relevance_score', x.get('score'))) for x in (reply if isinstance(reply,list) else reply['results']))
                assert [x[0] for x in scores]==list(range(len(row['documents'])))
                return latency, [x[1] for x in scores]
            for row in cases[:4]: send(row)
            stages={}
            collected={}
            with concurrent.futures.ThreadPoolExecutor(max_workers=16) as pool:
                for name,fanout,pause in [('bursty_8rps',4,.5)]:
                    start=time.monotonic()
                    futures=[]
                    for i,row in enumerate(cases):
                        target=start+(i//fanout)*pause+(i%fanout)*.012
                        time.sleep(max(0,target-time.monotonic()))
                        futures.append(pool.submit(send,row))
                    rows=[future.result() for future in futures]
                    vals,scores=zip(*rows)
                    stages[name]={'n':len(vals),'p50_ms':quantile(vals,.5),'p95_ms':quantile(vals,.95),'p99_ms':quantile(vals,.99),'max_ms':max(vals), 'over_130_ms':sum(v>=130 for v in vals), 'over_150_ms':sum(v>=150 for v in vals), 'over_160_ms':sum(v>=160 for v in vals)}
                    collected[name]=scores
            return stages,collected
        finally:
            child.terminate()
            try: child.wait(8)
            except subprocess.TimeoutExpired:
                child.kill(); child.wait()
def equivalence(old,new):
    changes=[abs(a-b) for name,ary in old.items() for x,y in zip(ary,new[name],strict=True) for a,b in zip(x,y,strict=True)]
    cutoff=math.log(.92/.08)
    crossings=sum((a>=cutoff)!=(b>=cutoff) for name,ary in old.items() for x,y in zip(ary,new[name],strict=True) for a,b in zip(x,y,strict=True))
    detail=[{'case':i,'document':j,'foreign_scope':len(cases[i]['documents'])>1 and j==len(cases[i]['documents'])-1,
             'baseline_logit':a,'candidate_logit':b}
            for name,ary in old.items()
            for i,(x,y) in enumerate(zip(ary,new[name],strict=True))
            for j,(a,b) in enumerate(zip(x,y,strict=True))
            if (a>=cutoff)!=(b>=cutoff)]
    return {'reranker_0.92_gate_crossings':crossings,'crossing_details':detail,'max_abs_logit_delta':max(changes),'rank_order_changes':sum(sorted(range(len(x)),key=x.__getitem__)!=sorted(range(len(y)),key=y.__getitem__) for name,ary in old.items() for x,y in zip(ary,new[name],strict=True))}

results={}
for label,th,tb,poll in [('safety-baseline',4,4,None),('safety-batch12',4,12,None)]:
    timings,scores=measure(label,th,tb,poll)
    if label=='safety-baseline': baseline=scores
    results[label]={'threads':th,'batch_threads':tb,'poll':poll,'stages':timings,'score_comparison':equivalence(baseline,scores)}
    print(label,json.dumps(results[label]),flush=True)
    (root/f'cpu-rerank-{label}-scores.json').write_text(json.dumps(scores)+'\n')
    (root/'cpu-rerank-safety.json').write_text(json.dumps({'cases_by_doc_count':dict(Counter(len(r['documents']) for r in cases)), 'runtime':'llama.cpp b7626 on WSL, Intel i7-14700HX; isolated RPC replay, calls allowed to finish','profiles':results},indent=2)+'\n')
