from contextlib import ExitStack
import hashlib
import http.client
import json
import math
import os
from pathlib import Path
import re
import signal
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request

from cuda_reranker import check_cuda, cuda_process_memory, offload_proof, reranker_command, validate_scores

root=Path(__file__).resolve().parent
slots=int((root/"slot-count").read_text())
if slots not in (16,64):
    raise RuntimeError("expected 16 or 64 CUDA reranker slots")
batch_mode=(root/"batch-mode").read_text("utf-8").strip()
if batch_mode not in ("on","off"):
    raise RuntimeError("expected embedding batch mode 'off' or 'on'")
batch_enabled=batch_mode=="on"
model="Qwen3.6-27B-GPTQ-Int4"
urls=[f"http://127.0.0.1:{8000+i}" for i in range(4)]
gateway="http://127.0.0.1:19490"
vector="http://127.0.0.1:19433"
embed="http://127.0.0.1:19481"
rerank="http://127.0.0.1:19482"
aiperf=root/".aiperf"/"bin"/"aiperf"
seeds=json.loads((root/"seeds.json").read_text())
cfg=json.loads((root/"gateway.json").read_text())
collection=cfg["cache"]["l3"]["vector_store"]["collection"]

def dump(path, data):
    path.write_text(json.dumps(data,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")

def request(url, payload=None, method=None, timeout=10):
    data=None if payload is None else json.dumps(payload).encode()
    req=urllib.request.Request(url,data=data,method=method,headers={"Content-Type":"application/json"})
    opener=urllib.request.build_opener(urllib.request.ProxyHandler({}))
    with opener.open(req,timeout=timeout) as response:
        return response.read().decode(),dict(response.headers)

def ready(url, process=None, timeout=50):
    deadline=time.monotonic()+timeout
    while time.monotonic()<deadline:
        if process and process.poll() is not None:
            raise RuntimeError(f"Process {process.args[0]} exited {process.returncode}, see its log")
        try:
            request(url,timeout=2)
            return
        except (urllib.error.URLError,OSError):
            time.sleep(.5)
    raise TimeoutError(url)

def await_idle(timeout=45):
    deadline=time.monotonic()+timeout
    while time.monotonic()<deadline:
        active=[]
        for u in urls:
            body,_=request(u+"/metrics",timeout=3)
            counts=re.findall(r'^vllm:num_requests_(?:running|waiting)(?:\{.*?\})? ([0-9.eE+-]+)$',body,re.M)
            if not counts:
                raise RuntimeError(f"No vLLM inflight metrics at {u}")
            active.extend(float(n) for n in counts)
        if not any(active):
            return
        time.sleep(1)
    raise TimeoutError("vLLM queues did not drain")

def warm(u, seed):
    payload={**seed["payload"],"stream_options":{"include_usage":True}}
    sse,headers=request(u+"/v1/chat/completions",payload,timeout=40)
    chunks=[json.loads(line[6:]) for line in sse.splitlines()
            if line.startswith("data: ") and line!="data: [DONE]"]
    answer="".join(c["choices"][0].get("delta",{}).get("content") or "" for c in chunks if c.get("choices")).strip()
    if "[DONE]" not in sse or answer!=seed["expected"]:
        raise RuntimeError(f"Seed {seed['intent']} answer {answer!r}, expected {seed['expected']!r}")
    return {"url":u,"intent":seed["intent"],"answer":answer,
            "cache":{k:v for k,v in headers.items() if k.lower().startswith("x-cache")},
            "usage":next((c["usage"] for c in chunks if c.get("usage")),None)}

def gpu_memory(device):
    output=subprocess.check_output(
        ["nvidia-smi","-i",device,"--query-gpu=memory.total,memory.used,memory.free",
         "--format=csv,noheader,nounits"],text=True,timeout=8)
    total,used,free=map(int,output.split(","))
    return {"total_mib":total,"used_mib":used,"free_mib":free}

def slot_context(log, full=True):
    text=log.read_text(encoding="utf-8")
    row=re.search(r"initializing, n_slots\s*=\s*(\d+), n_ctx_slot\s*=\s*(\d+)",text)
    if not row or tuple(map(int,row.groups()))!=(slots,256):
        raise RuntimeError("startup slot configuration disagrees with the selected arm")
    values={"n_slots":int(row[1]),"n_ctx_slot":int(row[2])}
    if full:
        for key,expected in {"n_ctx":256*slots,"n_ctx_seq":256,"n_batch":512,"n_ubatch":512}.items():
            match=re.search(r"llama_context:\s+"+key+r"\s*=\s*(\d+)",text)
            if not match or int(match[1])!=expected:
                raise RuntimeError("unexpected llama context field "+key)
            values[key]=int(match[1])
    elif "setting n_batch = n_ubatch = 512" not in text:
        raise RuntimeError("live server did not record expected batch normalization")
    return values

def start_gateway(folder, stack):
    runtime=root.parent.parent/"routecache-int4-c64-gpu-rerank-20261119"/"tools"
    cuda_bin=Path((runtime/"llama-cuda.path").read_text().strip()).resolve(strict=True)
    requested=(root/"reranker-gpu.uuid").read_text().strip()
    cuda_env,cuda_device=check_cuda(cuda_bin,requested)
    if cfg["cache"]["l3"]["reranker"]["endpoint"]!=rerank+"/rerank":
        raise RuntimeError("unexpected gateway rerank endpoint")
    def start(role,args,env=None,*,cwd=None):
        log=stack.enter_context((folder/(role+".log")).open("w",encoding="utf-8"))
        proc=subprocess.Popen([str(x) for x in args],cwd=cwd or root,env=env,stdout=log,stderr=subprocess.STDOUT)
        def close():
            if proc.poll() is None:
                proc.terminate()
                try:
                    proc.wait(15)
                except subprocess.TimeoutExpired:
                    proc.kill()
                    proc.wait()
        stack.callback(close)
        return proc

    deadline=time.monotonic()+80
    while not all((root/"tools"/(n+".path")).is_file() for n in ("qdrant","llama")):
        if time.monotonic()>=deadline:
            raise TimeoutError("Semantic dependencies not installed")
        time.sleep(1)
    llama=Path((root/"tools"/"llama.path").read_text().strip())
    qdrant=Path((root/"tools"/"qdrant.path").read_text().strip())
    storage=folder/"qdrant-state"
    storage.mkdir()
    qcfg={"log_level":"WARN","telemetry_disabled":True,
          "service":{"host":"127.0.0.1","http_port":19433,"grpc_port":19434,"enable_cors":False},
          "storage":{"storage_path":str(storage/"storage"),"snapshots_path":str(storage/"snapshots"),
            "performance":{"max_optimization_threads":2,"max_search_threads":8},
            "wal":{"wal_capacity_mb":1,"wal_segments_ahead":0}}}
    dump(folder/"qdrant.yaml",qcfg)
    env={**os.environ,"QDRANT__SERVICE__HOST":"127.0.0.1","QDRANT__SERVICE__HTTP_PORT":"19433",
         "QDRANT__SERVICE__GRPC_PORT":"19434","QDRANT__STORAGE__STORAGE_PATH":str(storage/"storage"),
         "QDRANT__STORAGE__SNAPSHOTS_PATH":str(storage/"snapshots")}
    q=start("qdrant",[qdrant,"--config-path",folder/"qdrant.yaml","--disable-telemetry"],env)
    embedding_args=["--host","127.0.0.1","--no-webui","-t","16","-tb","16","-c","4096","-np","16"]
    e=start("embedding",[llama,"-m",root/"models"/"bge-small-zh-v1.5-f16.gguf","--port",19484,"--embedding","-ngl","0",*embedding_args])
    rerank_model=root/"models"/"bge-reranker-base-q4_k_m.gguf"
    memory_before=gpu_memory(requested)
    audited=start("reranker-preflight",reranker_command(cuda_bin,rerank_model,19482,slots=slots),cuda_env,cwd=cuda_bin.parent)
    ready(rerank+"/health",audited)
    proof=offload_proof(folder/"reranker-preflight.log",19482)
    configured_context=slot_context(folder/"reranker-preflight.log")
    if proof["offloaded_layers"] != 13 or proof["layers"] != 13:
        raise RuntimeError("expected 13/13 reranker layers on CUDA")
    audited.terminate()
    audited.wait(timeout=12)
    default_launcher=root.parent.parent/"routecache-gpu-rerank"/"start_bge.py"
    default_call=[sys.executable,"-B",str(default_launcher)]
    configured=json.loads(subprocess.check_output(default_call+["--print-command"],text=True,timeout=15))
    arguments=configured["argv"]
    expected=reranker_command(cuda_bin,rerank_model.resolve(),19482,verbosity=3,slots=slots)
    if configured["cuda_visible_devices"] != requested or arguments != expected:
        raise RuntimeError("default BGE entry diverges from the frozen measurement settings")
    x=start("reranker",default_call,cuda_env,cwd=default_launcher.parent)
    ready(vector+"/healthz",q)

    embedding_service="http://127.0.0.1:19484"
    ready(embedding_service+"/health",e)
    embedding_config=cfg["cache"]["l3"]["embedding"]
    proxy=start("embedding-batch",[root/"embedding-batch-linux-amd64",
        "-listen","127.0.0.1:19481","-upstream",embedding_service,
        "-model",embedding_config["model"],"-dimensions","512","-window","750us",
        "-max-batch","4","-timeout",f"{embedding_config['timeout_ms']}ms",
        f"-batch={str(batch_enabled).lower()}"])
    ready(embed+"/health",proxy)
    samples=["cache retention duration","embedding dimensions","reranker candidates","entry count"]
    def value(response):
        data=json.loads(response)["data"]
        if len(data)!=1 or len(data[0]["embedding"])!=512:
            raise RuntimeError("expected one 512-dimensional embedding")
        return data[0]["embedding"]
    profile_inputs=[{"model":embedding_config["model"],"input":sample} for sample in samples]
    refs=[value(request(embedding_service+"/v1/embeddings",body)[0]) for body in profile_inputs]
    embedding_cosines=[]
    for _ in range(4):
        with ExitStack() as connections:
            peers=[http.client.HTTPConnection("127.0.0.1",19481,timeout=6) for _ in samples]
            for peer in peers:
                connections.callback(peer.close)
                peer.connect()
            for peer,body in zip(peers,profile_inputs):
                peer.request("POST","/v1/embeddings",json.dumps(body),{"Content-Type":"application/json"})
            got=[]
            for peer in peers:
                with peer.getresponse() as response:
                    if response.status!=200:
                        raise RuntimeError("live embedding batch probe returned a failure")
                    got.append(value(response.read()))
        for a,b in zip(refs,got):
            denom=math.sqrt(math.fsum(v*v for v in a)*math.fsum(v*v for v in b))
            embedding_cosines.append(math.fsum(x*y for x,y in zip(a,b))/denom if denom else 0.)
    batch_proof=json.loads(request(embed+"/_batch_stats")[0])
    sizes=batch_proof["requests_by_items"]
    has_batch=any(count>0 for size,count in sizes.items() if int(size)>1)
    if batch_proof["enabled"]!=batch_enabled or has_batch!=batch_enabled:
        raise RuntimeError("embedding adapter probe did not confirm the requested mode")
    if min(embedding_cosines)<.999:
        raise RuntimeError("live batched embedding parity did not reach 0.999 cosine")
    dump(folder/"embedding-batch-proof.json",{"minimum_cosine":min(embedding_cosines),"vectors":len(embedding_cosines),
        "probe_requests_by_items":sizes,"enabled":batch_enabled,"window_us":750,"max_batch":4})
    ready(rerank+"/health",x)
    live_context=slot_context(folder/"reranker.log",full=False)
    proc_args=(Path("/proc")/str(x.pid)/"cmdline").read_bytes().rstrip(b"\x00").decode().split("\x00")
    wrapped=(len(proc_args)==len(arguments)+3 and Path(proc_args[0]).name=="ld-linux-x86-64.so.2"
             and proc_args[1]=="--library-path" and Path(proc_args[3]).name=="llama-server"
             and proc_args[4:]==arguments[1:])
    if proc_args!=arguments and not wrapped:
        raise RuntimeError("the actual BGE process arguments do not match the installed launcher")
    dump(folder/"default-bge-entry.json",{
        "entry":str(default_launcher),"entry_sha256":hashlib.sha256(default_launcher.read_bytes()).hexdigest(),
        "actual_argv_verified":True,"loader_wrapper":wrapped,"pid":x.pid,"argv":arguments,
    })
    memory_live=gpu_memory(requested)
    if memory_live["free_mib"] <= 0:
        raise RuntimeError("no GPU memory headroom after reranker startup")
    dump(folder/"reranker-slot-proof.json",{
        "argv":arguments,"preflight_context":configured_context,"running_context":live_context,
        "physical_device":requested,"gpu_memory_before":memory_before,"gpu_memory_live":memory_live,
    })
    probe_docs=["Cache entries expire after 1800 seconds.","The embedding vector is 512 dimensions."]
    rerank_probe=json.loads(request(rerank+"/rerank",{
        "model":cfg["cache"]["l3"]["reranker"]["model"],
        "query":"How long does the cache retain an entry?",
        "documents":probe_docs,"texts":probe_docs,
    })[0])
    scores=validate_scores(rerank_probe,len(probe_docs))
    if scores[0] <= scores[1]:
        raise RuntimeError("CUDA reranker failed its startup ranking sample")
    dump(folder/"reranker-cuda.json",proof | {
        "cuda_device":cuda_device,
        "selected_gpu":cuda_env["CUDA_VISIBLE_DEVICES"],
        "benchmark_pid":x.pid,
        "benchmark_cuda_memory_mib":cuda_process_memory(cuda_env["CUDA_VISIBLE_DEVICES"],x.pid),
        "benchmark_log_verbosity":3,
        "offload_proof_phase":"before measurement",
        "binary_sha256":hashlib.sha256(cuda_bin.read_bytes()).hexdigest(),
        "model_sha256":hashlib.sha256(rerank_model.read_bytes()).hexdigest(),
    })
    body,_=request(embed+"/v1/embeddings",{"model":"BAAI/bge-small-zh-v1.5","input":["自检"]})
    vec=json.loads(body)["data"][0]["embedding"]
    assert len(vec)==512 and all(map(math.isfinite,vec))
    request(vector+f"/collections/{collection}",{"vectors":{"size":512,"distance":"Cosine"}},method="PUT")
    env={k:v for k,v in os.environ.items() if not k.startswith("ROUTECACHE_")}
    env["ROUTECACHE_EMBEDDING_TIMING_FILE"]=str(folder/"embedding-timing.tsv")
    env["ROUTECACHE_RERANK_HTTP_TIMING"]="1"
    g=start("gateway",[root/"gateway","-config",root/"gateway.json","-routing","dynamic","-semantic-shutdown-drain","8s"],env)
    ready(gateway+"/readyz",g)
    if not (folder/"embedding-timing.tsv").is_file():
        raise RuntimeError("embedding timing output was not created")
    return g

def snapshot(folder, stage, hosts):
    directory=folder/stage
    directory.mkdir(exist_ok=True)
    for label,url in hosts:
        (directory/(label+".prom")).write_text(request(url+"/metrics",timeout=5)[0],encoding="utf-8")
        if label=="gateway":
            for name in ("cache","instances"):
                try:
                    (directory/(name+".json")).write_text(request(url+"/debug/"+name)[0],encoding="utf-8")
                except urllib.error.URLError as error:
                    (directory/(name+".error")).write_text(str(error),encoding="utf-8")
    if any(label=="gateway" for label,_ in hosts):
        dump(directory/"embedding-batch.json",json.loads(request(embed+"/_batch_stats")[0]))
        dump(directory/"embedding-timing-offset.json",{"bytes":(folder/"embedding-timing.tsv").stat().st_size})
        dump(directory/"reranker-log-offset.json",{
            "bytes":(folder/"reranker.log").stat().st_size,"unix_ns":time.time_ns(),
        })


def sample(folder, hosts, stop):
    names=re.compile(r'^(?:vllm:(?:num_requests_running|num_requests_waiting|kv_cache_usage_perc|generation_tokens_total|prompt_tokens_total|prefix_cache_hits_total|prefix_cache_queries_total)|routecache_.*(?:inflight|queue_depth|active_queries))')
    with (folder/"timeline.jsonl").open("w",encoding="utf-8") as stream:
        while not stop.is_set():
            now=time.time_ns()
            row={"time_ns":now,"metrics":{}}
            row["gpu"] = subprocess.check_output(
                ["nvidia-smi", "--query-gpu=index,uuid,pstate,temperature.gpu,clocks.current.sm,clocks.current.memory,utilization.gpu,utilization.memory,power.draw,power.limit,memory.free,pcie.link.gen.current,pcie.link.width.current,clocks_event_reasons.active", "--format=csv,noheader,nounits"],
                text=True, timeout=4,
            ).splitlines()
            for label,url in hosts:
                try:
                    row["metrics"][label]=[line for line in request(url+"/metrics",timeout=2)[0].splitlines() if names.match(line)]
                except (urllib.error.URLError,OSError) as error:
                    row["metrics"][label]={"error":str(error)}
            stream.write(json.dumps(row,separators=(",",":"))+"\n")
            stream.flush()
            stop.wait(max(.05,1-(time.time_ns()-now)/1e9))

def run_arm(arm):
    folder=root/arm
    folder.mkdir()
    with ExitStack() as stack:
        direct=arm=="D"
        hosts=[(f"gpu{i}",u) for i,u in enumerate(urls)]
        if not direct:
            start_gateway(folder,stack)
            hosts.append(("gateway",gateway))
        await_idle()
        rows=[]
        if not direct:
            rows.append(warm(gateway,seeds[0]))
            dump(folder/"gateway-smoke.json",rows[0]|{"expected":seeds[0]["expected"],"done":True})
            for seed in seeds[1:]:
                rows.append(warm(gateway,seed))
            deadline=time.monotonic()+45
            while time.monotonic()<deadline:
                body,_=request(vector+f"/collections/{collection}/points/scroll",
                               {"limit":64,"with_payload":False,"with_vector":False})
                points=json.loads(body)["result"]["points"]
                if len(points)>=4:
                    dump(folder/"seed-points.json",points)
                    break
                time.sleep(.5)
            else:
                raise TimeoutError("Four semantic seed profiles were not indexed")
        dump(folder/"seeds.json",rows)
        await_idle()
        snapshot(folder,"before",hosts)
        with (folder/"gateway.log").open(encoding="utf-8") as log:
            traced={"semantic_observation":False,"rerank_http_timing_start":False}
            for line in log:
                for key in traced:
                    if f'"{key}"' in line:
                        traced[key]=True
        if not all(traced.values()):
            raise RuntimeError("required gateway timing unavailable before measurement: "+str(traced))
        print(f"READY slots={slots} context={slots*256} smoke verified",flush=True)
        targets=urls if direct else [gateway]
        command=[aiperf,"profile","--model",model,*[arg for u in targets for arg in ("--url",u)],
            "--endpoint-type","chat","--streaming","--input-file",root/"workload.jsonl",
            "--custom-dataset-type","mooncake_trace","--no-fixed-schedule","--dataset-sampling-strategy","sequential",
            "--concurrency",(root/"concurrency").read_text().strip(),"--request-count","20000","--benchmark-duration","60","--benchmark-grace-period","60",
            "--request-timeout-seconds","45","--wait-for-model-timeout","0","--tokenizer","sokada4/Qwen3.6-27B-GPTQ-Int4","--use-server-token-count",
            "--use-legacy-max-tokens","--random-seed","20261119","--workers-max","4","--record-processors","2",
            "--ui","none","--no-gpu-telemetry","--no-server-metrics","--export-level","raw","--export-http-trace",
            "--artifact-dir",folder/"aiperf"]
        command=[str(x) for x in command]
        receipt={"command":command,"arm":arm,"started":time.time(),"backend_urls":urls,"reranker_slots":slots}
        dump(folder/"receipt.json",receipt)
        print(f"START {arm} C64 60s",flush=True)
        stop=threading.Event()
        sampler=threading.Thread(target=sample,args=(folder,hosts,stop),daemon=True)
        sampler.start()
        try:
            with (folder/"aiperf.log").open("w",encoding="utf-8") as log:
                env={**os.environ,"HF_HUB_CACHE":str(root/"hf-cache"),"HF_HUB_OFFLINE":"1","TOKENIZERS_PARALLELISM":"false","OMP_NUM_THREADS":"2"}
                result=subprocess.run(command,cwd=root,env=env,stdout=log,stderr=subprocess.STDOUT,timeout=240,check=False)
            receipt["exit_code"]=result.returncode
            if result.returncode:
                raise RuntimeError(f"AIPerf {arm} exit code {result.returncode}, see {folder/'aiperf.log'}")
            await_idle()
        finally:
            stop.set()
            sampler.join(12)
            receipt["finished"]=time.time()
            dump(folder/"receipt.json",receipt)
            snapshot(folder,"after",hosts)
        assert (folder/"aiperf"/"profile_export_aiperf.json").is_file(),f"Missing AIPerf export for {arm}"
        print(f"FINISH {arm}",flush=True)

if __name__=="__main__":
    import sys
    armed=sys.argv[1:] or ["G"]
    for u in urls:
        actual=json.loads(request(u+"/v1/models")[0])["data"][0]
        assert actual["id"]==model and actual["max_model_len"]==32768,actual
    for arm in armed:
        assert arm=="G"
        run_arm(arm)
    print("BENCH_FINISHED",flush=True)
