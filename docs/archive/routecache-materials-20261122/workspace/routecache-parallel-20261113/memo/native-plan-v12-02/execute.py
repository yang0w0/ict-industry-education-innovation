"""Prepared native runner; validates only unless --execute and a fresh ticket."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
import time

PLAN_ROOT=Path(__file__).resolve().parent
TASK_ROOT=PLAN_ROOT.parent


def read(p):return json.loads(p.read_text(encoding="utf-8-sig"))
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()



def compatible_final_gate(g,b):
    return isinstance(g,dict) and g.get('status')=='FINAL888_PUBLIC_FUNCTIONAL_PASS' and g.get('exit_code')==0 and g.get('all_10_suites_passed') is True and g.get('source_zip_sha256')==b['source_zip_sha256'] and g.get('binaries',{}).get('gateway.exe')==b['binary_sha256'] and g.get('binaries',{}).get('mock-backend.exe')==b['mock_binary_sha256'] and g.get('source_all888_post_exact') is True and g.get('two_binaries_post_exact') is True and g.get('all_resource_handles_terminal') is True

def main():
    p=argparse.ArgumentParser();p.add_argument("--execute",action="store_true");p.add_argument("--ticket",type=Path);p.add_argument("--phase",choices=["pilot4","confirm8"],default="pilot4");p.add_argument("--name",default="v12-pilot4-01");a=p.parse_args()
    assert Path(a.name).name==a.name and a.name not in (".","..")
    assert a.name.startswith("v12-"+a.phase+"-"),"batch name must identify its authorized phase"
    files=read(PLAN_ROOT/"FILES-SHA256.json")
    for name,want in files.items():assert sha(PLAN_ROOT/name)==want,name
    plan=read(PLAN_ROOT/"PLAN.json");b=read(PLAN_ROOT/"BINDINGS.json")
    for field,key in [("source_zip","source_zip_sha256"),("gateway","binary_sha256"),("mock","mock_binary_sha256"),("qualification","qualification_sha256"),("source_map","source_map_sha256"),("original_pool","original_pool_sha256")]:assert sha(Path(b[field]))==b[key],field
    gate_path=Path(b['final_E2E_receipt'])
    try:gate=read(gate_path)
    except (OSError,ValueError):gate=None
    gate_pass=compatible_final_gate(gate,b)
    if gate_pass and b.get('final_E2E_receipt_sha256'):gate_pass=sha(gate_path)==b['final_E2E_receipt_sha256']
    if not a.execute:
        print(json.dumps(dict(state="BOUND_NOT_RUN",final_gate="PASS" if gate_pass else "PENDING_OR_INCOMPATIBLE",binary_sha256=b["binary_sha256"],phase=a.phase,order=plan["phases"][a.phase]["order"])))
        return
    assert gate_pass,"exact v12 final public gate and true cleanup must pass first"
    gate_sha256=sha(gate_path)
    assert a.ticket is not None,"explicit separate native ticket required"
    ticket=read(a.ticket);scopes=ticket["scope"] if isinstance(ticket["scope"],list) else [ticket["scope"]]
    assert ticket["state"]=="GRANTED" and "memo-native-"+a.name in scopes
    assert ticket.get("granted_by") or ticket.get("granted_by_thread")
    assert ticket.get("no_concurrent_heavy_jobs") is True or ticket.get("root_has_no_active_services") is True
    assert time.time()>=ticket.get("not_before_unix",0) and time.time()<=ticket.get("expires_unix",float("inf"))
    import psutil
    heavy={"go.exe","compile.exe","link.exe","gcc.exe","gateway.exe","mock-backend.exe","qdrant.exe","aiperf.exe","llama-server.exe"}
    assert not [q.info["pid"] for q in psutil.process_iter(["pid","name"]) if (q.info["name"] or "").lower() in heavy],"heavy process live; obtain actual return"
    for port in plan["runtime_ports"]:
        s=socket.socket()
        try:s.bind(("127.0.0.1",port))
        finally:s.close()
    claim=TASK_ROOT/(a.name+"-native-claim.json")
    with claim.open("x",encoding="utf-8") as stream:json.dump(dict(ticket=ticket,claimed_unix=time.time(),plan_sha256=sha(PLAN_ROOT/"PLAN.json"),final_gate_sha256=gate_sha256),stream,indent=2)
    env=dict(os.environ,MEMO_CHECK_RECEIPT=str(PLAN_ROOT/"BINDINGS.json"),MEMO_GATEWAY=b["gateway"],MEMO_MOCK=b["mock"],MEMO_PLAN_FILE=str(PLAN_ROOT/"PLAN.json"),MEMO_PHASE=a.phase,MEMO_NATIVE_TICKET=str(a.ticket.resolve()),MEMO_CPU_PROFILE="0",PYTHONDONTWRITEBYTECODE="1")
    command=[sys.executable,"-B",str(PLAN_ROOT/"support/driver.py"),a.name,"--partition","full","--policies",",".join(plan["phases"][a.phase]["order"])]
    log=TASK_ROOT/(a.name+"-driver.log");began=time.time()
    with log.open("xb") as stream:result=subprocess.run(command,cwd=TASK_ROOT,env=env,stdout=stream,stderr=subprocess.STDOUT,creationflags=subprocess.CREATE_NO_WINDOW)
    (TASK_ROOT/(a.name+"-native-receipt.json")).write_text(json.dumps(dict(command=command,exit_code=result.returncode,start_unix=began,end_unix=time.time(),ticket_sha256=sha(a.ticket),plan_sha256=sha(PLAN_ROOT/"PLAN.json"),binary_sha256=b["binary_sha256"],final_gate_sha256=gate_sha256,log_sha256=sha(log)),indent=2),encoding="utf-8")
    raise SystemExit(result.returncode)


if __name__=="__main__":main()
