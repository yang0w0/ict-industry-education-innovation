"""Freeze the tested answer-guard candidate and byte-reproducible export."""
import json
import os
from pathlib import Path
import subprocess
import sys
import time

import benchlib as b

out=b.ROOT/'answer-guard-delivery-01'
out.mkdir(exist_ok=False)
peer=b.ROOT.parent/'routecache-origin-routing-goal-20261113-01/performance-window.json'
assert not peer.exists() or b.a.read(peer).get('state')=='RELEASED'
source=b.ROOT.parent/'routecache-final-engineering-20261106'
goroot=Path(subprocess.check_output([str(b.ROOT.parent/'tools/go127/bin/go.exe'),'env','GOROOT'],cwd=source,text=True).strip())
env=dict(os.environ,GOTOOLCHAIN='local',GOROOT=str(goroot),CGO_ENABLED='0',GOMAXPROCS='4',PYTHONIOENCODING='utf-8')
temporary=Path(b.ROOT.anchor)/'routecache-lifecycle-temp-20261113-01'
env.update(TEMP=str(temporary),TMP=str(temporary),GOTMPDIR=str(temporary))
window=b.ROOT/'performance-window.json'
state=dict(state='ACTIVE',pid=os.getpid(),root=str(out),phase='tested guard build/source export; no load',started_unix=time.time())
window.write_text(json.dumps(state,indent=2),encoding='utf-8')
steps=[]
try:
    for name,cmd in [
        ('build',[str(goroot/'bin/go.exe'),'build','-trimpath','-ldflags','-X main.version=l3-lifecycle-goal-20261113-answer-guard','-o',str(b.ROOT/'gateway.exe'),'./cmd/gateway']),
        ('qualify',[sys.executable,str(b.ROOT/'qualify.py'),'v5-answer-guard','checks-10','race-lifecycle-05.json']),
        ('export',[sys.executable,str(b.ROOT/'export_handoff.py'),'v5-answer-guard']),
    ]:
        print(name+': starting',flush=True)
        began=time.monotonic()
        with (out/(name+'.log')).open('xb') as log:result=subprocess.run(cmd,cwd=source,env=env,stdout=log,stderr=subprocess.STDOUT)
        steps.append(dict(name=name,command=cmd,exit_code=result.returncode,seconds=time.monotonic()-began))
        (out/'steps.json').write_text(json.dumps(steps,indent=2),encoding='utf-8')
        if result.returncode:
            print((out/(name+'.log')).read_text(encoding='utf-8',errors='replace')[-3000:],flush=True)
            raise RuntimeError(name+' failed')
        print(json.dumps(steps[-1]),flush=True)
    b.save(out/'COMPLETE.json',dict(passed=True))
finally:
    state.update(state='RELEASED',released_unix=time.time(),driver_steps_terminal=True)
    window.write_text(json.dumps(state,indent=2),encoding='utf-8')
