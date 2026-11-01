"""Frozen 50/50 semantic workload and whole-solution A/C experiment (no Go changes)."""
from __future__ import annotations
import argparse, collections, csv, datetime, hashlib, itertools, json, os, pathlib, random, shutil, signal, stat, subprocess, sys, threading, time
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

def require_controlled_client():
    # Keep the historical guard entry point; client control and storage qualify separately.
    require_storage_clearance()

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

def iter_points(url, collection, vector=False, *, on_page=None):
    """Read every scroll page; repeated offsets are evidence failure, not EOF."""
    offset, seen_offsets = None, set()
    while True:
        body = dict(limit=256, with_payload=True, with_vector=vector)
        if offset is not None: body["offset"] = offset
        response = requests.post(f"{url}/collections/{collection}/points/scroll", json=body, timeout=30)
        response.raise_for_status(); data = response.json()["result"]
        if on_page:on_page(dict(offset=offset,next_page_offset=data.get("next_page_offset"),point_count=len(data["points"])))
        yield from data["points"]
        offset = data.get("next_page_offset")
        if offset is None:return
        identity=json.dumps(offset,sort_keys=True)
        if identity in seen_offsets:raise RuntimeError("Qdrant scroll repeated its next-page offset")
        seen_offsets.add(identity)


def points(url, collection, vector=False):
    return list(iter_points(url, collection, vector))

def checkpoint(root, stage):
    scan_started_ns=time.time_ns()
    size=E.directory_bytes(root)
    scan_finished_ns=time.time_ns()
    if size>480*1048576:
        save(root/"budget-abort.json",dict(stage=stage,observed_logical_bytes=size,limit_bytes=512*1048576,
            guard_bytes=480*1048576,scan_started_unix_ns=scan_started_ns,scan_finished_unix_ns=scan_finished_ns,
            dispatch_stop_unix_ns=None,service_exit_unix_ns=None,
            note="logical file sizes; client stop/exit not inferred from the budget event"))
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
    require_controlled_client()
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

def old_abort_audit(previous, out):
    """Read original files only; classify recorded boundaries separately from proxies."""
    original={p.relative_to(previous).as_posix():B.sha256(p) for p in previous.rglob("*")if p.is_file()}
    folder=previous/"C-probe40"
    with (folder/"measured/requests.csv").open(encoding="utf-8-sig")as handle:
        rows=list(csv.DictReader(handle))
    samples=[json.loads(x)for x in (folder/"resources.jsonl").read_text(encoding="utf-8").splitlines()]
    first=next(x for x in samples if x["bytes"]>480*1048576)
    gateway={r["request_id"]:r for x in (folder/"gateway.log").read_text(encoding="utf-8").splitlines()
             if (r:=json.loads(x)).get("request_id")}
    failed=[r for r in rows if r.get("status_code")!="200" or r.get("output_units_valid")=="false" or r.get("response_complete")!="true"]
    details=[]
    for r in failed:
        start=datetime.datetime.fromisoformat(r["started_at"]).timestamp()
        # Failure paths sometimes leave total_elapsed_ns at zero. total_ms is
        # recorded too; neither is a separately recorded wall-clock terminal.
        duration=max(float(r.get("total_ms")or 0)/1000,int(r.get("total_elapsed_ns")or 0)/1e9)
        end=start+duration
        category="connection_refused" if r["status_code"]=="0" and "actively refused"in r.get("error","") else "http_502" if r["status_code"]=="502" else "http_200_incomplete"
        details.append(dict(trace_index=int(r["trace_index"]),request_id=r.get("request_id"),category=category,
            started_unix_proxy=start,terminal_unix_proxy=end,terminal_before_first_sample=end<first["t"],
            terminal_after_first_sample=end>first["t"],gateway_status=gateway.get(r.get("request_id"),{}).get("status"),
            exact_abort_phase="unknown_missing_command_and_exit_events"))
    result=dict(original_sha256=original,sample=first,failed_requests=len(details),
        strict_phase_counts=dict(before_budget_trigger=0,after_trigger_before_stop=0,after_service_exit=0,unknown=len(details)),
        proxy_counts=dict(terminal_before_first_overlimit_sample=sum(r["terminal_before_first_sample"]for r in details),
            terminal_after_first_overlimit_sample=sum(r["terminal_after_first_sample"]for r in details),
            requests_started_after_first_overlimit_sample=sum(datetime.datetime.fromisoformat(r["started_at"]).timestamp()>first["t"]for r in rows)),
        failures=dict(collections.Counter(r["category"]for r in details)),
        gateway_status_for_incomplete=dict(collections.Counter(str(r["gateway_status"])for r in details if r["category"]=="http_200_incomplete")),
        timeline=dict(first_overlimit_sample_unix=first["t"],budget_command=None,dispatch_stop=None,
            gateway_exit=None,mock_exits=None,semantic_exits=None,drain_end=None,cleanup_start=None,
            first_failure_terminal_proxy=min(r["terminal_unix_proxy"]for r in details),
            last_failure_terminal_proxy=max(r["terminal_unix_proxy"]for r in details)),
        failures_by_request=details,
        note="All terminal proxies follow the sample, not necessarily the unrecorded trigger or exit. No failures removed; no performance acceptance.")
    result["failure_intervals_proxy"]={k:dict(count=len(group),first_terminal_unix=min(r["terminal_unix_proxy"]for r in group),
        last_terminal_unix=max(r["terminal_unix_proxy"]for r in group))for k in sorted({r["category"]for r in details})
        if (group:=[r for r in details if r["category"]==k])}
    after={p.relative_to(previous).as_posix():B.sha256(p) for p in previous.rglob("*")if p.is_file()}
    if original!=after:raise RuntimeError("original evidence changed during audit")
    save(out/"old-abort-audit.json",result)
    return result

def allocated_file_bytes(path):
    """Windows FILE_STANDARD_INFO data allocation, excluding filesystem metadata."""
    if os.name!="nt":return None,"unsupported_platform"
    import ctypes
    from ctypes import wintypes
    class Standard(ctypes.Structure):
        _fields_=[("allocation",ctypes.c_longlong),("end",ctypes.c_longlong),
            ("links",wintypes.DWORD),("delete_pending",ctypes.c_ubyte),("directory",ctypes.c_ubyte)]
    k=ctypes.WinDLL("kernel32",use_last_error=True)
    k.CreateFileW.argtypes=[wintypes.LPCWSTR,wintypes.DWORD,wintypes.DWORD,ctypes.c_void_p,wintypes.DWORD,wintypes.DWORD,wintypes.HANDLE]
    k.CreateFileW.restype=wintypes.HANDLE
    k.GetFileInformationByHandleEx.argtypes=[wintypes.HANDLE,ctypes.c_int,ctypes.c_void_p,wintypes.DWORD]
    k.CloseHandle.argtypes=[wintypes.HANDLE]
    handle=k.CreateFileW(str(path),0x80,7,None,3,0,None)
    if handle==ctypes.c_void_p(-1).value:return None,"open_failed_"+str(ctypes.get_last_error())
    try:
        info=Standard()
        if not k.GetFileInformationByHandleEx(handle,1,ctypes.byref(info),ctypes.sizeof(info)):
            return None,"allocation_query_failed_"+str(ctypes.get_last_error())
        if info.links>1:return None,"multiple_hardlinks_allocation_sum_ambiguous"
        return info.allocation,None
    finally:k.CloseHandle(handle)

def storage_inventory(root, stage):
    start=time.time_ns();files=[];errors=[];error_details=[]
    root=pathlib.Path(root).absolute()
    def check(path):
        st=path.lstat()
        if path.is_symlink() or getattr(st,"st_file_attributes",0)&0x400:
            raise RuntimeError("owned storage tree contains a symlink or reparse point")
        return st
    check(root)
    def scan_error(exc,operation):
        errors.append(str(exc))
        error_details.append(dict(path=str(getattr(exc,"filename",None)),operation=operation,
            errno=getattr(exc,"errno",None),winerror=getattr(exc,"winerror",None),
            kind="disappeared"if isinstance(exc,FileNotFoundError)else"other",error=str(exc),
            entry_classification="walk_directory"if operation.startswith("directory_")else"walk_file_or_disappeared",
            observed_type=None,note="Missing lstat cannot establish type; enumeration may race."))
    def walk_error(exc):scan_error(exc,"directory_walk")
    for parent,dirs,names in os.walk(root,followlinks=False,onerror=walk_error):
        for name in dirs[:]:
            try:check(pathlib.Path(parent)/name)
            except FileNotFoundError as exc:scan_error(exc,"directory_lstat");dirs.remove(name)
        for name in sorted(names):
            p=pathlib.Path(parent)/name
            lstat_started=time.time_ns()
            try:st=check(p)
            except FileNotFoundError as exc:scan_error(exc,"file_lstat");continue
            lstat_finished=time.time_ns()
            allocated,error=allocated_file_bytes(p)
            if error in("open_failed_2","open_failed_3"):
                scan_error(FileNotFoundError(2,"Win32 allocation open reported a missing path: "+error,str(p)),"file_allocation")
                error_details[-1].update(winerror=int(error.rsplit("_",1)[1]),allocation_error=error,
                    lstat_started_unix_ns=lstat_started,lstat_finished_unix_ns=lstat_finished,
                    lstat_observed_type="regular_file"if stat.S_ISREG(st.st_mode)else"directory"if stat.S_ISDIR(st.st_mode)else"other",
                    lstat_nlink=st.st_nlink)
            attrs=getattr(st,"st_file_attributes",None)
            files.append(dict(path=p.relative_to(root).as_posix(),logical_bytes=st.st_size,
                allocated_bytes=allocated,allocation_error=error,attributes=attrs,
                sparse=None if attrs is None else bool(attrs&0x200),
                compressed=None if attrs is None else bool(attrs&0x800),
                st_nlink=st.st_nlink,file_id=f"{st.st_dev}:{st.st_ino}"))
    totals=collections.Counter();types=collections.Counter()
    for f in files:
        totals[f["path"].split("/")[0]]+=f["logical_bytes"]
        types[pathlib.Path(f["path"]).suffix or "no_extension"]+=f["logical_bytes"]
    return dict(stage=stage,scan_start_unix_ns=start,scan_end_unix_ns=time.time_ns(),file_count=len(files),
        logical_bytes=sum(f["logical_bytes"]for f in files)if not errors else None,
        partial_logical_bytes=sum(f["logical_bytes"]for f in files),scan_errors=errors,
        scan_error_details=error_details,
        allocated_bytes=sum(f["allocated_bytes"]for f in files)if not errors and all(f["allocated_bytes"]is not None for f in files)else None,
        partial_allocated_bytes=sum(f["allocated_bytes"]for f in files)if all(f["allocated_bytes"]is not None for f in files)else None,
        by_root=dict(totals),by_type=dict(types),files=files,volume_free_bytes=shutil.disk_usage(root).free,
        note="Non-atomic directory snapshot; allocation sums exclude metadata and volume changes are auxiliary.")

def storage_preflight(previous, out):
    """One Qdrant-only readiness check. Never create a historically overbudget collection."""
    runtime=out/"runtime";runtime.mkdir()
    inventories=[storage_inventory(out,"empty")]
    old=json.loads((previous/"protocol.json").read_text(encoding="utf-8"))
    binary=H.qdrant_binary()
    if B.sha256(binary)!=old["dependency_binaries"]["qdrant"]["sha256"]:raise RuntimeError("Qdrant binary differs from old protocol")
    ports=H.PortMap(B.free_port());ports.qdrant_grpc=B.free_port();ports.check_free()
    stack=H.L3Stack(runtime,ports)
    cfg=yaml.safe_load((previous/"qdrant.yaml").read_text(encoding="utf-8"))
    for k,name in [("storage_path","qdrant-storage"),("temp_path","qdrant-temp"),("snapshots_path","qdrant-snapshots")]:cfg["storage"][k]=str(runtime/name)
    cfg["service"].update(http_port=ports.qdrant_http,grpc_port=ports.qdrant_grpc)
    config=runtime/"qdrant.yaml";config.write_text(yaml.safe_dump(cfg),encoding="utf-8")
    result=dict(binary_sha256=B.sha256(binary),configuration=cfg,stages=inventories,
        counting_scope="entire owned preflight output tree, including runtime, logs and reports; shared binaries and old evidence excluded",
        collection_stage="not_started",seed_stage="not_started",extra_vector_stage="not_started",
        skipped_reason="Same-version historical one-collection seed preparation observed 562016590 bytes > 512 MiB; no verified safe allocation bound, so collection creation and writes are not attempted.",
        synthetic_vectors_used=False,semantic_performance_conclusion=False)
    try:
        proc=stack.group.spawn("qdrant",[str(binary),"--config-path",str(config)],cwd=runtime)
        H.wait_http(stack.qdrant_url+"/readyz",timeout=30)
        result["ready_unix_ns"]=time.time_ns()
        result["collections"]=requests.get(stack.qdrant_url+"/collections",timeout=5).json()
        result["telemetry"]=requests.get(stack.qdrant_url+"/telemetry?details_level=3",timeout=5).json()
        inventories.append(storage_inventory(out,"ready_no_collection"))
        checkpoint(out,"storage_preflight_ready")
        time.sleep(.5)
        inventories.append(storage_inventory(out,"ready_no_collection_second_sample"))
    finally:
        result["stop_requested_unix_ns"]=time.time_ns()
        stack.stop()
        result["process_exits"]=[dict(label=l,pid=p.pid,exit_code=p.poll(),exit_observed_unix_ns=time.time_ns())for l,p in stack.group._procs]
        inventories.append(storage_inventory(out,"after_stop"))
        save(out/"storage-preflight.json",result)
        if any(p.poll() is None for _,p in stack.group._procs):
            result["cleanup_skipped"]="owned process exit not confirmed; runtime retained"
            save(out/"storage-preflight.json",result)
            raise RuntimeError(result["cleanup_skipped"])
        # Validate absolute, owned targets before recursive deletion on Windows.
        for name in ("qdrant-storage","qdrant-temp","qdrant-snapshots"):
            target=(runtime/name).resolve()
            if target.parent!=runtime.resolve()or target.is_symlink():raise RuntimeError("unsafe owned storage target")
        result["temporary_logical_bytes_removed"]=H.cleanup_runtime_storage(runtime)
        save(out/"storage-preflight.json",result)
    return result

def main():
    parser=argparse.ArgumentParser(description="Old evidence audit / Qdrant-only storage preflight; performance replay disabled pending storage clearance.")
    parser.add_argument("--out",type=pathlib.Path,required=True)
    parser.add_argument("--loadgen",type=pathlib.Path)
    modes=parser.add_mutually_exclusive_group()
    modes.add_argument("--audit-previous",action="store_true")
    modes.add_argument("--storage-preflight",action="store_true")
    modes.add_argument("--storage-diagnostic",action="store_true")
    parser.add_argument("--previous-run",type=pathlib.Path)
    parser.add_argument("--budget-root",type=pathlib.Path)
    parser.add_argument("--diagnostic-plan",type=pathlib.Path)
    args=parser.parse_args()
    if args.storage_diagnostic:
        import storage_diagnostic as D
        if not args.budget_root or not args.budget_root.is_absolute() or not args.diagnostic_plan or not args.diagnostic_plan.is_absolute() or not args.out.is_absolute():
            parser.error("storage diagnostic requires absolute --budget-root, --diagnostic-plan and --out")
        budget=args.budget_root.absolute();root=args.out.absolute()
        D.owned_target(budget,root)
        if root.exists():parser.error("new diagnostic output directory required")
        frozen=json.loads((budget/"protocol.json").read_text(encoding="utf-8"))
        plan=json.loads(args.diagnostic_plan.read_text(encoding="utf-8"))
        if frozen["run_id"]!=plan["run_id"] or frozen["hard_limit_bytes"]!=D.HARD_LIMIT:
            parser.error("diagnostic plan and exclusive root authorization differ")
        D.run(sys.modules[__name__],budget,root,plan)
        return
    root=args.out.resolve()
    if not any(getattr(args,mode,False) for mode in ("audit_previous","storage_preflight")):require_storage_clearance()
    if not(args.audit_previous or args.storage_preflight):require_controlled_client()
    if root.exists():parser.error("new output directory required")
    if not args.previous_run or not args.previous_run.is_dir():parser.error("--previous-run must be an existing evidence directory")
    previous=args.previous_run.resolve()
    if previous==root or previous in root.parents:parser.error("output must not modify the original evidence tree")
    root.mkdir()
    if args.audit_previous:old_abort_audit(args.previous_run.resolve(),root);return
    if args.storage_preflight:storage_preflight(args.previous_run.resolve(),root);return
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
