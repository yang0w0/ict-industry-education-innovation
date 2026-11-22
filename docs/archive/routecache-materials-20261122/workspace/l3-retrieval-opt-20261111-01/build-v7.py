"""Narrow V7 integration checks after the M8 owner's tests and independent review."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import time

out=Path(__file__).resolve().parent;epoch=out/'epoch-v7'
root=out.parent/'routecache-final-engineering-20261106';audit=out.parent/'routecache-audit-opt-20261111-01'
parser=argparse.ArgumentParser();parser.add_argument('--attempt',required=True);args=parser.parse_args();assert args.attempt.isalnum()
go=audit/'toolchain/go/bin/go.exe';env=os.environ.copy()
env.update(GOTOOLCHAIN='local',GOENV='off',GOWORK='off',CGO_ENABLED='0',GOMAXPROCS='4',
    GOCACHE=str(audit/'gocache'),GOTMPDIR=str(audit/'tmp'))
binary=out/'bin/candidate-v7-gateway.exe'
assert not binary.exists(),'new reader binary must not overwrite an earlier candidate'
commands=[['run','./tools/structurecheck','-root',str(root)],
    ['build','-p','1','-mod=readonly','-trimpath','-ldflags=-X main.version=l3-retrieval-opt-v7-20261112','-o',str(binary),'./cmd/gateway']]
receipt=[];logpath=epoch/('build-'+args.attempt+'.log');receiptpath=epoch/('build-'+args.attempt+'.json')
assert not receiptpath.exists()
with logpath.open('x',encoding='utf-8') as log:
    for command in commands:
        began=time.monotonic();result=subprocess.run([str(go),*command],cwd=root,env=env,stdout=log,stderr=subprocess.STDOUT)
        receipt.append(dict(command=[str(go),*command],exit_code=result.returncode,seconds=time.monotonic()-began))
        print(json.dumps(receipt[-1]),flush=True)
        if result.returncode:break
if not receipt[-1]['exit_code']:receipt.append(dict(binary=str(binary),sha256=hashlib.sha256(binary.read_bytes()).hexdigest()))
with receiptpath.open('x',encoding='utf-8') as stream:json.dump(receipt,stream,indent=2)
raise SystemExit(1 if any(row.get('exit_code',0) for row in receipt) else 0)
