"""Owned, serial checks. Run only with an explicit granted window ticket."""
import argparse
import atexit
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import shutil
import time

ROOT = Path(__file__).resolve().parent


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    if hasattr(sys.stdout,"reconfigure"):sys.stdout.reconfigure(encoding="utf-8",errors="replace")
    parser = argparse.ArgumentParser()
    parser.add_argument("--ticket", type=Path, required=True)
    parser.add_argument("--go", type=Path, required=True)
    parser.add_argument("--gcc", type=Path)
    parser.add_argument("--out", default="checks-01")
    parser.add_argument("--source-dir", default="source-current")
    parser.add_argument("--baseline", default="BASELINE-CURRENT.json")
    parser.add_argument("--race-only-from",type=Path)
    parser.add_argument("--runtime-alias",type=Path)
    args = parser.parse_args()
    ticket = json.loads(args.ticket.read_text(encoding="utf-8-sig"))
    scopes = ticket["scope"] if isinstance(ticket["scope"], list) else [ticket["scope"]]
    assert ticket["state"] == "GRANTED" and "memo-functional-01" in scopes
    assert ticket.get("granted_by") or ticket.get("granted_by_thread")
    assert ticket.get("no_concurrent_heavy_jobs") is True or ticket.get("root_has_no_active_services") is True
    now = time.time()
    assert now >= ticket.get("not_before_unix", 0)
    assert now <= ticket.get("expires_unix", float("inf"))
    if ticket.get("owner_thread"):
        assert ticket["owner_thread"] == "01a1d356-96c4-7391-b186-323efaafefe2"
    source = (ROOT/args.source_dir).resolve()
    assert ROOT.resolve() in source.parents
    baseline = (ROOT/args.baseline).resolve()
    assert ROOT.resolve() in baseline.parents
    assert Path(args.out).name == args.out and args.out not in (".", "..")
    out = ROOT / args.out
    out.mkdir(exist_ok=False)
    window_path = ROOT/"performance-window.json"
    window = dict(state="ACTIVE", scope="memo-functional-01", pid=os.getpid(), started_unix=time.time(), ticket=ticket, all_subprocesses_terminal=True)
    def save_window():
        window_path.write_text(json.dumps(window,indent=2),encoding="utf-8")
    def close_window():
        window.update(state="RELEASED" if window["all_subprocesses_terminal"] else "HELD_INTERRUPTED_REQUIRES_PROCESS_AUDIT", ended_unix=time.time())
        save_window()
    save_window()
    atexit.register(close_window)
    runtime=ROOT/"runtime"
    if args.runtime_alias:
        runtime=Path(os.path.abspath(str(args.runtime_alias)))
        assert os.path.samefile(runtime,ROOT/"runtime"),"runtime alias does not point to owned directory"
        assert str(runtime).isascii(),"GCC temporary path must be ASCII"
    tmp = runtime / "tmp"
    tmp.mkdir(parents=True, exist_ok=True)
    env = dict(os.environ, GOENV="off", GOWORK="off", GOTOOLCHAIN="local", CGO_ENABLED="0", GOMAXPROCS="2", GOPROXY="off", GOSUMDB="off",
               GOCACHE=str(runtime/"gocache"), GOTMPDIR=str(tmp), TEMP=str(tmp), TMP=str(tmp))
    bootstrap_env = dict(os.environ, GOENV="off", GOWORK="off", GOPROXY="off", GOSUMDB="off")
    goroot = Path(subprocess.check_output([str(args.go.resolve()), "env", "GOROOT"], cwd=source, env=bootstrap_env, text=True).strip()).resolve()
    go = goroot/"bin/go.exe"
    env["GOROOT"] = str(goroot)
    files = [source/"internal/cache"/name for name in ("semantic.go", "semantic_lifecycle.go", "semantic_query_memo.go", "semantic_rpc_stats.go", "semantic_query_memo_contract_test.go")]
    frozen_configs=json.loads((ROOT/"NATIVE-CONFIG-FREEZE-v8.json").read_text(encoding="utf-8"))["configs"]
    check_configs=[]
    for name,config in frozen_configs.items():
        path=out/(name+"-config.json")
        text=json.dumps(config,ensure_ascii=False).replace("__OWNED_QDRANT_URL__","http://127.0.0.1:28333")
        path.write_text(text,encoding="utf-8")
        check_configs.append(("config-"+name,[str(out/"gateway.exe"),"-config",str(path),"-check-config"]))
    commands = [
        ("format", [str(goroot/"bin/gofmt.exe"), "-w", *map(str, files)]),
        ("memo-contract", [str(go), "test", "./internal/cache", "-run", "^TestSemantic(QueryMemo|RPCCounters)", "-count=1", "-timeout=3m", "-v"]),
        ("cache-module", [str(go), "test", "./internal/cache", "-count=1", "-timeout=5m"]),
        ("build-all", [str(go), "build", "./..."]),
        ("gateway-build", [str(go), "build", "-o", str(out/"gateway.exe"), "./cmd/gateway"]),
        ("structure", [str(go), "run", "./tools/structurecheck", "-root", str(source)]),
    ]+check_configs
    results = []
    receipt = dict(ticket=ticket, ticket_sha256=sha(args.ticket), source_directory=source.name, source_archive_sha256=json.loads(baseline.read_text())["archive_sha256"],
                   go_binary=str(go),go_binary_sha256=sha(go),results=results,
                   CPU_scope="Functional test process includes HTTP fixtures; no native-service CPU/request performance measurement.",
                   RPC_scope="Actual HTTP client attempts in local dependency fixtures; lookup/background counters separate; never real-model performance proof.")
    receipt["runtime_environment"]={k:env[k] for k in ("GOROOT","GOCACHE","GOTMPDIR","TEMP","TMP","GOMAXPROCS","GOTOOLCHAIN","CGO_ENABLED")}
    if args.race_only_from:
        previous=args.race_only_from.resolve()/"RECEIPT.json"
        prior=json.loads(previous.read_text(encoding="utf-8"))
        current={p.relative_to(source).as_posix():sha(p) for p in source.rglob("*") if p.is_file()}
        assert current==prior["source_files"],"source changed since passed ordinary checks"
        assert prior["go_binary_sha256"]==sha(go)
        passed=[r for r in prior["results"] if r["exit_code"]==0]
        required={"memo-contract","cache-module","build-all","gateway-build","structure","config-guard-only","config-memo-only","config-Gref","config-Gref-memo"}
        assert required<={r["name"] for r in passed}
        for r in passed:assert sha(previous.parent/(r["name"]+".log"))==r["log_sha256"]
        binary=previous.parent/"gateway.exe"
        shutil.copyfile(binary,out/"gateway.exe")
        receipt.update(source_files=current,reused_passed_checks=passed,reused_receipt=str(previous),reused_receipt_sha256=sha(previous),reused_binary_sha256=sha(binary))
        commands=[]
    def run(name, command):
        print(name+": starting", flush=True)
        began = time.time()
        assert began <= ticket.get("expires_unix", float("inf")), "grant expired before next command"
        window.update(phase=name,all_subprocesses_terminal=False)
        save_window()
        with (out/(name+".log")).open("xb") as log:
            proc = subprocess.run(command, cwd=source, env=env, stdout=log, stderr=subprocess.STDOUT, creationflags=subprocess.CREATE_NO_WINDOW)
        window.update(all_subprocesses_terminal=True)
        save_window()
        if name == "format":
            receipt["source_files"] = {p.relative_to(source).as_posix():sha(p) for p in source.rglob("*") if p.is_file()}
        results.append(dict(name=name, command=command, exit_code=proc.returncode, started_unix=began, elapsed_seconds=time.time()-began, log_sha256=sha(out/(name+".log"))))
        (out/"RECEIPT.json").write_text(json.dumps(receipt, indent=2), encoding="utf-8")
        print(json.dumps(results[-1]), flush=True)
        if proc.returncode:
            print((out/(name+".log")).read_text(encoding="utf-8", errors="replace")[-15000:], flush=True)
            raise SystemExit(proc.returncode)
    for name, command in commands:
        run(name, command)
    if args.gcc:
        gcc = Path(os.path.abspath(str(args.gcc)))
        receipt["gcc_binary"] = str(gcc/"bin/gcc.exe")
        receipt["gcc_binary_sha256"] = sha(gcc/"bin/gcc.exe")
        env.update(CGO_ENABLED="1", CC=str(gcc/"bin/gcc.exe").replace("\\", "/")+" -B"+str(gcc/"lib/gcc/x86_64-w64-mingw32/16.2.0").replace("\\", "/")+"/ -B"+str(gcc/"x86_64-w64-mingw32/lib").replace("\\", "/")+"/", PATH=str(gcc/"bin")+os.pathsep+env["PATH"])
        receipt["race_CC"]=env["CC"]
        run("memo-race", [str(go), "test", "-race", "-json", "./internal/cache", "-run", "^TestSemantic(QueryMemo|RPCCounters|Lifecycle)", "-count=1", "-timeout=4m", "-ldflags=-extldflags=-Wl,--disable-dynamicbase,--disable-high-entropy-va,--image-base,0x140000000"])
    receipt["source_files"] = {str(p.relative_to(source)).replace("\\", "/"):sha(p) for p in source.rglob("*") if p.is_file()}
    receipt["binary_sha256"] = sha(out/"gateway.exe")
    receipt["race"] = "PASS" if args.gcc else "NOT_RUN: no GCC supplied"
    receipt["performance"] = "NOT_RUN"
    (out/"RECEIPT.json").write_text(json.dumps(receipt, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
