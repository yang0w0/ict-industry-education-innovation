"""Own one short coordinated window for the cache-answer repair tests."""
import json
import os
from pathlib import Path
import subprocess
import sys
import time
import traceback

import benchlib as b

label=sys.argv[1] if len(sys.argv)>1 else 'answer-guard-checks-01'
root=b.ROOT/label
root.mkdir(exist_ok=False)
peer=b.ROOT.parent/'routecache-origin-routing-goal-20261113-01/performance-window.json'
assert not peer.exists() or b.a.read(peer).get('state')=='RELEASED'
window=b.ROOT/'performance-window.json'
record=dict(state='ACTIVE',pid=os.getpid(),root=str(root),started_unix=time.time(),phase='answer-guard checks; no performance run')
window.write_text(json.dumps(record,indent=2),encoding='utf-8')
source=b.ROOT.parent/'routecache-final-engineering-20261106'
goroot=Path(subprocess.check_output([str(b.ROOT.parent/'tools/go127/bin/go.exe'),'env','GOROOT'],cwd=source,text=True).strip())
env=dict(os.environ,GOTOOLCHAIN='local',GOROOT=str(goroot),CGO_ENABLED='0',GOMAXPROCS='4',PYTHONIOENCODING='utf-8')
temporary=Path(b.ROOT.anchor)/'routecache-lifecycle-temp-20261113-01'
env.update(TEMP=str(temporary),TMP=str(temporary),GOTMPDIR=str(temporary))
commands=[('directed',[str(goroot/'bin/go.exe'),'test','./internal/cache','./internal/config','-run','^TestSemanticAnswerGuard','-count=1','-v'])]
commands.append(('api',[str(goroot/'bin/go.exe'),'test','./internal/api','-run','^TestAnswerGuardHTTPAndSSEAdmission$','-count=1','-v']))
if len(sys.argv)>2 and sys.argv[2]=='--full':
    commands.append(('full',[sys.executable,str(b.ROOT/'run_checks.py'),sys.argv[3] if len(sys.argv)>3 else 'checks-09']))
results=[]
try:
    for name,command in commands:
        start=time.monotonic()
        with (root/(name+'.log')).open('xb') as stream:
            result=subprocess.run(command,cwd=source,env=env,stdout=stream,stderr=subprocess.STDOUT)
        results.append(dict(name=name,command=command,exit_code=result.returncode,seconds=time.monotonic()-start))
        (root/'results.json').write_text(json.dumps(results,indent=2),encoding='utf-8')
        print(json.dumps(results[-1]),flush=True)
        print((root/(name+'.log')).read_text(encoding='utf-8',errors='replace')[-5000:],flush=True)
        if result.returncode:raise RuntimeError(name+' failed')
    b.save(root/'COMPLETE.json',dict(passed=True))
except BaseException as error:
    b.save(root/'FAILED.json',dict(error=str(error),traceback=traceback.format_exc()))
    raise
finally:
    record.update(state='RELEASED',released_unix=time.time(),driver_steps_terminal=True)
    window.write_text(json.dumps(record,indent=2),encoding='utf-8')
