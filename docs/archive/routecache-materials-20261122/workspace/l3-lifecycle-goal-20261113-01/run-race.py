"""Target the new cancellation, heat and memo concurrency with the real race runtime."""
import json
import os
from pathlib import Path
import subprocess
import sys
import time
import argparse
import benchlib as b

RUN=Path(__file__).resolve().parent
b.require_no_parallel_jobs()
assert b.a.read(RUN.parent/'routecache-origin-routing-goal-20261113-01/performance-window.json')['state']=='RELEASED'
parser=argparse.ArgumentParser();parser.add_argument('label',nargs='?',default='race-lifecycle-01');parser.add_argument('--source');args=parser.parse_args()
label=args.label
ROOT=Path(args.source).resolve() if args.source else RUN.parent/'routecache-final-engineering-20261106'
bootstrap=RUN.parent/'tools/go127/bin/go.exe'
goroot=Path(subprocess.check_output([str(bootstrap),'env','GOROOT'],cwd=ROOT,text=True).strip())
gcc=Path(RUN.anchor)/'routecache-audit-gcc16-20261111'
temporary=Path(RUN.anchor)/'routecache-lifecycle-temp-20261113-01'
cache=temporary/'race-cache'
cache.mkdir(exist_ok=True)
env=dict(os.environ,GOTOOLCHAIN='local',GOENV='off',GOWORK='off',GOROOT=str(goroot),
    CGO_ENABLED='1',GOMAXPROCS='4',GOOS='windows',GOARCH='amd64',GOAMD64='v1',
    GOCACHE=str(cache),GOTMPDIR=str(temporary),TEMP=str(temporary),TMP=str(temporary),
    CC=str(gcc/'bin/gcc.exe').replace('\\','/')+' -B'+str(gcc/'lib/gcc/x86_64-w64-mingw32/16.2.0').replace('\\','/')+'/'
       +' -B'+str(gcc/'x86_64-w64-mingw32/lib').replace('\\','/')+'/',
    PATH=str(gcc/'bin')+os.pathsep+os.environ['PATH'])
command=[str(goroot/'bin/go.exe'),'test','-race','./internal/cache','./internal/api',
    '-run','^Test(GuardedIntegerReuse|DevelopmentGuard|AnswerClosure|Semantic(AnswerGuard|Lifecycle|QueryMemo|RPCCounters|EvictionProtection|EvictionCycle|EvictionEligible|EvictionWeight|EvictionWaterline|VectorWarmPaged|VectorWarmStops)|AnswerGuardHTTPAndSSEAdmission)',
    '-count=1','-timeout=5m',
    '-ldflags=-extldflags=-Wl,--disable-dynamicbase,--disable-high-entropy-va,--image-base,0x140000000']
began=time.monotonic()
with (RUN/(label+'.log')).open('xb') as log:
    result=subprocess.run(command,cwd=ROOT,env=env,stdout=log,stderr=subprocess.STDOUT)
receipt=dict(command=command,exit_code=result.returncode,seconds=time.monotonic()-began,go_root=str(goroot),gcc=str(gcc))
(RUN/(label+'.json')).write_text(json.dumps(receipt,indent=2),encoding='utf-8')
print(json.dumps(receipt),flush=True)
print((RUN/(label+'.log')).read_text(encoding='utf-8',errors='replace')[-12000:],flush=True)
sys.exit(result.returncode)
