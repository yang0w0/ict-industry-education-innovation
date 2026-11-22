
import asyncio
import hashlib
import json
import os
import shutil
import statistics
import sys
import time
from pathlib import Path

import aiohttp

sys.dont_write_bytecode = True
root=Path(__file__).resolve().parent
previous, reference, native = map(Path, sys.argv[1:4])
reuse_direct = sys.argv[4:] == ["--reuse-direct"]
assert len(sys.argv) == 4 or reuse_direct
sys.path.insert(0,str(reference))
import run as driver

driver.R=root
m = driver.read(previous / "manifest.json")
settings = driver.read(native / "selected-profile.json")
serial_config = driver.read(Path(settings["gateway_config"]))
assert serial_config["cache"]["l3"]["complete_lookup"]
assert not serial_config["cache"]["l3"]["overlap_upstream"]
runner_path = root / "effective-runner.py"
if not reuse_direct:
    for dirname in ("configs", "runs", "temp", "mmap"):
        (root / dirname).mkdir()
    shutil.copyfile(previous / "bin/mock-backend.exe", root / "bin/mock-backend.exe")
    shutil.copyfile(previous / "effective-runner.py", runner_path)
assert driver.sha(root / "bin/mock-backend.exe") == m["mock_sha256"]
assert driver.sha(runner_path) == m["runner_sha256"]
for key, path in m["paths"].items():
    assert driver.sha(path) == m["fixture_sha256"][key]
gateway_binary = root / "bin/overlap-gateway.exe"
driver.save("reranker-runtime.json", settings["reranker"])
modes = []
for name in ("direct", "serial", "overlap"):
    direct = name == "direct"
    template = "direct" if direct else "seeded-gpu-warm"
    arm = dict(next(a for a in m["arms"] if a["name"] == template),
               name=name, title=name, gateway_binary=None if direct else str(gateway_binary))
    modes.append(arm)
    if not direct:
        config = driver.read(Path(settings["gateway_config"]))
        config["cache"]["l3"]["overlap_upstream"] = name == "overlap"
        if reuse_direct:
            assert driver.read(root / f"configs/{name}.json") == config
        else:
            driver.save(f"configs/{name}.json", config)
m.update(arms=modes, gateway_sha256=driver.sha(gateway_binary),
         parent_gateway_sha256=settings["gateway_sha256"],
         gateway_overlay_sha256=driver.sha(root / "overlay.json"),
         runner_sha256=driver.sha(runner_path),
         paired_previous=str(previous / "comparison.json"),
         config_sha256={arm["name"]: driver.sha(root / f'configs/{arm["name"]}.json')
                        for arm in modes if arm["name"] != "direct"})
if reuse_direct:
    assert m == driver.read(root / "manifest.json")
else:
    driver.save("manifest.json", m)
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
    assert truth.key(item["payload"]) == expected[item["session_id"]]["request_sha256"]
assert sum(label["cohort"] == "REPEAT" for label in labels.values()) == 64
assert sum(label["cohort"] == "NEW" for label in labels.values()) == 64
previous_rows = driver.read(previous / "runs/direct/burst-results.json")
assert [x["session_id"] for x in inputs] == [x["session_id"] for x in previous_rows]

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

def origin_stages(folder):
    stages = {}
    for node in range(1, 5):
        with (folder / f"mock-{node}.log").open(encoding="utf-8") as log:
            for line in log:
                if '"event":"mock_request_stages"' not in line:
                    continue
                stage = json.loads(line[line.index("{"):])
                key = stage.get("answer_fixture_request_sha256")
                if key:
                    stages.setdefault(key, []).append(stage)
    return stages


def gateway_rows(folder, request_ids):
    deadline = time.monotonic() + 4
    while True:
        observed = {}
        with (folder / "gateway.log").open(encoding="utf-8") as log:
            for line in log:
                if not line.startswith("{") or not line.endswith("\n"):
                    continue
                event = json.loads(line)
                if event.get("msg") == "request":
                    observed[event["request_id"]] = event
        if request_ids.issubset(observed) or time.monotonic() >= deadline:
            return observed
        time.sleep(.05)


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
            gateway=instance.start("gateway",[gateway_binary,"-config",root/f"configs/{name}.json",
                                              "-routing","dynamic","-semantic-shutdown-drain","8s"])
            instance.ready(19490,"/readyz",gateway)
        instance.warm(19490)
        if not direct:
            ready=ready_index(4)
        time.sleep(18)
        nodes_before=[runner.request(p,"/admin/status")["body"] for p in runner.PORTS[:4]]
        warm=None
        if not direct:
            warm=asyncio.run(warm_reranker())
            assert warm["correct"]==warm["requests"]
        rows,peak=asyncio.run(burst(direct))
        assert len(rows)==128 and peak==128
        instance.write("burst-results.json", rows)
        observed = {} if direct else gateway_rows(instance.folder, {row["request_id"] for row in rows})
        if not direct:
            assert all(row["request_id"] in observed for row in rows)
        deadline = time.monotonic() + 4
        while True:
            nodes_after = [runner.request(p, "/admin/status")["body"] for p in runner.PORTS[:4]]
            if not any(node["inflight"] for node in nodes_after) or time.monotonic() >= deadline:
                break
            time.sleep(.05)
        stages = origin_stages(instance.folder)
        uses={"embedding":[],"vector":[],"rerank":[]}
        reasons={}
        for row in rows:
            x=observed.get(row["request_id"],{})
            reason=x.get("semantic_reason") or ""
            reasons[reason]=reasons.get(reason,0)+1
            row["semantic_reason"]=reason
            trace=x.get("semantic_observation") or {}
            request_sha = expected[row["session_id"]]["request_sha256"]
            row["request_sha256"] = request_sha
            events = stages.get(request_sha, [])
            row["mock"] = [
                {key: event.get(key) for key in ("request_id", "backend_id", "status",
                 "queue_wall_ms", "first_content_elapsed_ms", "output_work_units")}
                for event in events
            ]
            row["lookup_started_ns"] = x.get("semantic_overlap_lookup_start_elapsed_ns")
            row["lookup_done_ns"] = x.get("semantic_overlap_lookup_done_elapsed_ns")
            row["origin_started_ns"] = x.get("semantic_overlap_do_start_elapsed_ns")
            row["origin_headers_ns"] = x.get("semantic_overlap_do_return_elapsed_ns")
            row["origin_do_calls"] = x.get("semantic_overlap_do_calls", 0)
            row["origin_canceled_ns"] = x.get("semantic_overlap_cancel_requested_elapsed_ns")
            row["lookup_abandoned"] = x.get("request_execution_lookup_abandoned")
            row["selected"] = x.get("request_execution_selected_outcome")
            row["overlap_enabled"] = x.get("request_execution_staged_overlap", False)
            row["lookup_complete"] = x.get("semantic_decision_complete")
            row["semantic_wall_ms"] = (x.get("phase_segments") or {}).get("cache_semantic_ms")
            for dep,vals in uses.items():
                v=(trace.get(dep) or {}).get("caller_ns")
                if v is not None:
                    vals.append(v/1e6)
                row[dep+"_ms"]=None if v is None else v/1e6
        h=[r for r in rows if r["layer"]=="L3"]
        node_counts = [a["completed"] - b["completed"] for b, a in zip(nodes_before, nodes_after)]
        assert all(node["queue_threshold"] == 0 for node in nodes_after)
        if direct:
            assert all(n.startswith("mock-") for n, _, _ in instance.processes)
        successful = [row for row in rows if row["success"]]
        valid_ttft = [row["ttft_ms"] for row in successful]
        hit_ttft = [row["ttft_ms"] for row in h if row["success"]]
        miss = [row for row in successful if row["layer"] != "L3"]
        mock_statuses = {}
        for row in rows:
            for event in row["mock"]:
                status = event["status"]
                mock_statuses[status] = mock_statuses.get(status, 0) + 1
        findings=dict(name=name,stage1_preflight=ready["stage1_index"] if ready else None,requests=len(rows),peak=peak,
            origin_completions_per_mock=node_counts,
            mock_stage_statuses=mock_statuses,
            successes=len(successful),
            correct_l3_hits=sum(row["correct"] and row["success"] for row in h),
            hit_origins_attempted=sum(row["origin_do_calls"] > 0 for row in h),
            hit_origins_cancel_requested=sum(row["origin_canceled_ns"] is not None and row["origin_do_calls"] > 0 for row in h),
            hit_mock_stage_statuses={status: sum(event["status"] == status for row in h for event in row["mock"])
                                     for status in mock_statuses},
            miss_origins_reused=sum(row["origin_do_calls"] == 1 and row["selected"] == "upstream"
                                    and row["success"] for row in miss),
            parallel_lookups=sum(row["overlap_enabled"] for row in rows),
            early_origin_count=sum(row["origin_started_ns"] is not None and row["lookup_done_ns"] is not None
                                   and row["origin_started_ns"] < row["lookup_done_ns"] for row in rows),
            abandoned_lookups=sum(row["lookup_abandoned"] is True for row in rows),
            mock_stage_zero_queue=all(event["queue_wall_ms"] == 0 for row in rows for event in row["mock"]),
            duplicate_do_calls=sum(row["origin_do_calls"] > 1 for row in rows),
            burst_completion_ms=max(r["finished_ms"] for r in rows)-min(r["start_ms"] for r in rows),
            mean_ttft_ms=statistics.fmean(valid_ttft) if valid_ttft else None,
            fixture_correct=sum(r["correct"] for r in rows),l3_hits=len(h),
            new_reuse=sum(r["cohort"]=="NEW" and r["layer"]=="L3" for r in rows),
            ttft_ms=stats(valid_ttft),hit_ttft_ms=stats(hit_ttft),
            miss_ttft_ms=stats(row["ttft_ms"] for row in miss),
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
    if reuse_direct:
        direct = driver.read(root / "runs/direct/summary.json")
        assert direct["requests"] == direct["successes"] == direct["fixture_correct"] == 128
        assert direct["origin_completions_per_mock"] == [32, 32, 32, 32]
        failed_serial = root / "runs/serial"
        if failed_serial.exists():
            archive = root / "runs/serial-analysis-interrupted"
            assert not archive.exists()
            failed_serial.rename(archive)
        results = [direct, *(run_arm(profile) for profile in modes if profile["name"] != "direct")]
    else:
        results = [run_arm(profile) for profile in modes]
    summaries = {result["name"]: result for result in results}
    measured = {name: driver.read(root / "runs" / name / "burst-results.json") for name in summaries}
    indexes = {name: {row["request_sha256"]: row for row in rows} for name, rows in measured.items()}
    assert all(len(index) == 128 for index in indexes.values())
    assert all(set(index) == set(indexes["direct"]) for index in indexes.values())
    hits = {name: {row["request_sha256"] for row in rows if row["layer"] == "L3"}
            for name, rows in measured.items()}
    direct_p99 = summaries["direct"]["ttft_ms"]["p99"]
    serial_p99 = summaries["serial"]["ttft_ms"]["p99"]
    overlap_p99 = summaries["overlap"]["ttft_ms"]["p99"]
    comparison = {
        "method": "One fresh opening burst per arm using the same 128 payload hashes and four zero-queue Mock instances. The gateway arms use the same binary and only differ in overlap_upstream.",
        "arms": summaries,
        "overlap_vs_direct_p99_ms": overlap_p99 - direct_p99,
        "overlap_vs_direct_p99_percent": (overlap_p99 / direct_p99 - 1) * 100,
        "overlap_vs_serial_p99_ms": overlap_p99 - serial_p99,
        "overlap_vs_serial_p99_percent": (overlap_p99 / serial_p99 - 1) * 100,
        "l3_hits_gained": sorted(hits["overlap"] - hits["serial"]),
        "l3_hits_lost": sorted(hits["serial"] - hits["overlap"]),
        "prior_gw_p99_ms": driver.read(previous / "comparison.json")["gateway_with_gpu_prewarm"]["ttft_ms"]["p99"],
        "tail": {
            name: [
                {**row, "same_request_direct_ttft_ms": indexes["direct"][row["request_sha256"]]["ttft_ms"],
                 "same_request_serial_ttft_ms": indexes["serial"][row["request_sha256"]]["ttft_ms"]}
                for row in sorted((row for row in rows if row["success"]),
                                  key=lambda row: row["ttft_ms"], reverse=True)[:8]
            ]
            for name, rows in measured.items() if name != "direct"
        },
    }
    driver.save("comparison.json", comparison)
finally:
    if driver.LEASE.exists() and driver.read(driver.LEASE)==owner:
        driver.LEASE.unlink()
    driver.save("closed.json",dict(ports_free=runner.free_ports(),lease_released=not driver.LEASE.exists()))
