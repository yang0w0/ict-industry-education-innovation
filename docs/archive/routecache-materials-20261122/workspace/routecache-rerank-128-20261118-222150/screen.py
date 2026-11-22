
import asyncio
import hashlib
import json
import math
import os
import socket
import statistics
import subprocess
import sys
import time
from pathlib import Path

import aiohttp

root = Path(__file__).resolve().parent
old = Path(sys.argv[1])
setup = json.loads((old/"reranker-runtime.json").read_text(encoding="utf-8"))
manifest = json.loads((old/"manifest.json").read_text(encoding="utf-8"))
lease_path = root.parent/"routecache-performance-runtime.lock.json"

def write(path, data):
    path.write_text(json.dumps(data,indent=2,ensure_ascii=False)+"\n",encoding="utf-8")

def read_fixture():
    rows=[]
    with Path(manifest["paths"]["inputs"]).open(encoding="utf-8") as f:
        for i,line in enumerate(f):
            row=json.loads(line)
            if i%2:
                rows.append(row["payload"]["messages"][-1]["content"])
            if len(rows)==320:
                break
    seeds=json.loads(Path(manifest["paths"]["primes"]).read_text(encoding="utf-8"))
    docs=[row["prompt"]+"\n"+row["prompt"] for row in seeds]
    return [dict(model="BAAI/bge-reranker-base",query=q,documents=[docs[i%4],docs[(i+1)%4]])
            for i,q in enumerate(rows)]

def port_number():
    with socket.socket() as sock:
        sock.bind(("127.0.0.1",0))
        return sock.getsockname()[1]

def gpu_state():
    result=subprocess.run(["nvidia-smi","--query-gpu=memory.used,memory.free,utilization.gpu",
                           "--format=csv,noheader,nounits"],
                           stdout=subprocess.PIPE,text=True,timeout=8,check=False,
                           creationflags=subprocess.CREATE_NO_WINDOW)
    return result.stdout.strip()

def stats(items):
    values=sorted(items)
    return dict(mean=statistics.fmean(values),p50=statistics.median(values),
                p95=values[math.ceil(.95*len(values))-1],
                p99=values[math.ceil(.99*len(values))-1],max=values[-1])

async def ready(session, url, proc):
    deadline=time.monotonic()+40
    while time.monotonic()<deadline and proc.poll() is None:
        try:
            async with session.get(url+"/health",timeout=aiohttp.ClientTimeout(total=1)) as response:
                if response.status==200:
                    return
        except (OSError, asyncio.TimeoutError):
            pass
        await asyncio.sleep(.2)
    raise RuntimeError(f"Reranker ready timeout or process exit={proc.poll()}")

async def run_load(session, url, inputs, concurrency):
    limiter=asyncio.Semaphore(concurrency)
    active=peak=0
    async def request(data):
        nonlocal active,peak
        async with limiter:
            active+=1
            peak=max(peak,active)
            start=time.perf_counter()
            try:
                async with session.post(url+"/rerank",json=data) as response:
                    body=await response.json()
                    if response.status!=200:
                        return dict(error=f"HTTP {response.status}")
                scores={x["index"]:x["relevance_score"] for x in body["results"]}
                if set(scores)!={0,1} or not all(math.isfinite(x) for x in scores.values()):
                    return dict(error="invalid scores")
                return dict(latency_ms=(time.perf_counter()-start)*1e3,
                            scores=[scores[0],scores[1]],winner=max(scores,key=scores.get))
            except (OSError,ValueError,KeyError,asyncio.TimeoutError) as exc:
                return dict(error=type(exc).__name__)
            finally:
                active-=1
    started=time.perf_counter()
    rows=await asyncio.gather(*(request(data) for data in inputs))
    elapsed=time.perf_counter()-started
    good=[row for row in rows if "error" not in row]
    return dict(requests=len(rows),errors=len(rows)-len(good),peak=peak,elapsed_seconds=elapsed,
                successful_rps=len(good)/elapsed,
                latency_ms=stats([x["latency_ms"] for x in good]) if good else None,rows=rows)

async def suite():
    inputs=read_fixture()
    assert len(inputs)==320
    profiles=[("n16-b512",16,512),("n128-b512",128,512),("n128-b1024",128,1024),
              ("n256-b1024",256,1024),("n128-b2048",128,2048)]
    data={}
    env={k:v for k,v in os.environ.items() if not k.upper().startswith("LLAMA_ARG_")}
    write(root/"workload.json",dict(dataset="previous synthetic AIPerf fixture first 320 semantic paraphrases",
          n_documents_per_request=2,input_sha256=hashlib.sha256(json.dumps(inputs,sort_keys=True).encode()).hexdigest(),
          warm_requests=64,measured_requests=256,closed_loop_concurrency=[64,128]))
    for name,slots,batch in profiles:
        folder=root/name
        folder.mkdir()
        port=port_number()
        args=list(setup["args"])
        for flag,value in (("--port",port),("-np",slots),("-c",slots*256)):
            args[args.index(flag)+1]=str(value)
        args.extend(["-b",str(batch),"-ub",str(batch)])
        settings=dict(slots=slots,batch=batch,context_tokens=slots*256,args=args,gpu_before=gpu_state())
        result={"settings":settings}
        with (folder/"server.log").open("wb") as log:
            proc=subprocess.Popen([setup["executable"],*args],cwd=folder,env=env,
                                   stdin=subprocess.DEVNULL,stdout=log,stderr=subprocess.STDOUT,
                                   creationflags=subprocess.CREATE_NO_WINDOW)
            try:
                url=f"http://127.0.0.1:{port}"
                timeout=aiohttp.ClientTimeout(total=30)
                connector=aiohttp.TCPConnector(limit=256,limit_per_host=256)
                async with aiohttp.ClientSession(timeout=timeout,connector=connector,trust_env=False) as session:
                    await ready(session,url,proc)
                    async with session.get(url+"/slots") as response:
                        inventory=await response.json()
                    assert isinstance(inventory,list) and len(inventory)==slots,(name,len(inventory))
                    settings["actual_slots"]=len(inventory)
                    settings["gpu_ready"]=gpu_state()
                    warm=await run_load(session,url,inputs[:64],8)
                    assert warm["errors"]==0,(name,"warmup errors",warm["errors"])
                    for concurrency in (64,128):
                        r=await run_load(session,url,inputs[64:],concurrency)
                        write(folder/f"C{concurrency}.json",r)
                        result[str(concurrency)]={k:v for k,v in r.items() if k!="rows"}
                        print(name,concurrency,json.dumps(result[str(concurrency)]),flush=True)
            except (OSError,RuntimeError,ValueError,AssertionError) as exc:
                result["error"]=str(exc)
                print(name,"FAILED",result["error"],flush=True)
            finally:
                if proc.poll() is None:
                    proc.terminate()
                    proc.wait(timeout=10)
                result["owned_process_exited"]=proc.poll() is not None
        data[name]=result
        write(root/"screen.json",data)
    for name,result in data.items():
        if "128" not in result or name=="n16-b512" or "128" not in data["n16-b512"]:
            continue
        result["ranking_disagreements"]={}
        for concurrency in (64,128):
            read=lambda path:json.loads(path.read_text(encoding="utf-8"))["rows"]
            a=read(root/"n16-b512"/f"C{concurrency}.json")
            b=read(root/name/f"C{concurrency}.json")
            disagreement=sum(x.get("winner")!=y.get("winner") for x,y in zip(a,b))
            result["ranking_disagreements"][str(concurrency)]=disagreement
    write(root/"screen.json",data)

owner=dict(pid=os.getpid(),root=str(root),started_unix=time.time())
with lease_path.open("x",encoding="utf-8") as lock:
    json.dump(owner,lock)
try:
    asyncio.run(suite())
finally:
    if lease_path.exists() and json.loads(lease_path.read_text())==owner:
        lease_path.unlink()
    write(root/"screen-closed.json",dict(lease_released=not lease_path.exists()))
