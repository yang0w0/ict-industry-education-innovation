"""Run the authorized source checks and preserve each original log."""
import datetime as dt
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
parser=argparse.ArgumentParser();parser.add_argument('label',nargs='?',default='checks-04');parser.add_argument('--source');parser.add_argument('--structure-root');args=parser.parse_args()
ROOT=Path(args.source).resolve() if args.source else RUN.parent/'routecache-final-engineering-20261106'
structure_root=Path(args.structure_root).resolve() if args.structure_root else ROOT
bootstrap=RUN.parent/'tools/go127/bin/go.exe'
GO=Path(subprocess.check_output([str(bootstrap),'env','GOROOT'],cwd=ROOT,text=True).strip())/'bin/go.exe'
CHECKS=RUN/args.label
CHECKS.mkdir(exist_ok=False)
env=dict(os.environ,GOTOOLCHAIN='local',GOENV='off',GOWORK='off',CGO_ENABLED='0',GOMAXPROCS='4')
temporary=Path(RUN.anchor)/'routecache-lifecycle-temp-20261113-01'
temporary.mkdir(exist_ok=True)
env.update(GOTMPDIR=str(temporary),TEMP=str(temporary),TMP=str(temporary))
results=[]
for name,arguments in [
    ('test-all',['test','./...','-count=1']),
    ('build-all',['build','./...']),
    ('structure',['run','./tools/structurecheck','-root',str(structure_root)]),
]:
    print(f'{name}: starting',flush=True)
    began=time.monotonic()
    with (CHECKS/(name+'.log')).open('xb') as output:
        result=subprocess.run([str(GO),*arguments],cwd=ROOT,env=env,stdout=output,stderr=subprocess.STDOUT,
                              creationflags=subprocess.CREATE_NO_WINDOW)
    results.append(dict(name=name,exit_code=result.returncode,seconds=time.monotonic()-began))
    (CHECKS/'results.json').write_text(json.dumps(results,indent=2),encoding='utf-8')
    print(json.dumps(results[-1]),flush=True)
    if result.returncode:
        print((CHECKS/(name+'.log')).read_text(encoding='utf-8',errors='replace')[-12000:],flush=True)
        sys.exit(result.returncode)
print('all checks passed',flush=True)
