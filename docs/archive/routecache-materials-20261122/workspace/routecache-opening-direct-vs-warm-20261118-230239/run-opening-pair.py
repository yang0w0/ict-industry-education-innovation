
import asyncio
import hashlib
import json
import os
import statistics
import sys
import time
from pathlib import Path

import aiohttp

sys.dont_write_bytecode = True
root=Path(__file__).resolve().parent
previous, reference, native=map(Path,sys.argv[1:])
sys.path.insert(0,str(reference))
import run as driver

driver.R=root
driver.prepare()
m=driver.read(root/"manifest.json")
settings=driver.read(native/"selected-profile.json")
ready_cfg=driver.read(Path(settings["gateway_config"]))
driver.save("reranker-runtime.json",settings["reranker"])
modes=[]
for name in ("direct","seeded-gpu-warm"):
    template = "D" if name=="direct" else "G"
    arm=dict(next(a for a in m["arms"] if a["name"]==template),name=name,concurrency=128,
             title=name,gateway_binary=str(root/"bin/gateway.exe"),diagnostic_phases=True)
    modes.append(arm)
    driver.save(f"configs/{name}.json",ready_cfg)
(root/"bin/gateway.exe").write_bytes(Path(settings["gateway_binary"]).read_bytes())
assert driver.sha(root/"bin/gateway.exe")==settings["gateway_sha256"]

runner_path=root/"effective-runner.py"
text=runner_path.read_text(encoding="utf-8")
text=driver.replace_one(text,"runtime['parallel_slots'] in (4,8,16)","runtime['parallel_slots']==256")
runner_path.write_text(text,encoding="utf-8")
m.update(arms=modes,gateway_sha256=settings["gateway_sha256"],concurrency=128,window_seconds=None,
         runner_sha256=driver.sha(runner_path),type="single burst diagnostic",
         request_count=128,quiet_before_burst_seconds=18,
         config_sha256={a["name"]:driver.sha(root/f'configs/{a["name"]}.json') for a in modes})
driver.save("manifest.json",m)
runner, paths=driver.initialize(m)
truth=driver.load("startup_fixture",driver.FIX.parent/"truth-round-05/make_fixture.py")
def first_rows(path,count):
    with path.open(encoding="utf-8") as file:
        return [json.loads(file.readline()) for _ in range(count)]

inputs=first_rows(paths["inputs"],128)
labels={x["session_id"]:x for x in first_rows(paths["labels"],128)}
expected={x["session_id"]:x for x in first_rows(paths["oracle"],128)}
assert {x["session_id"] for x in inputs} == set(labels) == set(expected)
for item in inputs:
    assert truth.key(item["payload"])==expected[item["session_id"]]["request_sha256"]

def stats(values):
    v=sorted(values)
    return dict(n=len(v),p50=statistics.median(v),p95=v[(95*len(v)+99)//100-1],
                p99=v[(99*len(v)+99)//100-1],max=v[-1]) if v else {"n":0}

def ready_index(count):
    deadline=time.monotonic()+14
    while time.monotonic()<deadline:
        state=runner.request(19490,"/debug/cache")["body"]["semantic_l3"]
        ri=state["stage1_index"]
        if ri["ready"] and ri["entries"]==count:
            return state
        time.sleep(.1)
    raise RuntimeError(f"Stage 1 did not confirm {count} indexed profiles: {ri}")

async def warm_reranker():
    active=0
    peak=0
    async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=12),trust_env=False) as session:
        async def warm(i):
            nonlocal active,peak
            payload=dict(model="BAAI/bge-reranker-base", query=f"启动自检的采样记录编号是多少 {i:02d}",
                documents=[f"本地健康检查样例 {i:02d}。检查启动服务是否能给两段独立文本返回相关性分数。",
                           f"例行设备检查 {i:02d}。这里记录的是和用户流量隔离的合成文本，用于初始化批处理。"])
            active+=1
            peak=max(peak,active)
            try:
                async with session.post("http://127.0.0.1:19482/rerank",json=payload) as r:
                    return r.status==200 and len((await r.json())["results"])==2
            finally:
                active-=1
        t=time.monotonic()
        outputs=await asyncio.gather(*(warm(i) for i in range(22)))
        return dict(requests=len(outputs),correct=sum(outputs),peak=peak,seconds=time.monotonic()-t)

async def burst(direct):
    timeout=aiohttp.ClientTimeout(total=25)
    connector=aiohttp.TCPConnector(limit=128,limit_per_host=128)
    active=0
    peak=0
    launch=time.perf_counter()
    async with aiohttp.ClientSession(timeout=timeout,connector=connector,trust_env=False) as session:
        async def request(item):
            nonlocal active,peak
            sid=item["session_id"]
            headers={"Authorization":"Bearer "+runner.KEY,"Accept":"text/event-stream"}
            active+=1
            peak=max(peak,active)
            started=time.perf_counter()
            port = runner.PORTS[labels[sid]["sequence"] % 4] if direct else 19490
            try:
                async with session.post(f"http://127.0.0.1:{port}/v1/chat/completions",headers=headers,
                                        json=item["payload"]) as r:
                    tokens=[]
                    done=finish=False
                    ttft=None
                    units=None
                    async for line in r.content:
                        if not line.startswith(b"data:"):
                            continue
                        data=line[5:].strip()
                        if data==b"[DONE]":
                            done=True
                            continue
                        parsed=json.loads(data)
                        units=(parsed.get("usage") or {}).get("completion_tokens",units)
                        for c in parsed.get("choices",[]):
                            finish=finish or c.get("finish_reason") is not None
                            body=(c.get("delta") or {}).get("content")
                            if isinstance(body,str) and body:
                                if ttft is None:
                                    ttft=(time.perf_counter()-started)*1000
                                tokens.append(body)
                    correct=hashlib.sha256("".join(tokens).encode()).hexdigest()==expected[sid]["rendered_output_sha256"]
                    return dict(session_id=sid,sequence=labels[sid]["sequence"],cohort=labels[sid]["cohort"],
                                ttft_ms=ttft,request_id=r.headers.get("X-Request-Id"),
                                cache=r.headers.get("X-Cache-Status"),layer=r.headers.get("X-Cache-Layer"),
                                correct=correct,status=r.status,
                                success=r.status==200 and done and finish and units==128 and ttft is not None,
                                start_ms=(started-launch)*1000,finished_ms=(time.perf_counter()-launch)*1000)
            finally:
                active-=1
        rows=await asyncio.gather(*(request(item) for item in inputs))
    return rows, peak

def run_arm(arm):
    instance=runner.Arm(arm)
    instance.env.update(settings["gateway_env"])
    try:
        direct=arm["name"]=="direct"
        if not direct:
            instance.dependencies()
            native_slots=runner.request(19482,"/slots")["body"]
            assert len(native_slots)==256
        for i,port in enumerate(runner.PORTS[:4]):
            args=[root/"bin/mock-backend.exe","-addr",f"127.0.0.1:{port}","-node-id",f"mock-{i+1}",
                  "-model-name",runner.MODEL,"-base-latency-ms","120","-tpot-ms","8",
                  "-tokens-min","128","-tokens-max","128","-queue-threshold","0","-queue-slope-ms","40",
                  "-max-queue-delay-ms","1500","-max-inflight","200","-prefix-cache-capacity","0",
                  "-rng-seed",str(20261114+i),"-deterministic-request-seed",
                  "-answer-fixture",paths["answers"],"-answer-fixture-miss","reject"]
            proc=instance.start(f"mock-{i+1}",args)
            instance.ready(port,"/health",proc)
        name=arm["name"]
        ready=None
        if not direct:
            gateway=instance.start("gateway",[root/"bin/gateway.exe","-config",root/f"configs/{name}.json",
                                              "-routing","dynamic","-semantic-shutdown-drain","8s"])
            instance.ready(19490,"/readyz",gateway)
        instance.warm(19490)
        if not direct:
            ready=ready_index(4)
        time.sleep(18)
        nodes_before=[runner.request(p,"/admin/status")["body"] for p in runner.PORTS[:4]]
        warm=None
        if name=="seeded-gpu-warm":
            warm=asyncio.run(warm_reranker())
            assert warm["correct"]==warm["requests"]
        rows,peak=asyncio.run(burst(direct))
        assert len(rows)==128 and peak==128
        assert all(r["success"] and r["correct"] for r in rows)
        observed={}
        if not direct:
            for line in (instance.folder/"gateway.log").open(encoding="utf-8"):
                if line.startswith("{"):
                    record=json.loads(line)
                    if record.get("msg")=="request":
                        observed[record["request_id"]]=record
            assert all(r["request_id"] in observed for r in rows)
        uses={"embedding":[],"vector":[],"rerank":[]}
        reasons={}
        for row in rows:
            x=observed.get(row["request_id"],{})
            reason=x.get("semantic_reason") or ""
            reasons[reason]=reasons.get(reason,0)+1
            row["semantic_reason"]=reason
            trace=x.get("semantic_observation") or {}
            for dep,vals in uses.items():
                v=(trace.get(dep) or {}).get("caller_ns")
                if v is not None:
                    vals.append(v/1e6)
                row[dep+"_ms"]=None if v is None else v/1e6
        h=[r for r in rows if r["layer"]=="L3"]
        nodes_after=[runner.request(p,"/admin/status")["body"] for p in runner.PORTS[:4]]
        node_counts=[a["completed"]-b["completed"] for b,a in zip(nodes_before,nodes_after)]
        assert all(a["queue_threshold"]==0 for a in nodes_after)
        assert sum(node_counts)==len(rows)-len(h)
        if direct:
            assert node_counts==[32,32,32,32]
            assert all(n.startswith("mock-") for n,_,_ in instance.processes)
        findings=dict(name=name,stage1_preflight=ready["stage1_index"] if ready else None,requests=len(rows),peak=peak,
            origin_completions_per_mock=node_counts,
            burst_completion_ms=max(r["finished_ms"] for r in rows)-min(r["start_ms"] for r in rows),
            mean_ttft_ms=statistics.fmean(r["ttft_ms"] for r in rows),
            fixture_correct=sum(r["correct"] for r in rows),l3_hits=len(h),
            new_reuse=sum(r["cohort"]=="NEW" and r["layer"]=="L3" for r in rows),
            ttft_ms=stats(r["ttft_ms"] for r in rows),hit_ttft_ms=stats(r["ttft_ms"] for r in h),
            dependency_ms={k:stats(v) for k,v in uses.items()},reasons=reasons,
            dispatch_span_ms=max(r["start_ms"] for r in rows)-min(r["start_ms"] for r in rows),warm=warm)
        instance.write("burst-results.json",rows)
        instance.write("summary.json",findings)
        print(json.dumps(findings,ensure_ascii=False),flush=True)
        return findings
    finally:
        for name,proc,_ in reversed(instance.processes):
            instance.stop(name,proc)
        for log in instance.logs:
            log.close()

owner={"pid":os.getpid(),"root":str(root),"started_unix":time.time()}
with driver.LEASE.open("x",encoding="utf-8") as lease:
    json.dump(owner,lease)
try:
    assert runner.free_ports()==runner.PORTS
    results=[run_arm(profile) for profile in modes]
    driver.save("results.json",dict((r["name"],r) for r in results))
finally:
    if driver.LEASE.exists() and driver.read(driver.LEASE)==owner:
        driver.LEASE.unlink()
    driver.save("closed.json",dict(ports_free=runner.free_ports(),lease_released=not driver.LEASE.exists()))
