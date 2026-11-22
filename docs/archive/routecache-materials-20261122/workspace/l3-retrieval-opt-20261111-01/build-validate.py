"""Build and narrow validation with the audit's pinned Go toolchain."""
import json
import os
from pathlib import Path
import subprocess
import sys
import time
import hashlib

out=Path(__file__).resolve().parent
root=out.parent/'routecache-final-engineering-20261106'
audit=out.parent/'routecache-audit-opt-20261111-01'
go=audit/'toolchain/go/bin/go.exe'
env=os.environ.copy();env.update(GOTOOLCHAIN='local',GOENV='off',GOWORK='off',
    GOCACHE=str(audit/'gocache'),GOTMPDIR=str(audit/'tmp'),CGO_ENABLED='0',GOMAXPROCS='4')
mode=sys.argv[1] if len(sys.argv)>1 else 'build'
commands={
    'build':[['test','-p','1','-mod=readonly','./internal/config','./cmd/gateway','-count=1'],
             ['build','-mod=readonly','-trimpath','-ldflags=-X main.version=l3-retrieval-opt-20261111','-o',str(out/'bin/candidate-gateway.exe'),'./cmd/gateway']],
    'full':[['test','-p','1','-mod=readonly','./...','-count=1'],['vet','-p','1','-mod=readonly','./...'],
            ['build','-p','1','-mod=readonly','./...'],['run','./tools/structurecheck','-root',str(root)]],
}[mode]
receipt=[]
with (out/(mode+'-validation.log')).open('w',encoding='utf-8') as log:
    for args in commands:
        began=time.time();process=subprocess.run([str(go),*args],cwd=root,env=env,stdout=log,stderr=subprocess.STDOUT)
        receipt.append(dict(command=[str(go),*args],exit_code=process.returncode,seconds=time.time()-began))
        print(json.dumps(receipt[-1]),flush=True)
        if process.returncode:break
if mode=='build' and not receipt[-1]['exit_code']:
    path=out/'bin/candidate-gateway.exe'
    receipt.append(dict(binary=str(path),sha256=hashlib.sha256(path.read_bytes()).hexdigest()))
(out/(mode+'-validation.json')).write_text(json.dumps(receipt,indent=2),encoding='utf-8')
if any(item.get('exit_code',0) for item in receipt):raise SystemExit(1)
