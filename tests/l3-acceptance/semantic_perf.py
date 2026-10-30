"""Frozen 50/50 semantic workload and whole-solution A/C experiment (no Go changes)."""
from __future__ import annotations
import argparse, collections, csv, hashlib, itertools, json, os, pathlib, random, shutil, signal, subprocess, sys, threading, time
import requests, yaml
import l3harness as H
from client_control import BudgetAbort, ControlledClient, ControlledRunError, stop_owned_services

TAIL = H.REPO_ROOT / "tests/tail-opt"
sys.path.insert(0, str(TAIL))
import reproduce as B
import run_baseline_ledger as F
import run_attribution as AC
import runtime_evidence as E
import analyze_baseline_ledger as L

SEED = 20261030

def require_storage_clearance():
    raise RuntimeError("performance replay disabled: storage budget remains unresolved; stop-dispatch control is implemented")

def save(path, obj):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, ensure_ascii=False, indent=2), encoding="utf-8")

def dataset():
    curated = json.loads((pathlib.Path(__file__).parent/"cases/eval-frozen-20261030.json").read_text(encoding="utf-8"))
    starts = ["请问，", "想请教一下，", "我想了解，", "麻烦解答一下，", "能帮忙说明一下，"]
    middles = ["关于这个问题：", "我有这个疑问：", "具体想问的是：", "问题如下：", "我关心的是："]
    thanks = ["谢谢。", "感谢解答。", "谢谢你的帮助。", "感谢说明。", "多谢。"]
    ends = ["这就是我的问题。", "以上是我的疑问。", "期待你的回答。", "希望能得到解答。", "方便时请回答。"]
    rows = []
    for positive in curated["positives"]:
        for a, b, c, d in itertools.product(starts, middles, thanks, ends):
            rows.append(dict(kind="semantic_rewrite", prompt=a+b+positive["question"]+c+d,
                intent_id=positive["seed_ref"], label="reuse_allowed", base_variant=positive["id"]))
    for i in range(5000):
        rows.append(dict(kind="novel", prompt=f"请计算整数 {100000+i} 加上 {200000+2*i} 的结果。",
            intent_id=f"arithmetic-{i}", label="reuse_forbidden", expected_integer=300000+3*i))
    random.Random(SEED).shuffle(rows)
    for i, row in enumerate(rows, 1):
        row.update(i=i, at_ms=int((i-1)*1000/80), max_tokens=512, stream=True, warmup=False)
        row.update(expected_l3_hit=row["kind"]=="semantic_rewrite",expected_answer_id="ans-"+row["intent_id"],
            rewrite_kind="rewrite_light" if row["kind"]=="semantic_rewrite" else "distinct")
    return curated["seeds"], rows

def compact(raw, counts):
    counts["input_bytes"] += len(raw)
    counts["input_lines"] += 1
    if not raw.endswith(b"\n"):
        counts["partial_lines"] += 1
    text = raw.decode("utf-8", "replace")
    try:
        r = json.loads(text[text.index("{"):])
    except (ValueError, TypeError):
        counts["output_lines"] += 1
        if text.lstrip().startswith("{"): counts["invalid_json_lines"] += 1
        return json.dumps({"non_json_bytes": len(raw)})+"\n"
    if r.get("msg") == "request":
        counts["request_rows"] += 1
        keys = ("msg", "request_id", "trace_index", "status", "backend_id", "cache_status", "cache_layer",
                "cache_outcome", "ttft_ms", "first_visible_ttft_ms", "duration_ms", "semantic_reason",
                "semantic_query_ms", "semantic_query_observed", "cache_stored", "phase_segments", "ts")
        small = {k:r[k] for k in keys if k in r}
        if r.get("l3_diagnostic"):
            allowed = ("stage", "status", "outcome", "reason", "elapsed_ms", "dimension", "profile_id",
                "candidate_count", "returned_count", "l3_executed", "mode", "knowledge_revision",
                "model_revision", "score_threshold", "margin_threshold", "query_budget_ms", "verdict",
                "top1_id", "top1_semantic", "top1_rerank", "margin", "accepted", "target_mismatch")
            stages=[]
            for s in r["l3_diagnostic"].get("stages", []):
                item={k:s[k] for k in allowed if k in s}
                if "candidates" in s:
                    item["candidate_ids"]=[c.get("id") for c in s["candidates"]]
                    item["candidate_count"]=len(s["candidates"])
                    if s.get("stage")=="qdrant":
                        item["scope_checks"]=[{k:v.get("match") for k,v in c.get("scope",{}).items()}for c in s["candidates"]]
                if "filter" in s:item["filter"]=s["filter"]
                stages.append(item)
            small["l3_diagnostic"] = dict(stages=stages)
    elif r.get("event") == "mock_request_stages":
        small = {k:r[k] for k in ("event", "request_id", "backend_id", "status", "decode_wall_ms",
            "output_work_units", "first_content_elapsed_ms", "queue_end_elapsed_ms", "prefill_end_elapsed_ms") if k in r}
    else:
        small = {k:r[k] for k in ("msg", "level", "event", "status") if k in r}
    counts["output_lines"] += 1
    return json.dumps(small, ensure_ascii=False, separators=(",", ":"))+"\n"

class Sink(E.CompactProcess):
    def _drain(self):
        start = time.thread_time()
        try:
            with self.path.open("w", encoding="utf-8") as out:
                for raw in iter(self.proc.stdout.readline, b""):
                    out.write(compact(raw, self.counts)); out.flush()
                    self.cpu_seconds = time.thread_time()-start
        except Exception as exc:
            self.error = str(exc)
        finally:
            self.cpu_seconds = time.thread_time()-start
            self.proc.stdout.close()

def points(url, collection, vector=False):
    output, offset = [], None
    while True:
        body = dict(limit=256, with_payload=True, with_vector=vector)
        if offset is not None: body["offset"] = offset
        response = requests.post(f"{url}/collections/{collection}/points/scroll", json=body, timeout=30)
        response.raise_for_status(); data = response.json()["result"]
        output.extend(data["points"]); offset = data.get("next_page_offset")
        if offset is None: return output

def checkpoint(root, stage):
    size=E.directory_bytes(root)
    if size>480*1048576:
        save(root/"budget-abort.json",dict(stage=stage,observed_logical_bytes=size,limit_bytes=512*1048576,
            guard_bytes=480*1048576,note="logical file sizes; allocated disk bytes not directly measured"))
        raise RuntimeError("temporary storage budget guard; arm invalid and remaining experiment stopped")
    return size

def run_load(binary, url, targets, trace, folder, label, model, key, measured=True,
             *, controlled=False, abort=None, concurrency=4096, drain_seconds=30.0, control_options=None):
    if not controlled:require_storage_clearance()
    cmd = [str(binary), "-model", model, "-key", key, "-trace", str(trace), "-concurrency", str(concurrency),
        "-request-timeout", "30s", "-connection-warm", "0", "-dial-concurrency", "128",
        "-trace-timeout", "400s", "-drain", f"{drain_seconds}s", "-out-dir", str(folder), "-csv", str(folder/"requests.csv"), "-label", label,
        "-control-stdin", "-live-jsonl", "samples.jsonl", "-diagnostic-events", "diagnostics.jsonl"]
    cmd += ["-direct-targets", ",".join(targets)] if targets else ["-url", url]
    client=ControlledClient(cmd,folder,trace,env=dict(GOMAXPROCS="1"),drain_seconds=drain_seconds,**(control_options or {}))
    result=client.wait(abort)
    if result["outcome"]!="completed":raise ControlledRunError(result)
    with (folder/"requests.csv").open(encoding="utf-8-sig", newline="") as handle:
        return list(csv.DictReader(handle))

def config_for(folder, gp, ports, stack, collection):
    cfg, calibrations = AC.derive_delivery_config(H.REPO_ROOT/"config/final.example.yaml", gp, ports)
    H.build_gateway_config(folder/"l3-source.yaml", ports=stack.ports, collection=collection,
        threshold=.55, margin=.05, knowledge_revision=collection)
    tested = yaml.safe_load((folder/"l3-source.yaml").read_text(encoding="utf-8"))
    cfg["cache"]["l3"] = tested["cache"]["l3"]
    cfg["auth"] = tested["auth"]
    cfg["models"][0].update(name=H.MODEL_NAME, cache_revision=H.MODEL_REVISION)
    cfg.setdefault("metrics", {})["latency_phases"] = dict(enabled=True, capacity=8192, slow_fraction=.01)
    cfg.setdefault("logging", {})["access_log"] = True
    # Environment placeholders keep runtime credentials out of persisted configs.
    raw = json.dumps(cfg).replace(H.API_KEY, "${PERF_BUSINESS_KEY}").replace("sk-l3-accept-admin", "${PERF_ADMIN_KEY}")
    raw = raw.replace(AC.ADMIN_KEY, "${PERF_ADMIN_KEY}")
    (folder/"gateway.json").write_text(raw, encoding="utf-8")
    return cfg, calibrations

def classify(folder, rows, labels, arm, collection_points):
    logs = {}
    if (folder/"gateway.log").exists():
        for line in (folder/"gateway.log").open(encoding="utf-8"):
            r=json.loads(line)
            if r.get("request_id") and r.get("msg")=="request": logs[r["request_id"]]=r
    profiles = {str(p["id"]): p.get("payload", {}) for p in collection_points}
    mock_ids=set()
    for path in folder.glob("mock-*.log"):
        for line in path.open(encoding="utf-8"):
            r=json.loads(line)
            if r.get("event")=="mock_request_stages": mock_ids.add(r.get("request_id"))
    expected = {r["prompt"]:r for r in labels}
    ds=json.loads((folder.parent/"dataset.json").read_text(encoding="utf-8"))
    question_family = {r["question"]:r["id"] for r in ds["seeds"]}
    question_family.update({r["prompt"]:r["intent_id"] for r in labels if r["kind"]=="semantic_rewrite"})
    outcomes, wrong, unknown, generations, client_generations = collections.Counter(), [], [], [], []
    timings=collections.defaultdict(list); reasons=collections.Counter(); same_novel={}
    for row in rows:
        lab=labels[int(row["trace_index"])-1]; log=logs.get(row["request_id"], {})
        l3=row.get("cache_layer")=="L3" and row.get("cache_status")=="HIT"
        exact=row.get("cache_layer") in ("L1","L2") and row.get("cache_status")=="HIT"
        merged="merge" in (row.get("cache_outcome", "")+row.get("cache_status", "")).lower()
        kind="l3" if l3 else "exact" if exact else "merged" if merged else "generation"
        outcomes[kind]+=1;outcomes[lab["kind"]+"/"+kind]+=1
        ttft=L.client_ttft(row)
        if ttft is not None: timings["all_ttft"].append(ttft);timings[lab["kind"]+"_ttft"].append(ttft);timings[kind+"_ttft"].append(ttft)
        if row.get("first_response_byte_elapsed_ns"):timings["first_byte"].append(int(row["first_response_byte_elapsed_ns"])/1e6)
        reasons[log.get("semantic_reason", "unobserved")]+=1
        if arm=="C" and lab["kind"]=="novel" and kind!="generation":wrong.append(dict(trace_index=row["trace_index"],reason="novel request reused"))
        if l3:
            stages=H.trace_stages(log);final=next((s for s in stages if s.get("stage")=="final"), {})
            profile=profiles.get(str(final.get("profile_id")), {})
            source=profile.get("question", "")
            if not source:unknown.append(row["trace_index"])
            elif question_family.get(source)!=lab["intent_id"]:wrong.append(dict(trace_index=row["trace_index"],reason="wrong answer family"))
            completed={s.get("stage") for s in stages if s.get("status")=="completed"}
            if not {"embedding","qdrant","rerank"}<=completed:unknown.append(row["trace_index"])
            if row.get("backend_id") or row.get("request_id") in mock_ids: unknown.append(row["trace_index"])
        if kind=="generation" and row.get("mock_decode_valid_ms_per_work_unit") not in (None, ""):
            value=float(row["mock_decode_valid_ms_per_work_unit"]);generations.append(value)
            client=row.get("client_tpot_valid_ms")
            if client not in (None,""):
                client_generations.append(float(client))
                if lab["kind"]=="novel":same_novel[row["trace_index"]]=dict(client_ms=float(client),mock_ms=value)
    q=lambda v:dict(n=len(v),p50=L.percentile(v,.5),p95=L.percentile(v,.95),p99=L.percentile(v,.99))
    result=dict(outcomes=dict(outcomes), timings={k:q(v) for k,v in timings.items()},
        generation_tpot=q(client_generations),generation_mock_decode=q(generations), paired_novel_tpot=same_novel,
        wrong_reuse=wrong, missing_hit_evidence=sorted(set(unknown)),semantic_reasons=dict(reasons),
        log_pairing=dict(gateway=sum(r.get("request_id") in logs for r in rows),
            mock=sum(r.get("request_id") in mock_ids for r in rows),
            note="direct Mock may omit response request ID; no fabricated join"),
        dispatch_lag_ms=q([float(r["dispatch_lag_ms"]) for r in rows if r.get("dispatch_lag_ms")]),
        backend_distribution=dict(collections.Counter(r.get("backend_id", "") for r in rows)))
    save(folder/"analysis.json",result);return result

def arm_run(root, name, trace, labels, seeds_path, stack, bins, number):
    require_storage_clearance()
    frozen=json.loads((root/"protocol.json").read_text(encoding="utf-8"))["scripts"]
    if any(B.sha256(H.REPO_ROOT/p)!=sha for p,sha in frozen.items()):raise RuntimeError("script version drift before arm")
    folder=root/name;folder.mkdir();(folder/"warm").mkdir();(folder/"measured").mkdir()
    ports=[]
    while len(ports)<5:
        p=B.free_port()
        if p not in ports:ports.append(p)
    gp,ports=ports[0],ports[1:];arm=name.split("-")[0];collection="sp30_"+name.replace("-","_")
    sinks=[];stop=threading.Event();sampler=None;budget_abort=BudgetAbort()
    env={**os.environ,"GOMAXPROCS":"1","MAAS_GATEWAY_ENABLE_L3_DIAGNOSTICS":"1",
        "PERF_BUSINESS_KEY":H.API_KEY,"PERF_ADMIN_KEY":"perf-isolated-admin"}
    def spawn(cmd, label):
        sink=Sink(cmd,folder/(label+".log"),env,H.REPO_ROOT,label);sinks.append(sink);return sink.proc
    try:
        save(folder/"tcp-before.json",E.read_command(["netstat","-an","-p","tcp"]))
        for index,port in enumerate(ports):
            proc=spawn(F.mock_cmd(bins["mock"],port,index),f"mock-{index+1}")
            B.wait_http(f"http://127.0.0.1:{port}/health",proc,30)
        url=f"http://127.0.0.1:{gp}";targets=[f"http://127.0.0.1:{p}"for p in ports]
        if arm=="C":
            H.qdrant_ensure_collection(stack.qdrant_url,collection)
            checkpoint(root,"after_collection_before_warm")
            cfg,cal=config_for(folder,gp,ports,stack,collection)
            save(folder/"config-calibrations.json",cal)
            proc=spawn([str(bins["gateway"]),"-config",str(folder/"gateway.json")],"gateway")
            B.wait_http(url+"/readyz",proc,90)
        warm=run_load(bins["loadgen"],url,targets if arm=="A" else [],seeds_path,folder/"warm","warm",H.MODEL_NAME,H.API_KEY,controlled=True)
        if any(r["status_code"]!="200" or r["response_complete"]!="true"for r in warm):raise RuntimeError("seed generation incomplete")
        if arm=="C":
            seed_questions={r["prompt"]for r in map(json.loads,seeds_path.read_text(encoding="utf-8").splitlines())}
            deadline=time.monotonic()+60
            while True:
                pts=points(stack.qdrant_url,collection,True)
                visible={p.get("payload",{}).get("question")for p in pts}
                if seed_questions<=visible and all(len(p.get("vector",[]))==512 for p in pts):break
                if time.monotonic()>deadline:raise RuntimeError("seed vectors/fences not visible before measurement")
                time.sleep(.5)
            save(folder/"seed-readiness.json",dict(count=len(pts),questions=sorted(visible),dimension=512,
                points=[dict(id=p["id"],payload={k:v for k,v in p.get("payload",{}).items()if k!="value"})for p in pts]))
            required={"tenant_scope","model_scope","revision_scope","prompt_scope","constraint_scope","extra_scope","knowledge_scope"}
            if any(not all(p.get("payload",{}).get(k) for k in required) for p in pts):
                raise RuntimeError("seed isolation fences missing")
        checkpoint(root,"after_warm_before_measurement")
        save(folder/"commands.json",dict(mock=[F.mock_cmd(bins["mock"],p,i)for i,p in enumerate(ports)],
            gateway=[str(bins["gateway"]),"-config",str(folder/"gateway.json")] if arm=="C" else None,
            loadgen=dict(concurrency=4096,dial_concurrency=128,connection_warm=0,request_timeout="30s",trace_timeout="400s",drain="30s",trace_sha256=B.sha256(trace)),
            environment=dict(GOMAXPROCS="1",MAAS_GATEWAY_ENABLE_L3_DIAGNOSTICS="1")))
        def sample():
            with (folder/"resources.jsonl").open("w",encoding="utf-8") as out:
                while not stop.is_set():
                    pids=[os.getpid()]+[s.proc.pid for s in sinks]+[p.pid for _,p in stack.group._procs]
                    cmd="Get-Process -Id "+",".join(map(str,pids))+" -ErrorAction SilentlyContinue|Select-Object Id,ProcessName,CPU,WorkingSet64|ConvertTo-Json -Compress"
                    resource=E.read_command(["pwsh","-NoProfile","-Command",cmd])
                    out.write(json.dumps(dict(t=time.time(),processes=resource,bytes=E.directory_bytes(root)),separators=(",",":"))+"\n");out.flush()
                    try:checkpoint(root,"during_measurement")
                    except RuntimeError:
                        budget_abort.request("storage_budget",json.loads((root/"budget-abort.json").read_text(encoding="utf-8")))
                        break
                    stop.wait(5)
        sampler=threading.Thread(target=sample,daemon=True);sampler.start()
        rows=run_load(bins["loadgen"],url,targets if arm=="A" else [],trace,folder/"measured","measured",H.MODEL_NAME,H.API_KEY,controlled=True,abort=budget_abort)
        stop.set();sampler.join(10)
        snapshots=[]
        if arm=="C":
            time.sleep(2);snapshots=points(stack.qdrant_url,collection)
            try:stats=H.requests.get(url+"/debug/cache",headers={"Authorization":"Bearer "+H.API_KEY},timeout=10).json()
            except requests.RequestException as exc:stats=dict(unavailable=type(exc).__name__)
            save(folder/"semantic-stats.json",stats)
        stop_arm_services(sinks,folder)
        save(folder/"sink-audit.json",{s.path.name:s.finish()for s in sinks})
        audit=E.request_audit(folder/"measured/requests.csv",list(range(1,len(labels)+1)),require_manifest=True,
                              require_response_ids=(arm=="C"))
        save(folder/"request-audit.json",audit)
        save(folder/"tcp-after.json",E.read_command(["netstat","-an","-p","tcp"]))
        result=classify(folder,rows,labels,arm,snapshots)
        result.update(audit=audit,namespace=collection,profile_points_end=len(snapshots))
        save(folder/"result.json",result)
        if (root/"budget-abort.json").exists():raise RuntimeError("budget aborted arm; performance result invalid")
        if not audit["auditable"]:raise RuntimeError("identity/response audit failed")
        if result["wrong_reuse"]:raise RuntimeError("confirmed wrong reuse; performance acceptance stopped")
        if result["missing_hit_evidence"]:raise RuntimeError("L3 hit lacks complete evidence")
        if any(B.sha256(H.REPO_ROOT/p)!=sha for p,sha in frozen.items()):raise RuntimeError("script version drift after arm")
        if E.directory_bytes(root)>128*1048576:raise RuntimeError("retained text budget exceeded")
        return result
    finally:
        stop.set()
        if sampler:sampler.join(10)
        stop_arm_services(sinks,folder)
        save(folder/"sink-audit.json",{s.path.name:s.finish()for s in sinks})
        if arm=="C":
            requests.delete(f"{stack.qdrant_url}/collections/{collection}",timeout=30)

def stop_arm_services(sinks,folder):
    # run_load returns/raises only after client exit, bounded drain, and collection.
    reports=[folder/p/"runner-result.json" for p in ("measured","warm")]
    found=next((p for p in reports if p.exists()),None)
    result=json.loads(found.read_text(encoding="utf-8")) if found else dict(client_finished=True,control_accepted=False)
    def halt(proc):
        if proc.poll() is None:
            try:proc.send_signal(signal.CTRL_BREAK_EVENT);proc.wait(15)
            except (OSError,ValueError,subprocess.TimeoutExpired):B.stop(proc);proc.wait(10)
    services=[(s.path.stem,lambda proc=s.proc:halt(proc))for s in reversed(sinks)if s.proc.poll() is None]
    stop_owned_services(services,folder,result)

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--out",type=pathlib.Path,required=True)
    parser.add_argument("--loadgen",type=pathlib.Path,required=True)
    args=parser.parse_args();root=args.out.resolve()
    if not any(getattr(args,mode,False) for mode in ("audit_previous","storage_preflight")):require_storage_clearance()
    if root.exists():parser.error("new output directory required")
    root.mkdir()
    free=shutil.disk_usage(root).free
    if free<512*1048576:parser.error("less than 512 MiB free disk")
    seeds,rows=dataset();save(root/"dataset.json",dict(seed=SEED,seeds=seeds,rows=rows,
        semantic_topics=4,base_positive_variants=8,polite_variants_per_base=625,
        label_source="inherited frozen human reuse_allowed labels; deterministic neutral politeness combinations; novel arithmetic answers unique"))
    warm=root/"seed.jsonl"
    warm.write_text("".join(json.dumps(dict(i=i,at_ms=0,prompt=s["question"],max_tokens=512,stream=True,warmup=False),ensure_ascii=False)+"\n"for i,s in enumerate(seeds,1)),encoding="utf-8")
    bins=dict(gateway=H.gateway_binary(),mock=H.mock_binary(),loadgen=args.loadgen.resolve())
    stack=H.L3Stack(root,H.PortMap.from_env())
    stack.ports.check_free()
    protocol=dict(seed=SEED,positive_requests=5000,novel_requests=5000,topics=4,base_variants=8,
        binaries={k:dict(path=str(v),sha256=B.sha256(v))for k,v in bins.items()},
        models={"embedding":B.sha256(H.embedding_model_path()),"reranker":B.sha256(H.reranker_model_path()),"dimension":512},
        scripts={str(p.relative_to(H.REPO_ROOT)):B.sha256(p)for p in sorted(set(pathlib.Path(__file__).parent.glob("*.py"))|set(TAIL.glob("*.py")))},
        dataset_sha256=B.sha256(root/"dataset.json"),git=AC.git_state(),
        l3=dict(threshold=.55,margin=.05,query_budget_ms=1000,max_concurrent_queries=2,mode="enforce",experimental_not_production_safe=True),
        mock_commands=[F.mock_cmd(bins["mock"],0,i)for i in range(4)],
        rps_candidates=[40,20],probe_count_per_arm=500,probe_stop="wrong reuse or zero true L3 hits or majority dependency bypass stops formal",
        formal_order=["A-1","C-1","C-2","A-2","A-3","C-3"],formal_count=10000,
        failure_gate="zero failures and wrong reuse; no silent reruns",resource_note="real semantic components share host, remain resident during A but only C calls them; total active resource costs differ",
        retained_mib=128,temporary_mib=512,initial_free_bytes=free,
        host=E.read_command(["pwsh","-NoProfile","-Command","Get-CimInstance Win32_OperatingSystem|Select-Object Caption,Version,BuildNumber|ConvertTo-Json -Compress"]),
        logical_processors=os.cpu_count(),disk_estimate="60k CSV plus compact request/semantic evidence estimated 110 MiB; raw logs never retained; stop at retained 128 MiB, peak 480 MiB",
        versions={k:E.read_command([str(v),"--version"]) if k!="gateway" and k!="mock" and k!="loadgen" else E.read_command([os.environ.get("MAAS_GATEWAY_GO_BIN","go"),"version","-m",str(v)])for k,v in bins.items()},
        metrics=dict(percentile="nearest_rank",improvement="(A-C)/A",tpot_unit="ms per Mock output work unit",latency_failures="all terminal failures reported alongside observed latencies"))
    freeze_folder=root/"frozen-config";freeze_folder.mkdir()
    frozen_cfg,cal=config_for(freeze_folder,0,[1,2,3,4],stack,"per_arm_independent_namespace")
    protocol["config_sha256"]=B.sha256(freeze_folder/"gateway.json")
    protocol["seed_sha256"]=B.sha256(warm)
    protocol["dependency_binaries"]={name:dict(sha256=B.sha256(path),version=E.read_command([str(path),"--version"]))for name,path in
        [("qdrant",H.dependency_path("L3_ACCEPT_QDRANT_BIN","qdrant")),("llama",H.dependency_path("L3_ACCEPT_LLAMA_SERVER_BIN","llama-server"))]}
    protocol["component_commands"]=dict(embedding="--embedding -c 2048 -np 8 -t 4 -ngl 99 --device CUDA0",reranker="--reranking -c 1024 -np 4 -t 4 -ngl 99 --device CUDA0")
    save(root/"protocol.json",protocol)
    try:
        stack._start_qdrant();stack._start_llama("embedding",stack.ports.embedding,H.embedding_model_path(),["--embedding","-c","2048","-np","8"])
        stack._start_llama("reranker",stack.ports.reranker,H.reranker_model_path(),["--reranking","-c","1024","-np","4"])
        stack._selfcheck();save(root/"components.json",stack.semantic_selfcheck)
        selected=None
        for rate in protocol["rps_candidates"]:
            chosen=[]
            for kind in ("semantic_rewrite","novel"):chosen.extend([r for r in rows if r["kind"]==kind][:250])
            random.Random(SEED).shuffle(chosen)
            probe=[dict(r,i=i,at_ms=int((i-1)*1000/rate))for i,r in enumerate(chosen,1)]
            trace=root/f"probe-{rate}.jsonl";trace.write_text("".join(json.dumps(r,ensure_ascii=False)+"\n"for r in probe),encoding="utf-8")
            results={}
            for arm in ("A","C"):
                print(json.dumps(dict(phase="probe",arm=arm,rps=rate)),flush=True)
                results[arm]=arm_run(root,f"{arm}-probe{rate}",trace,probe,warm,stack,bins,0)
            c=results["C"]
            dependency=sum(v for k,v in c["semantic_reasons"].items()if any(x in k for x in ("timeout","budget","busy","error","breaker")))
            if c["outcomes"].get("l3",0)==0 or dependency>250:raise RuntimeError("probe: zero L3 participation or majority dependency bypass; formal not executed")
            if all(v["audit"]["performance"]["zero_failure_pass"]for v in results.values()):selected=rate;break
        if selected is None:raise RuntimeError("no stable predefined probe tier")
        formal=[dict(r,at_ms=int((r["i"]-1)*1000/selected))for r in rows]
        trace=root/"formal.jsonl";trace.write_text("".join(json.dumps(r,ensure_ascii=False)+"\n"for r in formal),encoding="utf-8")
        save(root/"formal-protocol.json",dict(parent_sha256=B.sha256(root/"protocol.json"),rate=selected,trace_sha256=B.sha256(trace),order=protocol["formal_order"]))
        completed={}
        for name in protocol["formal_order"]:
            print(json.dumps(dict(phase="formal",arm=name,rps=selected)),flush=True)
            completed[name]=arm_run(root,name,trace,formal,warm,stack,bins,int(name[-1]))
            save(root/"results.json",completed)
            if not completed[name]["audit"]["performance"]["zero_failure_pass"]:raise RuntimeError("formal failure gate; remaining rounds stopped")
        save(root/"status.json",dict(state="complete",formal_requests=60000))
    except (Exception,SystemExit) as exc:
        save(root/"status.json",dict(state="stopped",reason=str(exc),formal_executed=(root/"results.json").exists()))
        print(str(exc),flush=True);raise SystemExit(1)
    finally:
        reports=[json.loads(p.read_text(encoding="utf-8"))for p in root.glob("*/*/runner-result.json")]
        stop_owned_services([("semantic-stack",stack.stop)],root,
            dict(client_finished=all(r["client_finished"]for r in reports),control_accepted=bool(reports)and all(r["control_accepted"]for r in reports)))
        H.cleanup_runtime_storage(root)

if __name__=="__main__":main()
