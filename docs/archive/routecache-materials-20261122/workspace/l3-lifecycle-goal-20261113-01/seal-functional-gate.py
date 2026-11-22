"""Seal a test-only repair; prove every Go/go.mod/go.sum byte remains v7."""
import json
import os
from pathlib import Path
import subprocess
import sys
import time
import benchlib as b

b.require_no_parallel_jobs()
source=b.ROOT.parent/'routecache-final-engineering-20261106'
prior=b.a.read(b.ROOT/'qualified/v7-waterline/QUALIFIED.json')
delta={n:b.a.sha(source/n) for n,h in prior['source_sha256'].items() if b.a.sha(source/n)!=h}
assert set(delta)=={'tests/p1-routing.ps1','docs/interfaces/tests.md'},delta
assert b.a.sha(b.ROOT/'gateway.exe')==prior['binary_sha256']
assert b.a.read(b.ROOT/'performance-window.json')['state']=='RELEASED'
assert b.a.read(b.ROOT.parent/'routecache-origin-routing-goal-20261113-01/performance-window.json')['state']=='RELEASED'
label=sys.argv[1] if len(sys.argv)>1 else 'functional-test-fix-validation-01'
version=sys.argv[2] if len(sys.argv)>2 else 'v7-functional-gate'
out=b.ROOT/label
out.mkdir(exist_ok=False)
goroot=Path(subprocess.check_output([str(b.ROOT.parent/'tools/go127/bin/go.exe'),'env','GOROOT'],cwd=source,text=True).strip())
env=dict(os.environ,GOTOOLCHAIN='local',GOENV='off',GOWORK='off',GOROOT=str(goroot),CGO_ENABLED='0',GOMAXPROCS='4',PYTHONIOENCODING='utf-8')
temporary=Path(b.ROOT.anchor)/'routecache-lifecycle-temp-20261113-01'
env.update(TEMP=str(temporary),TMP=str(temporary),GOTMPDIR=str(temporary))
syntax=out/'parse.ps1'
syntax.write_text('param([string]$Path)\n$tokens=$null\n$errors=$null\n[System.Management.Automation.Language.Parser]::ParseFile($Path,[ref]$tokens,[ref]$errors) | Out-Null\nif ($errors.Count -gt 0) { $errors | Write-Output; exit 1 }\nWrite-Output "PowerShell syntax OK"\n',encoding='utf-8')
window=b.ROOT/'performance-window.json'
state=dict(state='ACTIVE',pid=os.getpid(),root=str(out),phase='test-only P1 correction structure/parse/export',started_unix=time.time())
window.write_text(json.dumps(state,indent=2),encoding='utf-8')
steps=[]
try:
    for name,cmd in [
        ('structure',[str(goroot/'bin/go.exe'),'run','./tools/structurecheck','-root',str(source)]),
        ('parse',['pwsh','-NoProfile','-File',str(syntax),str(source/'tests/p1-routing.ps1')]),
        ('qualify',[sys.executable,str(b.ROOT/'qualify.py'),version,'checks-12','race-lifecycle-07.json']),
        ('export',[sys.executable,str(b.ROOT/'export_handoff.py'),version]),
    ]:
        began=time.monotonic()
        with (out/(name+'.log')).open('xb') as log:result=subprocess.run(cmd,cwd=source,env=env,stdout=log,stderr=subprocess.STDOUT,creationflags=subprocess.CREATE_NO_WINDOW)
        steps.append(dict(name=name,command=cmd,exit_code=result.returncode,seconds=time.monotonic()-began))
        (out/'results.json').write_text(json.dumps(steps,indent=2),encoding='utf-8')
        print(json.dumps(steps[-1]),flush=True)
        if result.returncode:
            print((out/(name+'.log')).read_text(encoding='utf-8',errors='replace')[-2000:],flush=True)
            raise RuntimeError(name+' failed')
    b.save(out/'PROVENANCE.json',dict(passed=True,Go_and_module_bytes_unchanged_from_v7=True,
        binary_sha256=prior['binary_sha256'],non_Go_delta=delta,
        native_checks='checks-12 and race-lifecycle-07; only two non-Go files changed afterwards',
        functional_suite_status='NOT_RUN after P1 repair'))
finally:
    state.update(state='RELEASED',released_unix=time.time(),all_driver_steps_terminal=True)
    window.write_text(json.dumps(state,indent=2),encoding='utf-8')
