#!/usr/bin/env python3
"""Frozen, independently auditable one-minute ablations; never overwrite evidence."""
import argparse
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
import csv
import datetime
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import time
import urllib.request

import reproduce as base

ROOT = base.ROOT
TENANT = "tail-test"

def save(path, value):
    temp = path.with_suffix(path.suffix + ".writing")
    temp.write_text(json.dumps(value, ensure_ascii=False, indent=2), "utf-8")
    for attempt in range(50):
        try:
            temp.replace(path)
            return
        except PermissionError:
            if attempt == 49: raise
            time.sleep(.02)

def http(url, payload=None, timeout=90):
    data = json.dumps(payload, ensure_ascii=False).encode() if payload is not None else None
    req = urllib.request.Request(url, data=data, headers={"Authorization": "Bearer " + base.KEY, "Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as response:
        return json.load(response)

def trace_body(row, stream=True):
    return dict(model="mock", messages=[dict(role="system", content=row["system"]), dict(role="user", content=row["prompt"])],
                temperature=0, max_tokens=512, stream=stream, stream_options={"include_usage": True})

def fingerprint(answer):
    return hashlib.sha256(answer["choices"][0]["message"]["content"].encode()).hexdigest()[:16]

def native(out, own):
    n = ROOT.parent / "tools/l3"
    q, e, r = [base.free_port() for _ in range(3)]
    qp = out / "qdrant.yaml"
    save(qp, {"telemetry_disabled": True, "log_level": "WARN", "service": {"host": "127.0.0.1", "http_port": q, "grpc_port": base.free_port()},
              "storage": {"storage_path": str(out / "qdrant/data"), "snapshots_path": str(out / "qdrant/snapshots"), "temp_path": str(out / "qdrant/temp"),
                          "performance": {"max_search_threads": 4, "max_optimization_threads": 2}}})
    proc = own([str(n / "qdrant/qdrant.exe"), "--config-path", str(qp)], out / "qdrant.log")
    base.wait_http(f"http://127.0.0.1:{q}/readyz", proc, 40)
    llama = n / "llamacpp/llama-server.exe"
    gpu = n / "llamacpp-cuda/llama-server.exe"
    device = ["-ngl", "0"]
    if gpu.exists():
        p = subprocess.run([str(gpu), "--list-devices"], capture_output=True, timeout=30)
        if p.returncode == 0 and b"CUDA0:" in p.stdout+p.stderr:
            llama, device = gpu, ["-ngl", "99", "--device", "CUDA0"]
    for name, model, port, mode, ctx, slots in [
        ("embedding", "bge-small-zh-v1.5-f16.gguf", e, "--embedding", "2048", "8"),
        ("reranker", "bge-reranker-base-q4_k_m.gguf", r, "--reranking", "1024", "4")]:
        proc = own([str(llama), "-m", str(n / "models" / model), "--host", "127.0.0.1", "--port", str(port), mode,
                    "-c", ctx, "-np", slots, "-t", "4", "--no-webui", *device], out / (name + ".log"))
        base.wait_http(f"http://127.0.0.1:{port}/health", proc, 180)
    return q, e, r

def l3_options(ports, collection):
    q,e,r = ports
    req = urllib.request.Request(f"http://127.0.0.1:{q}/collections/{collection}", method="PUT", data=json.dumps({"vectors": {"size":512,"distance":"Cosine"}}).encode(), headers={"Content-Type":"application/json"})
    with urllib.request.urlopen(req,timeout=20) as response: response.read()
    return dict(enabled=True, mode="enforce", knowledge_revision="tail-fixed-v1", context_window_tokens=32768,
        chunk_tokens=2048, chunk_overlap_tokens=256, dense_candidates=20, sparse_candidates=20, fused_candidates=10, rerank_candidates=2,
        query_budget_ms=45, max_concurrent_queries=16, min_stage2_budget_ms=1, acquire_timeout_ms=2,
        profile_queue_capacity=1024,max_entries=10000,ttl_seconds=86400,shadow_sample_ratio=1,
        score=dict(question=.35,evidence=.35,session=.15,slots=.15,threshold=.55,margin=.05),
        embedding=dict(endpoint=f"http://127.0.0.1:{e}/v1/embeddings",model="BAAI/bge-small-zh-v1.5",timeout_ms=1000),
        vector_store=dict(driver="qdrant",search_concurrency=16,address=f"http://127.0.0.1:{q}",collection=collection),
        reranker=dict(endpoint=f"http://127.0.0.1:{r}/rerank",model="BAAI/bge-reranker-base",timeout_ms=1000),
        stage1=dict(index_refresh_ms=30000,local_budget_us=10000))

def audit(folder, trace, warm, corpus, seconds, before, after):
    classes = base.load_trace_classes(trace)
    summary = base.summarize(folder / "measured/requests.csv", classes)
    with (folder / "measured/requests.csv").open(encoding="utf-8-sig", newline="") as f: all_rows=list(csv.DictReader(f))
    rows=[x for x in all_rows if x["request_state"]!="outside_send_window"]
    sources=defaultdict(list)
    def add_source(row, ended):
        if row.get("status_code")=="200" and row.get("cache_status") not in ["HIT","MERGED"] and row.get("answer_fingerprint"):
            sources[row["intent_id"]].append((row["answer_fingerprint"], ended))
    for p in (folder / "warm").glob("*.csv"):
        for row in csv.DictReader(p.open(encoding="utf-8-sig",newline="")): add_source(row,0)
    for row in corpus:
        sources[row["intent_id"]].append((fingerprint(json.loads(row["answer"])),0))
    for row in rows:
        if row.get("started_at"):
            add_source(row, datetime.datetime.fromisoformat(row["started_at"]).timestamp() + int(row.get("total_elapsed_ns") or 0)/1e9)
    mismatches=[]
    for row in rows:
        if row["status_code"]=="200" and row["cache_status"] in ["HIT","MERGED"]:
            at=datetime.datetime.fromisoformat(row["started_at"]).timestamp()+int(row["first_content_elapsed_ns"])/1e9
            if not any(fp==row["answer_fingerprint"] and ended<=at for fp,ended in sources[row["intent_id"]]): mismatches.append(row["index"])
    layers=Counter(x["cache_layer"] for x in rows if x["status_code"]=="200")
    delta={k:after[k]-before[k] for k in ["offered","accepted","success","completed","reject_429","timeout_503","client_499","other_fail"]}
    starts=[datetime.datetime.fromisoformat(x["started_at"]).timestamp() for x in rows]
    summary.update(cache_layers=dict(layers),answer_source_mismatches=mismatches,pressure_delta=delta,
                   offered_per_send_second=len(rows)/seconds, send_span_seconds=max(starts)-min(starts),
                   all_tpot_coverage=summary["all"]["tpot_observed"]==summary["success"],
                   kinds_ratio=summary["kinds"].get("repeat",0)/len(rows),
                   pressure_matches_client=delta["offered"]==len(rows) and delta["success"]==summary["success"])
    summary["audit_passed"]=summary["failed"]==0 and not mismatches and summary["new_false_hits"]==0 and summary["all_tpot_coverage"] and summary["pressure_matches_client"]
    save(folder / "independent-audit.json",summary)
    return summary

def stop(proc):
    base.stop(proc)
    try: proc.wait(timeout=10)
    except subprocess.TimeoutExpired:
        proc.kill(); proc.wait(timeout=10)

def main():
    ap=argparse.ArgumentParser(); ap.add_argument("--seconds",type=int,default=60); ap.add_argument("--allow-long",action="store_true")
    ap.add_argument("--arms",default="weighted_off,first_off,diagnostic,isolation,admission,l3_on,budget20,preheat,combined")
    # --binaries 用已构建好的可执行文件代替现场构建。修复前/修复后的对照必须各自
    # 使用**对应**的二进制，否则「修复带来的差异」就分不清是源码差异还是构建差异。
    ap.add_argument("--binaries",default="")
    # 开环发压：给一条固定的到达速率（req/s）。轨迹内容、顺序、种子一个都不改，
    # 只把轨迹里的 at_ms 从"背靠背"（全 0）改成固定间隔，于是到达率与系统快慢无关。
    # 0 = 保持原来的背靠背闭环（由并发数决定负载）。
    ap.add_argument("--rps",type=float,default=0.0)
    args=ap.parse_args()
    if args.seconds<=0 or (args.seconds!=60 and not args.allow_long): raise SystemExit("Non-minute runs require --allow-long")
    parent=Path(os.environ.get("MAAS_GATEWAY_ARTIFACTS_ROOT",str(ROOT.parent)))
    if not parent.is_absolute(): raise SystemExit("Artifacts root must be absolute")
    out=parent / ("tail-fixed-"+datetime.datetime.now().strftime("%Y%m%d-%H%M%S")); out.mkdir()
    env={"GOMAXPROCS":"1","MAAS_GATEWAY_PROJECT_ROOT":str(ROOT)}
    owned=[]; results=[]
    def own(cmd,log):
        p=base.spawn(cmd,log,env);owned.append(p);return p
    def status(**fields):
        save(out / "status.json",fields); print(json.dumps(fields),flush=True)
    status(phase="building",directory=str(out))
    binaries=out / "bin";binaries.mkdir()
    if args.binaries:
        supplied=Path(args.binaries)
        if not supplied.is_absolute(): raise SystemExit("--binaries must be absolute")
        for name in ("gateway.exe","mock.exe","loadgen.exe"):
            src=supplied/name
            if not src.exists(): raise SystemExit(f"missing prebuilt binary: {src}")
            shutil.copy2(src,binaries/name)
        save(out/"binaries-source.json",dict(source=str(supplied),supplied=True))
    else:
        for name,target in [("gateway","./cmd/gateway"),("mock","./services/mock-backend"),("loadgen","./tools/loadgen")]:
            base.run(["go","build","-o",str(binaries/(name+".exe")),target],ROOT,env,out/(name+"-build.log"))
    trace=out/"measured.jsonl"; training=out/"training.jsonl"; warm=out/"warm.jsonl"
    dataset_size=max(64,(max(20000,args.seconds*300)+1599)//1600)
    def generate(path,seed,count):
        base.run([str(binaries/"loadgen.exe"),"-model","mock","-repeat-mode","semantic","-repeat-ratio","0.5","-dataset-size",str(dataset_size),"-max-tokens","512",
                  "-input-length-mix","alternating","-rps","0","-warmup","0","-duration",str(args.seconds)+"s","-trace-seed",str(seed),"-trace-count",str(count),"-trace-out",str(path)],ROOT,env,out/(path.stem+"-generate.log"))
        return [json.loads(x) for x in path.read_text("utf-8").splitlines()]
    def normalize(rows):
        for row in rows:
            row["at_ms"]=0
            if row.get("input_class")=="long": row["system"] += "\n"+row["system"]
        return rows
    measured=normalize(generate(trace,20261029,max(20000,args.seconds*300)))
    grouped={k:[r for r in measured if r["kind"]==k] for k in ["repeat","new"]}
    measured=[r for pair in zip(grouped["repeat"],grouped["new"]) for r in pair]
    eval_text={(x["system"],x["prompt"]) for x in measured}
    assert len(eval_text)==len(measured),"Evaluation text must be byte unique"
    history=normalize(generate(training,20261030,1024))
    train=[r for r in history if r["kind"]=="repeat" and (r["system"],r["prompt"]) not in eval_text]
    picks={}
    for row in train:picks.setdefault((row["intent_id"],row["input_class"]),row)
    intents=sorted({x[0] for x in picks}); split=set(intents[:len(intents)//2])
    warm_rows=[r for (i,c),r in picks.items() if i in split]
    frequency=Counter(x["intent_id"] for x in train)
    # 预热语料只取**训练历史**里频次达标的意图，且按历史频次降序排列：
    # 上限（cache.l3.miss_conversion.max_preheat）截断时保留的是真正热的那些，
    # 而不是文件顺序里的任意一批。正式轨迹的文本已经在上面的 eval_text 里排除了。
    extra_rows=sorted([r for (i,c),r in picks.items() if i not in split and frequency[i]>=3],
                      key=lambda r:(-frequency[r["intent_id"]],r["intent_id"],r["input_class"]))
    def write_trace(path,rows):
        for i,row in enumerate(rows,1):row["i"]=i
        path.write_text("".join(json.dumps(x,ensure_ascii=False)+"\n" for x in rows),"utf-8")
    # 开环：把正式轨迹的到达时刻排成固定间隔。
    #
    # 只改 at_ms —— 请求内容、顺序、kind、输入类别、随机种子全部不变，
    # 因此"同一批请求"这件事在开环下依然成立，变的只有到达时刻。
    # at_ms=0 是背靠背（闭环）；at_ms=(i-1)*1000/rps 是定速开环。
    if args.rps>0:
        step=1000.0/args.rps
        for i,row in enumerate(measured,1):row["at_ms"]=int(round((i-1)*step))
    write_trace(trace,measured);write_trace(warm,warm_rows)
    protocol=dict(seconds=args.seconds,dataset_size=dataset_size,concurrency=1000,nodes=["fast","slow","fast","slow"],low_load_output_target=100,output_units=512,
                  queue_threshold=16,queue_slope_ms=4,max_queue_delay_ms=400,batch_profile="weak",trace_sha256=base.sha256(trace),training_sha256=base.sha256(training),
                  warm_sha256=base.sha256(warm),warm_count=len(warm_rows),preheat_count=len(extra_rows),input_threshold=4000,
                  max_concurrent_dials=16,gomaxprocs=1,arms=args.arms.split(","),binaries={p.name:base.sha256(p) for p in binaries.glob("*.exe")},
                  load_mode=("open_loop" if args.rps>0 else "closed_loop"),target_rps=args.rps)
    save(out/"protocol.json",protocol)
    native_ports=None
    try:
        for arm in args.arms.split(","):
            folder=out/arm;folder.mkdir();(folder/"warm").mkdir();(folder/"measured").mkdir()
            status(phase="starting",arm=arm,completed=len(results),directory=str(out))
            l3=arm in ["l3_on","budget20","preheat","combined","l3fix"]
            preheat=arm in ["preheat","combined","l3fix"]
            if l3 and native_ports is None:native_ports=native(out,own)
            ports=[base.free_port() for _ in range(4)];gp=base.free_port();url=f"http://127.0.0.1:{gp}"
            case_owned=[]
            try:
                for i,port in enumerate(ports):
                    cmd=[str(binaries/"mock.exe"),"-addr",f"127.0.0.1:{port}","-node-id",f"node-{i+1}","-model-name","mock","-base-latency-ms",str(438 if i%2==0 else 876),
                         "-tpot-duration","9500000ns","-tokens-min","512","-tokens-max","512","-max-inflight","512","-queue-threshold","16","-queue-slope-ms","4",
                         "-max-queue-delay-ms","400","-tpot-batch-profile","weak","-prefix-cache-capacity","0","-diagnostic-timings","-stage-timing-header"]
                    p=own(cmd,folder/f"mock-{i+1}.log");case_owned.append(p);base.wait_http(f"http://127.0.0.1:{port}/health",p,20)
                corpus=[]
                if preheat:
                    freq=Counter(x["intent_id"] for x in train)
                    def answer(row):
                        result=http(f"http://127.0.0.1:{ports[0]}/v1/chat/completions",trace_body(row,False))
                        return dict(tenant_id=TENANT,model="mock",model_revision="mock",messages=trace_body(row)["messages"],parameters=dict(temperature=0,max_tokens=512),
                                    count=freq[row["intent_id"]],tail=True,cacheable=True,fence="ok",answer=json.dumps(result,ensure_ascii=False),intent_id=row["intent_id"])
                    with ThreadPoolExecutor(max_workers=32) as pool:corpus=list(pool.map(answer,extra_rows))
                corpus_path=folder/"independent-corpus.jsonl"
                corpus_path.write_text("".join(json.dumps(x,ensure_ascii=False)+"\n" for x in corpus),"utf-8")
                cfg=dict(server=dict(listen=f"127.0.0.1:{gp}"),auth=dict(api_keys=[base.KEY],key_tenants={base.KEY:TENANT}),
                    upstream=dict(max_idle_conns=2048,max_idle_conns_per_host=512,max_conns_per_host=512,max_concurrent_dials=16),
                    metrics=dict(enabled=True,miss_tail=dict(enabled=arm in ["diagnostic","combined","l3fix"],capacity=8192),
                                 # 分段归因在**所有**组都开着：只有各组的插桩完全一致，
                                 # "这一组慢在哪一段"才与其它组可比。某组单独关掉插桩，
                                 # 它与别的组的差异就多了一个变量。
                                 latency_phases=dict(enabled=True,capacity=8192,slow_fraction=0.01)),
                    routing=dict(strategy="weighted_cost" if arm=="weighted_off" else "first_token",max_concurrency_per_instance=512,ttft_normalize_ms=3000,tie_epsilon=.002,
                                 queue=dict(enabled=True,short_capacity=2048,long_capacity=2048,max_wait_ms=2000,retry_interval_ms=1),
                                 input_isolation=dict(enabled=arm in ["isolation","combined"],input_token_threshold=4000,members=["node-1","node-3"],reserved_slots=64,overflow="supplemental"),
                                 admission=dict(enabled=arm in ["admission","combined"],fallback="off",default=dict(max_inflight_requests=512,max_conns=512))),
                    models=[dict(name="mock",backend_model="mock",endpoints=[dict(id=f"node-{i+1}",url=f"http://127.0.0.1:{p}",weight=1) for i,p in enumerate(ports)])],
                    cache=dict(enabled=True,l1=dict(max_entries=10000,ttl_seconds=600),l2=dict(driver="memory",ttl_seconds=600),
                               miss_conversion=dict(enabled=preheat,corpus=str(corpus_path),min_repeats=3,max_preheat=128,tail_only=True)))
                if l3:
                    cfg["cache"]["l3"]=l3_options(native_ports,"fixed_"+arm)
                    if arm in ["budget20","combined","l3fix"]:cfg["cache"]["l3"]["sync_budget_ms"]=20
                save(folder/"gateway.json",cfg)
                gateway=own([str(binaries/"gateway.exe"),"-config",str(folder/"gateway.json")],folder/"gateway.log");case_owned.append(gateway)
                base.wait_http(url+"/readyz",gateway,60)
                base.run([str(binaries/"loadgen.exe"),"-trace",str(warm),"-url",url,"-key",base.KEY,"-model","mock","-concurrency","64","-label","warm","-out-dir",str(folder/"warm")],ROOT,env,folder/"warm.log")
                if l3:
                    limit=time.monotonic()+60
                    while time.monotonic()<limit:
                        stats=http(url+"/debug/cache").get("semantic_l3",{})
                        if stats.get("stores",0)>=len(warm_rows)+len(corpus):break
                        time.sleep(.2)
                    else:raise RuntimeError("semantic training profiles were not ready before measurement")
                before=http(url+"/debug/pressure");save(folder/"pressure-before.json",before)
                status(phase="measuring",arm=arm,completed=len(results),directory=str(out))
                base.run([str(binaries/"loadgen.exe"),"-trace",str(trace),"-url",url,"-key",base.KEY,"-model","mock","-concurrency","1000","-connection-warm","1000",
                          "-dial-concurrency","128","-trace-send-for",str(args.seconds)+"s","-drain","30s","-request-timeout","30s","-label",arm,
                          "-out-dir",str(folder/"measured"),"-csv",str(folder/"measured/requests.csv")],ROOT,env,folder/"measured.log")
                after=http(url+"/debug/pressure");save(folder/"pressure-after.json",after);save(folder/"cache-after.json",http(url+"/debug/cache"))
                # 分段归因快照：TTFT / TPOT 的慢尾由哪一段贡献。
                save(folder/"latency-phases.json",http(url+"/debug/latency-phases"))
                if arm in ["diagnostic","combined","l3fix"]:save(folder/"miss-tail.json",http(url+"/debug/miss-tail"))
                result=audit(folder,trace,warm,corpus,args.seconds,before,after);result["arm"]=arm;results.append(result);save(out/"results.json",results)
                status(phase="audited",arm=arm,passed=result["audit_passed"],failed=result["failed"],completed=len(results),directory=str(out))
            finally:
                for p in reversed(case_owned):stop(p)
    finally:
        for p in reversed(owned):stop(p)
        save(out/"cleanup.json",dict(all_exited=all(p.poll() is not None for p in owned),processes=[dict(pid=p.pid,exit_code=p.poll()) for p in owned]))
    status(phase="complete",directory=str(out),completed=len(results),passed=all(x["audit_passed"] for x in results))

if __name__=="__main__": main()
