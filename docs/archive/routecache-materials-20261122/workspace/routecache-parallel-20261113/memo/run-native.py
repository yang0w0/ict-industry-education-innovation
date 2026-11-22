"""Launch only a granted, fully prepared engineering memo comparison."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parent


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--ticket",type=Path,required=True)
    parser.add_argument("--checks",type=Path,required=True)
    parser.add_argument("--name",required=True)
    parser.add_argument("--profile-cpu",action="store_true")
    parser.add_argument("--phase",choices=["memo-only","Gref-combination"],default="memo-only")
    args=parser.parse_args()
    assert Path(args.name).name==args.name and args.name not in (".","..")
    ticket=json.loads(args.ticket.read_text(encoding="utf-8-sig"))
    scopes=ticket["scope"] if isinstance(ticket["scope"],list) else [ticket["scope"]]
    assert ticket["state"]=="GRANTED" and "memo-native-"+args.name in scopes
    assert ticket.get("granted_by") or ticket.get("granted_by_thread")
    assert ticket.get("no_concurrent_heavy_jobs") is True or ticket.get("root_has_no_active_services") is True
    assert time.time()>=ticket.get("not_before_unix",0) and time.time()<=ticket.get("expires_unix",float("inf"))
    receipt=args.checks.resolve()/"RECEIPT.json"
    checks=json.loads(receipt.read_text(encoding="utf-8-sig"))
    assert all(r["exit_code"]==0 for r in checks["results"])
    assert checks["race"]=="PASS"
    binary=args.checks.resolve()/"gateway.exe"
    assert sha(binary)==checks["binary_sha256"]
    source=ROOT/checks.get("source_directory","source")
    for path,want in checks["source_files"].items():assert sha(source/path)==want,path
    plan=json.loads((ROOT/"PROTOCOL.json").read_text(encoding="utf-8"))
    support=ROOT/plan["native_support"]
    frozen=json.loads((support/"FROZEN.json").read_text())
    for name,want in frozen["adapted"].items():assert sha(support/name)==want,name
    log=ROOT/(args.name+"-driver.log")
    env=dict(os.environ,MEMO_CHECK_RECEIPT=str(receipt),MEMO_GATEWAY=str(binary),MEMO_CPU_PROFILE="1" if args.profile_cpu else "0",MEMO_PHASE=args.phase,PYTHONDONTWRITEBYTECODE="1")
    began=time.time()
    command=[sys.executable,"-B",str(support/"driver.py"),args.name,"--partition","full","--policies",",".join(plan["phases"][args.phase]["order"])]
    with log.open("xb") as output:
        result=subprocess.run(command,cwd=ROOT,env=env,stdout=output,stderr=subprocess.STDOUT,creationflags=subprocess.CREATE_NO_WINDOW)
    (ROOT/(args.name+"-RECEIPT.json")).write_text(json.dumps(dict(ticket=ticket,command=command,exit_code=result.returncode,started_unix=began,end_unix=time.time(),binary_sha256=sha(binary),protocol_sha256=sha(ROOT/"PROTOCOL.json"),driver_sha256=sha(support/"driver.py"),log_sha256=sha(log),profile_cpu=args.profile_cpu),indent=2),encoding="utf-8")
    print(log.read_text(encoding="utf-8",errors="replace")[-12000:])
    raise SystemExit(result.returncode)


if __name__=="__main__":main()
