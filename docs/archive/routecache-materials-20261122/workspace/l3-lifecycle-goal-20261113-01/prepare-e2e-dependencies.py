"""Install SDK test-only wheels into an isolated target when the window is free."""
import json
import os
import shutil
from pathlib import Path
import subprocess
import sys
import time
import benchlib as b

b.require_no_parallel_jobs()
assert b.a.read(b.ROOT.parent/'routecache-origin-routing-goal-20261113-01/performance-window.json')['state']=='RELEASED'
assert b.a.read(b.ROOT/'performance-window.json')['state']=='RELEASED'
out=b.ROOT/(sys.argv[1] if len(sys.argv)>1 else 'e2e-dependencies-01')
out.mkdir(exist_ok=False)
python=b.a.AIPERF.parent/'python.exe'
uv=shutil.which('uv')
assert uv,'uv CLI required for the verified Python3.12 test interpreter'
cmd=[uv,'pip','install','--python',str(python),'--target',str(out/'packages'),'--only-binary',':all:',
     '--cache-dir',str(out/'uv-cache'),'openai==1.109.1']
began=time.monotonic()
window=b.ROOT/'performance-window.json'
state=dict(state='ACTIVE',pid=os.getpid(),root=str(out),phase='isolated SDK dependency preparation; no services',started_unix=time.time())
window.write_text(json.dumps(state,indent=2),encoding='utf-8')
try:
    with (out/'install.log').open('xb') as log:
        result=subprocess.run(cmd,stdout=log,stderr=subprocess.STDOUT,creationflags=subprocess.CREATE_NO_WINDOW)
    b.save(out/'RESULT.json',dict(command=cmd,exit_code=result.returncode,seconds=time.monotonic()-began,python=str(python)))
    assert result.returncode==0,(out/'install.log').read_text(encoding='utf-8',errors='replace')[-2000:]
    env=dict(os.environ,PYTHONPATH=str(out/'packages'),PYTHONIOENCODING='utf-8')
    cmd=[str(python),'-c',"import openai,importlib.metadata,json; print(json.dumps({'openai':openai.__version__,'versions':{d.metadata['Name']:d.version for d in importlib.metadata.distributions(path=[__import__('os').environ['PYTHONPATH']])}}))"]
    installed=json.loads(subprocess.check_output(cmd,env=env,text=True))
    b.save(out/'VERSIONS.json',installed)
    (b.ROOT/'CURRENT-E2E-DEPENDENCIES.json').write_text(json.dumps(dict(packages=str(out/'packages'),
        versions_sha256=b.a.sha(out/'VERSIONS.json'),versions_path=str(out/'VERSIONS.json'),python=str(python)),indent=2),encoding='utf-8')
    print(json.dumps(installed))
finally:
    state.update(state='RELEASED',released_unix=time.time(),all_owned_services_stopped=True)
    window.write_text(json.dumps(state,indent=2),encoding='utf-8')
