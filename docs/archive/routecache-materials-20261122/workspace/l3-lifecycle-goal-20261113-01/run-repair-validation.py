"""Keep one owned window for the repair checks, API probe and matched service run."""
import json
import os
from pathlib import Path
import subprocess
import sys
import time
import traceback

import benchlib as b

iteration=sys.argv[1] if len(sys.argv)>1 else '01'
assert iteration in ('01','02')
root=b.ROOT/('repair-validation-'+iteration)
root.mkdir(exist_ok=False)
peer=b.ROOT.parent/'routecache-origin-routing-goal-20261113-01/performance-window.json'
assert not peer.exists() or b.a.read(peer).get('state')=='RELEASED'
window_path=b.ROOT/'performance-window.json'
window=dict(state='ACTIVE',pid=os.getpid(),root=str(root),started_unix=time.time(),phase='repair checks/probe/paired service')
window_path.write_text(json.dumps(window,indent=2),encoding='utf-8')
source=b.ROOT.parent/'routecache-final-engineering-20261106'
goroot=Path(subprocess.check_output([str(b.ROOT.parent/'tools/go127/bin/go.exe'),'env','GOROOT'],cwd=source,text=True).strip())
go=str(goroot/'bin/go.exe')
env=dict(os.environ,GOTOOLCHAIN='local',GOROOT=str(goroot),CGO_ENABLED='0',GOMAXPROCS='4',PYTHONIOENCODING='utf-8')
temporary=Path(b.ROOT.anchor)/'routecache-lifecycle-temp-20261113-01'
env.update(TEMP=str(temporary),TMP=str(temporary),GOTMPDIR=str(temporary))
steps=[
 ('directed',[go,'test','./internal/cache','-run','^TestSemantic(Lifecycle|RPCCounters)','-count=1']),
 ('full-checks',[sys.executable,str(b.ROOT/'run_checks.py'),'checks-07']),
 ('race',[sys.executable,str(b.ROOT/'run_race.py'),'race-lifecycle-03']),
 ('private-probe',[sys.executable,str(b.ROOT/'probe_heat_batches.py'),'heat-batch-probe-01']),
 ('build',[go,'build','-trimpath','-ldflags','-X main.version=l3-lifecycle-goal-20261113-repair','-o',str(b.ROOT/'gateway.exe'),'./cmd/gateway']),
 ('qualify',[sys.executable,str(b.ROOT/'qualify.py'),'v3-heat-repair','checks-07','race-lifecycle-03.json']),
 ('service',[sys.executable,str(b.ROOT/'run_service.py'),'screen-retention-02','--policies','G0,retention,retention,G0','--partition','tuning','--batch-size','16']),
]
if iteration=='02':
    steps=[
        ('directed',[go,'test','./internal/cache','./internal/config','-run','^TestSemantic(Lifecycle|RPCCounters)','-count=1']),
        ('full-checks',[sys.executable,str(b.ROOT/'run_checks.py'),'checks-08']),
        ('race',[sys.executable,str(b.ROOT/'run_race.py'),'race-lifecycle-04']),
        ('build',[go,'build','-trimpath','-ldflags','-X main.version=l3-lifecycle-goal-20261113-admission','-o',str(b.ROOT/'gateway.exe'),'./cmd/gateway']),
        ('qualify',[sys.executable,str(b.ROOT/'qualify.py'),'v4-admission-budget','checks-08','race-lifecycle-04.json']),
        ('service',[sys.executable,str(b.ROOT/'run_service.py'),'screen-retention-03','--policies','G0,retention','--partition','tuning','--batch-size','16']),
    ]
receipts=[]
try:
    for name,command in steps:
        start=time.monotonic()
        print(name+': starting',flush=True)
        with (root/(name+'.log')).open('xb') as log:
            result=subprocess.run(command,cwd=source,env=env,stdout=log,stderr=subprocess.STDOUT)
        receipts.append(dict(step=name,command=command,exit_code=result.returncode,seconds=time.monotonic()-start))
        (root/'steps.json').write_text(json.dumps(receipts,indent=2),encoding='utf-8')
        print(json.dumps(receipts[-1]),flush=True)
        if result.returncode:
            print((root/(name+'.log')).read_text(encoding='utf-8',errors='replace')[-4000:],flush=True)
            raise RuntimeError(name+' failed; retained all evidence')
    b.save(root/'COMPLETE.json',dict(passed=True,steps=len(receipts)))
except BaseException as error:
    b.save(root/'FAILED.json',dict(error=str(error),traceback=traceback.format_exc()))
    raise
finally:
    window.update(state='RELEASED',released_unix=time.time(),driver_steps_terminal=True)
    window_path.write_text(json.dumps(window,indent=2),encoding='utf-8')
