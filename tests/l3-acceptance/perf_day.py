"""New explicit performance-day entry. No ordinary performance guard is changed."""
from __future__ import annotations
import argparse
import csv
import hashlib
import json
import os
from pathlib import Path
import shutil
import socket
import subprocess
import threading
import time


def canonical(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",",":"),allow_nan=False).encode("utf-8")


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def save_new(path,value):
    with Path(path).open("xb") as output:
        output.write(canonical(value))


def validate_calibration(plan, trace):
    if plan.get("mode")=="direct_calibration":
        required = dict(mode="direct_calibration",business_chat_cap=32,native_fixture_cap=0,
                        warmup_count=8,formal_count=24,rps=8,concurrency=16,max_tokens=512,
                        request_timeout_seconds=30,drain_seconds=10,wall_limit_seconds=90)
    elif plan.get("mode")=="direct_sensitivity" and type(plan.get("rps")) is int and plan.get("rps") in (16,24):
        rate=plan["rps"]
        required=dict(mode="direct_sensitivity",business_chat_cap=64+rate*60,native_fixture_cap=0,
                      warmup_count=64,formal_count=rate*60,formal_seconds=60,rps=rate,
                      concurrency=128,max_tokens=512,request_timeout_seconds=30,
                      drain_seconds=30,wall_limit_seconds=160,rng_seed=2026103103)
    else:raise ValueError("explicit calibrated mode/rate required")
    if any(type(plan.get(k)) is not type(v) or plan[k]!=v for k,v in required.items()):
        raise ValueError("different frozen direct calibration scope")
    count=plan["business_chat_cap"]
    if (len(trace)!=count or [r["i"] for r in trace]!=list(range(1,count+1))
        or any(r["max_tokens"]!=512 or r["stream"] is not True or r["expected_answer_id"]!="" for r in trace)
        or [r["at_ms"] for r in trace]!=[int(i*1000/plan['rps']) for i in range(count)]):
        raise ValueError("trace count/order/length/stream/label mapping differs")
    for warmup,count in ((True,plan["warmup_count"]),(False,plan["formal_count"])):
        rows=[r for r in trace if r["warmup"] is warmup]
        if len(rows)!=count or sum(r["kind"]=="novel" for r in rows)!=count//2:
            raise ValueError("frozen50/50 phases differ")
    if plan["mock_output_work_unit_range"] != [20,80] or type(plan["raw_SSE_capture"]) is not bool:
        raise ValueError("exploratory output distribution/evidence scope differs")
    if len(plan["targets"])!=1 or plan["targets"][0]!=f"http://127.0.0.1:{plan['mock_port']}":
        raise ValueError("D must connect directly to the owned Mock without a proxy")
    if plan["hard_limit_bytes"]!=1073741824 or plan["early_stop_bytes"]!=805306368 or plan["finish_reserve_bytes"]!=67108864:
        raise ValueError("budget guard changed")
    return required


def load_frozen_direct(plan):
    """Use exact frozen phase prefixes, including all original difficult cases."""
    mode = plan.get("mode")
    count = 14400 if mode == "direct_formal" else plan.get("formal_count")
    if mode not in ("direct_formal", "direct_screen") or (mode == "direct_screen" and count not in (240,480)):
        raise ValueError("explicit frozen direct formal/screen scope required")
    required = dict(arm="D", rps=24, concurrency=128, max_tokens=512,
                    request_timeout_seconds=30, drain_seconds=30, native_fixture_cap=0,
                    source_count=4, warmup_count=64, formal_count=count,
                    business_chat_cap=count+68, raw_SSE_capture=True, sample_interval_seconds=1,
                    wall_limit_seconds=1200 if mode=="direct_formal" else 420,
                    cleanup_reserve_seconds=180,audit_timeout_seconds=120,evidence_reserve_seconds=30)
    if any(type(plan.get(k)) is not type(v) or plan[k]!=v for k,v in required.items()):
        raise ValueError("frozen direct request/resource scope differs")
    if plan["rng_seed"] not in (2026103103,2026103104,2026103105):
        raise ValueError("unregistered round seed")
    if plan["targets"] != [f"http://127.0.0.1:{plan['mock_port']}"]:
        raise ValueError("formal D must target its owned Mock directly")
    if (plan["hard_limit_bytes"],plan["early_stop_bytes"],plan["finish_reserve_bytes"]) != (1073741824,805306368,67108864):
        raise ValueError("formal whole-root guard differs")
    protocol_path,manifest_path=Path(plan["formal_protocol_path"]),Path(plan["data_manifest_path"])
    if sha(protocol_path)!=plan["formal_protocol_sha256"] or sha(manifest_path)!=plan["data_manifest_sha256"]:
        raise ValueError("formal protocol/data identity differs")
    protocol=json.loads(protocol_path.read_bytes());manifest=json.loads(manifest_path.read_bytes())
    if (protocol["data_manifest_sha256"]!=plan["data_manifest_sha256"]
            or manifest["schema"]!="performance_day_formal_data_v2"):
        raise ValueError("formal executable prompt schema required")
    phases=[];seen=set()
    if [p["name"] for p in plan["phases"]] != ["source","warmup","formal"]:
        raise ValueError("frozen source/warm/formal order differs")
    for phase,expected_count in zip(plan["phases"],(4,64,count)):
        name=phase["name"]
        raw=Path(phase["trace_path"]).read_bytes()
        frozen=manifest["files"][name+"-trace.jsonl"]
        frozen_raw=Path(frozen["path"]).read_bytes()
        if sha(frozen["path"])!=frozen["sha256"] or hashlib.sha256(raw).hexdigest()!=phase["trace_sha256"]:
            raise ValueError("formal phase trace identity differs")
        frozen_lines=frozen_raw.splitlines(keepends=True)
        if raw!=b"".join(frozen_lines[:expected_count]) or phase["count"]!=expected_count:
            raise ValueError("direct phase must be the exact frozen prefix")
        rows=[json.loads(line) for line in raw.splitlines() if line]
        if len(rows)!=expected_count or phase.get("concurrency",128)!=(1 if name=="source" else 128):
            raise ValueError("formal phase count/concurrency differs")
        for row in rows:
            if (row["i"] in seen or not isinstance(row.get("prompt"),str) or not row["prompt"]
                    or "question" in row or row["max_tokens"]!=512 or row["stream"] is not True
                    or row["expected_answer_id"]!=""):
                raise ValueError("formal prompt/identity/output mapping differs")
            seen.add(row["i"])
        phases.append((name,name!="formal",rows,phase))
    return phases


def failed_terminal(row):
    if row.get("terminal_class")=="not_dispatched":return False
    return (row.get("terminal_class")!="success"
        or row.get("response_status",row.get("status"))!=200
        or row.get("response_complete",row.get("complete")) is not True
        or row.get("output_units_valid",row.get("output_valid")) is not True
        or bool(row.get("capture_error")))


def watch_terminals(path,diag,done):
    position=0; pending=b""
    while True:
        try:
            if path.exists():
                with path.open("rb") as stream:
                    stream.seek(position);data=stream.read(1048576);position+=len(data)
                pending+=data
                while b"\n" in pending:
                    line,pending=pending.split(b"\n",1)
                    if not line:continue
                    row=json.loads(line)
                    if failed_terminal(row):
                        detail=dict(client_terminal=row,discovered_monotonic_ns=time.monotonic_ns(),
                                    discovery="asynchronous native index/live tail; not an HTTP-path interceptor")
                        diag.event("CLIENT_FAILURE_DISCOVERED",**detail)
                        diag.fail("business_or_output_terminal_failure",detail)
                        return
                if len(pending)>65536:raise ValueError("terminal evidence line limit")
        except Exception as exc:
            diag.fail("terminal_evidence_reader_failed",dict(type=type(exc).__name__,error=str(exc)))
            return
        if done.wait(.05):return


def run_calibration(path):
    import requests
    import storage_diagnostic as D
    import semantic_perf as P
    from client_control import ControlledClient
    from perf_day_audit import calibration_csv
    started=time.monotonic()
    path=Path(path).absolute(); plan=json.loads(path.read_bytes())
    formal_mode=plan.get("mode") in ("direct_formal","direct_screen")
    if formal_mode:
        phase_specs=load_frozen_direct(plan)
        trace=[row for _,_,rows,_ in phase_specs for row in rows]
        raw=b"".join(canonical(row)+b"\n" for row in trace)
    else:
        raw=Path(plan["trace_path"]).read_bytes()
        if hashlib.sha256(raw).hexdigest()!=plan["trace_sha256"]:
            raise ValueError("trace changed")
        trace=[json.loads(line) for line in raw.splitlines() if line]
        validate_calibration(plan,trace)
        phase_specs=[(name,warm,[dict(r) for r in trace if r["warmup"] is warm],{})
                     for name,warm in (("warmup",True),("formal",False))]
    master=json.loads((Path(plan["master_root"])/"protocol.json").read_bytes())
    window=master.get("current_service_window") or {}
    if window.get("status")!="authorized" or window.get("owner")!="C" or window.get("plan_sha256")!=sha(path):
        raise ValueError("main immutable measurement window does not match")
    if formal_mode:
        from perf_day_calendar import check_calendar_admission
        check_calendar_admission(plan, master)
    for name,expected in plan["source_hashes"].items():
        if sha(name)!=expected: raise ValueError("producer source drift: "+name)
    for asset in plan["assets"].values():
        if sha(asset["path"])!=asset["sha256"]: raise ValueError("binary drift")
    root=Path(plan["budget_root"]).absolute(); out=Path(plan["out"]).absolute()
    D.owned_target(root,out)
    out.mkdir(exist_ok=False)
    temp=D.owned_target(root,root/"temp"); temp.mkdir(exist_ok=True)
    env=dict(os.environ,TEMP=str(temp),TMP=str(temp),TMPDIR=str(temp),GOMAXPROCS="4")
    old_env=dict(os.environ); os.environ.update(env)
    (out/"trace.jsonl").open("xb").write(raw)
    save_new(out/"frozen-plan.json",plan)
    save_new(out/"execution-identity.json",dict(plan_sha256=sha(path),trace_sha256=hashlib.sha256(raw).hexdigest(),
             source_hashes=plan["source_hashes"],assets=plan["assets"],environment={k:env[k] for k in ("TEMP","TMP","TMPDIR")},
             capture_scope=("raw capture requested; availability requires closed raw/index audit; exploratory only"
                 if plan["raw_SSE_capture"] else "CSV/live/control/diagnostic only; raw SSE unavailable; exploratory only")))
    diag=D.Diagnostic(P,root,out,dict(plan,group=plan["mode"],sample_interval_seconds=plan.get("sample_interval_seconds",.25),
                                   compact_inventory=True,inventory_deltas=True))
    diag.collection="unused_direct_calibration"
    mock=client=result=log=None
    clients=[]
    work_timer=None
    if formal_mode:
        work_seconds=plan["wall_limit_seconds"]-plan["cleanup_reserve_seconds"]-plan["audit_timeout_seconds"]-plan["evidence_reserve_seconds"]
        work_timer=threading.Timer(max(0,work_seconds-(time.monotonic()-started)),
            lambda:diag.fail("batch_work_deadline",dict(work_seconds=work_seconds)))
        work_timer.daemon=True
    summary=dict(exploration_complete=False,formal_performance_admission=False,
                 raw_SSE_capture_requested=plan["raw_SSE_capture"],raw_SSE_independently_verified=False,phases=[])
    def floor(stage):
        available=diag.resources()["host_available_physical_bytes"]
        free=shutil.disk_usage(root).free
        diag.event("HOST_RESOURCE_FLOOR",stage=stage,available_physical_bytes=available,volume_free_bytes=free)
        if available is None or available<6442450944 or free<2147483648:
            diag.fail("host_resource_floor",dict(stage=stage,available=available,free=free)); diag.check()
    try:
        if work_timer:work_timer.start()
        with socket.socket() as probe:
            if os.name=="nt":probe.setsockopt(socket.SOL_SOCKET,socket.SO_EXCLUSIVEADDRUSE,1)
            probe.bind(("127.0.0.1",plan["mock_port"]))
        diag.sample("initial",full=True); floor("initial"); diag.start_monitor()
        def start_mock():
            nonlocal mock,log
            floor("mock_start")
            log=(out/"mock.log").open("xb")
            mock=subprocess.Popen(plan["mock_argv"],stdout=log,stderr=subprocess.STDOUT,env=env,cwd=out,
                creationflags=subprocess.CREATE_NEW_PROCESS_GROUP if os.name=="nt" else 0)
            diag.register_process("mock-direct",mock)
            diag.event("OWNED_MOCK_STARTED",pid=mock.pid,argv=plan["mock_argv"])
        diag.action("start_mock",16777216,start_mock,full=False)
        session=requests.Session();session.trust_env=False
        ready=time.monotonic()+10
        while True:
            if mock.poll() is not None:raise RuntimeError("owned Mock exited before readiness")
            try:
                response=session.get(plan["targets"][0]+"/health",timeout=1)
                diag.event("READINESS_HTTP",status=response.status_code,url=plan["targets"][0]+"/health")
                if response.status_code==200:break
            except requests.RequestException as exc:
                diag.event("READINESS_HTTP",status=None,url=plan["targets"][0]+"/health",
                           error=dict(type=type(exc).__name__,error=str(exc)))
            if time.monotonic()>=ready:raise TimeoutError("Mock readiness")
            diag.abort.event.wait(.1)
        try:
            status=session.get(plan["targets"][0]+"/admin/status",timeout=2)
            diag.event("ADMIN_STATUS_HTTP",status=status.status_code,url=plan["targets"][0]+"/admin/status")
            status.raise_for_status()
        except requests.RequestException as exc:
            diag.event("ADMIN_STATUS_HTTP_ERROR",error=dict(type=type(exc).__name__,error=str(exc)))
            raise
        save_new(out/"mock-status-before.json",status.json());session.close()
        if plan["mode"]=="direct_sensitivity" or formal_mode:
            actual=status.json()
            if actual.get("rng_seed")!=plan["rng_seed"] or actual.get("tokens_range")!=[20,80]:
                raise ValueError("effective seeded output policy differs")
            expected=dict(base_latency_ms=120,tpot_ms=8,queue_threshold=16,queue_slope_ms=30,
                          max_queue_delay_ms=800,max_inflight=200,tpot_batch_threshold=6,
                          tpot_batch_slope=.08,tpot_max_multiple=4)
            if any(actual.get(k)!=v for k,v in expected.items()):
                raise ValueError("effective Mock physical curve changed")
        statistics={}
        for phase,warmup,phase_rows,phase_config in phase_specs:
            selected=[dict(r) for r in phase_rows]
            base=selected[0]["at_ms"]
            for row in selected:row["at_ms"]-=base
            phase_trace=out/(phase+"-trace.jsonl")
            with phase_trace.open("xb") as output:
                for row in selected:output.write(canonical(row)+b"\n")
            folder=out/phase;folder.mkdir()
            command=[plan["assets"]["loadgen"]["path"],"-url",plan["targets"][0],"-model",plan["model"],
                 "-tenant","loadtest","-system-prompt-repeats","40","-trace",str(out/"trace.jsonl"),
                 "-concurrency",str(phase_config.get("concurrency",plan["concurrency"])),"-max-tokens","512","-stream=true","-request-timeout","30s",
                 "-trace-timeout",str(plan["wall_limit_seconds"]-20)+"s","-drain",str(plan["drain_seconds"])+"s","-connection-warm","0","-dial-concurrency",str(phase_config.get("concurrency",plan["concurrency"])),
                 "-out-dir",str(folder),"-csv",str(folder/"requests.csv"),"-label",plan["run_id"],
                 "-control-stdin","-live-jsonl","samples.jsonl","-diagnostic-events","diagnostics.jsonl"]
            command[command.index("-trace")+1]=str(phase_trace)
            if plan["raw_SSE_capture"]:command.extend(["-response-evidence","responses.jsonl.gz"])
            save_new(folder/"client-command.json",dict(argv=command,
                phase_clock="one client trace per nonoverlapping phase; original global I preserved"))
            def measure():
                nonlocal client,result
                floor("loadgen_start_"+phase)
                client=ControlledClient(command,folder,phase_trace,env=env,drain_seconds=plan["drain_seconds"])
                clients.append(client)
                diag.register_process("loadgen-direct-"+phase,client.proc)
                done=threading.Event()
                watched=folder/("responses.jsonl.gz.index.jsonl" if plan["raw_SSE_capture"] else "samples.jsonl")
                watcher=threading.Thread(target=watch_terminals,args=(watched,diag,done),name="terminal-gate-"+phase)
                guard=None
                if formal_mode:
                    from perf_day_native import RawGuard
                    guard=RawGuard(folder/"responses.jsonl.gz",selected,"D",diag).start()
                watcher.start()
                wait_seconds=(work_seconds if formal_mode else plan["wall_limit_seconds"])-(time.monotonic()-started)
                try:result=client.wait(diag.abort,timeout=max(1,wait_seconds-5))
                finally:
                    done.set();watcher.join(timeout=2)
                    if watcher.is_alive():diag.fail("terminal_reader_exit_unconfirmed",{})
                    if guard is not None:
                        save_new(folder/"raw-guard-result.json",guard.finish())
                if result.get("forced"):diag.refuse_process_cleanup(client.proc,"forced_client",result)
                if (result.get("outcome")!="completed" or not result.get("control_accepted")
                    or not result.get("performance_valid")):
                    raise RuntimeError("controlled calibration aborted or incomplete")
            diag.action("direct_"+phase,phase_config.get("estimated_increment_bytes",33554432),measure,full=False)
            stats=calibration_csv(folder/"requests.csv",len(selected),plan["targets"][0],selected)
            if not stats["all_success"]:
                diag.fail("request_or_output_failure",stats)
                diag.check()
            statistics[phase]=stats["warmup" if warmup else "formal_exploration"]
            summary["phases"].append(dict(phase=phase,result=result,actual_count=len(selected)))
        summary["statistics"]=statistics
        summary["exploration_complete"]=all(p["result"]["outcome"]=="completed" for p in summary["phases"])
    except BaseException as exc:
        diag.fail("direct_calibration_failed",dict(type=type(exc).__name__,error=str(exc)))
        summary["error"]=dict(type=type(exc).__name__,error=str(exc))
    finally:
        if work_timer:work_timer.cancel()
        if client is not None and client.proc.poll() is None:
            diag.abort.request("finalize_client_pending",{})
            try:result=client.wait(diag.abort,timeout=15)
            except Exception as exc:diag.fail("client_exit_unconfirmed",str(exc))
        if client is not None and client.proc.poll() is None:
            diag.fail("client_exit_unconfirmed_services_retained",{})
            diag.event("NEEDS_MAIN_COORDINATION",pid=client.proc.pid,cleanup_forbidden=True)
            while client.proc.poll() is None:
                try:diag.sample("awaiting_main_client_exit")
                except Exception:pass
                time.sleep(.25)
        if mock is not None:
            try:diag.stop(mock,"mock-direct")
            except Exception as exc:diag.fail("mock_exit_unconfirmed",str(exc))
        if mock is not None and mock.poll() is None:
            diag.event("NEEDS_MAIN_COORDINATION",pid=mock.pid,cleanup_forbidden=True)
            while mock.poll() is None:
                try:diag.sample("awaiting_main_mock_exit")
                except Exception:pass
                time.sleep(.25)
        if log:log.close()
        try:diag.assert_cleanup_safe()
        except Exception as exc:diag.fail("cleanup_identity_unconfirmed",str(exc))
        diag.finished.set()
        if diag.monitor:
            diag.monitor.join(timeout=10)
            if diag.monitor.is_alive():diag.fail("monitor_exit_unconfirmed",{})
        try:diag.sample("final",full=True)
        except Exception as exc:
            summary["final_sample_error"]=str(exc)
            diag.fail("final_resource_sample_failed",dict(type=type(exc).__name__,error=str(exc)))
        summary.update(first_failure=diag.first_failure,actual_elapsed_seconds=time.monotonic()-started,
                       client_result=result,process_exit_evidence=diag.result["processes"],
                       resources=dict(max_logical_bytes=diag.maximum,max_allocated_bytes=diag.maximum_allocated))
        summary["exploration_complete"]=bool(summary["exploration_complete"] and not diag.first_failure)
        diag.save(out/"summary.json",summary)
        os.environ.clear();os.environ.update(old_env)
    return summary


def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument("--plan",required=True,type=Path)
    args=parser.parse_args(); result=run_calibration(args.plan)
    print(json.dumps(dict(exploration_complete=result["exploration_complete"],formal_performance_admission=False)))
    return 0 if result["exploration_complete"] else 1


if __name__=="__main__":raise SystemExit(main())
