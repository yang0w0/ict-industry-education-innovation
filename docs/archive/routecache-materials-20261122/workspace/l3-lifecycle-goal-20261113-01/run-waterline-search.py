"""Run a fresh model screen; preserve every pre-waterline result and binary."""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import time

import benchlib as b

b.require_no_parallel_jobs()
source=b.ROOT.parent/'routecache-final-engineering-20261106'
qualified=b.a.read(b.ROOT/'qualified/v7-waterline/QUALIFIED.json')
assert all(b.a.sha(source/n)==h for n,h in qualified['source_sha256'].items() if n.endswith('.go'))
assert b.a.read(b.ROOT.parent/'routecache-origin-routing-goal-20261113-01/performance-window.json')['state']=='RELEASED'
assert b.a.read(b.ROOT/'performance-window.json')['state']=='RELEASED'
out=b.ROOT/'waterline-search-01'
out.mkdir(exist_ok=False)
folder=b.ROOT/'search/coarse-04'
folder.mkdir(exist_ok=False)
spec=b.a.read(b.ROOT/'search/coarse-03/spec.json')
spec.update(phase='coarse-v7-persistent-H-to-L',parent_spec_sha256=b.a.sha(b.ROOT/'search/coarse-03/spec.json'),
    qualified_source_zip_sha256=qualified['source_zip_sha256'],qualified_version='v7-waterline',
    semantics='H activates cleanup across bounded maintenance cycles until L; per-cycle fixed eligible denominator D; no predicted latency/CPU/RPC')
b.save(folder/'spec.json',spec)
go_root=Path(subprocess.check_output([str(b.ROOT.parent/'tools/go127/bin/go.exe'),'env','GOROOT'],cwd=source,text=True).strip())
temporary=Path(b.ROOT.anchor)/'routecache-lifecycle-temp-20261113-01'
env=dict(os.environ,GOTOOLCHAIN='local',GOENV='off',GOWORK='off',GOROOT=str(go_root),CGO_ENABLED='0',GOMAXPROCS='4',
    TEMP=str(temporary),TMP=str(temporary),GOTMPDIR=str(temporary),PYTHONIOENCODING='utf-8')
window=b.ROOT/'performance-window.json'
state=dict(state='ACTIVE',pid=os.getpid(),root=str(out),phase='v7 fresh metadata-only screens; no services',started_unix=time.time())
window.write_text(json.dumps(state,indent=2),encoding='utf-8')
steps=[]
try:
    commands=[
        ('build',[str(go_root/'bin/go.exe'),'test','-c','-trimpath','-o',str(b.ROOT/'policy-search-v7.exe'),'./internal/cache']),
        ('coarse',[sys.executable,str(b.ROOT/'run_policy_search.py'),'search/coarse-04','policy-search-v7.exe']),
        ('analyze-coarse',[sys.executable,str(b.ROOT/'analyze_search.py'),'search/coarse-04','search/refine-03']),
        ('refine',[sys.executable,str(b.ROOT/'run_policy_search.py'),'search/refine-03','policy-search-v7.exe']),
        ('analyze-refine',[sys.executable,str(b.ROOT/'analyze_search.py'),'search/refine-03','--no-refine']),
        ('prepare-fine',[sys.executable,str(b.ROOT/'prepare_refine.py'),'search/refine-03','search/fine-04']),
        ('fine',[sys.executable,str(b.ROOT/'run_policy_search.py'),'search/fine-04','policy-search-v7.exe']),
        ('analyze-fine',[sys.executable,str(b.ROOT/'analyze_search.py'),'search/fine-04','--no-refine']),
    ]
    for name,command in commands:
        print(name+': starting',flush=True)
        began=time.monotonic()
        with (out/(name+'.log')).open('xb') as log:
            result=subprocess.run(command,cwd=source,env=env,stdout=log,stderr=subprocess.STDOUT,creationflags=subprocess.CREATE_NO_WINDOW)
        steps.append(dict(name=name,command=command,exit_code=result.returncode,seconds=time.monotonic()-began))
        (out/'results.json').write_text(json.dumps(steps,indent=2),encoding='utf-8')
        print(json.dumps(steps[-1]),flush=True)
        if result.returncode:
            print((out/(name+'.log')).read_text(encoding='utf-8',errors='replace')[-2500:],flush=True)
            raise RuntimeError(name+' failed')
    b.save(out/'COMPLETE.json',dict(passed=True,evidence='metadata replay only',native_performance='NOT_RUN',
        search_binary_sha256=b.a.sha(b.ROOT/'policy-search-v7.exe'),qualified_source_zip_sha256=qualified['source_zip_sha256']))
finally:
    state.update(state='RELEASED',released_unix=time.time(),all_driver_steps_terminal=True)
    window.write_text(json.dumps(state,indent=2),encoding='utf-8')
