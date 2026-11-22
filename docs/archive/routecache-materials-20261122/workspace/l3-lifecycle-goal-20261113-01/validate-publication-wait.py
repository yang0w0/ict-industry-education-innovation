"""Validate and seal guard isolation plus bounded publication waiting."""
import json
import os
from pathlib import Path
import subprocess
import sys
import time
import benchlib as b

b.require_no_parallel_jobs()

RUN = Path(__file__).resolve().parent
SOURCE = RUN.parent / 'routecache-final-engineering-20261106'
label=sys.argv[1] if len(sys.argv)>1 else 'publication-wait-validation-01'
version=sys.argv[2] if len(sys.argv)>2 else 'v6-publication-wait'
checks=sys.argv[3] if len(sys.argv)>3 else 'checks-11'
race=sys.argv[4] if len(sys.argv)>4 else 'race-lifecycle-06'
OUT = RUN / label
OUT.mkdir(exist_ok=False)
peer = RUN.parent / 'routecache-origin-routing-goal-20261113-01/performance-window.json'
assert json.loads(peer.read_text(encoding='utf-8'))['state'] == 'RELEASED'
goroot = Path(subprocess.check_output([str(RUN.parent/'tools/go127/bin/go.exe'), 'env', 'GOROOT'], cwd=SOURCE, text=True).strip())
temporary = Path(RUN.anchor) / 'routecache-lifecycle-temp-20261113-01'
env = dict(os.environ, GOTOOLCHAIN='local', GOENV='off', GOWORK='off', GOROOT=str(goroot), CGO_ENABLED='0', GOMAXPROCS='4',
           GOTMPDIR=str(temporary), TEMP=str(temporary), TMP=str(temporary), PYTHONIOENCODING='utf-8')
go = str(goroot/'bin/go.exe')
window = RUN/'performance-window.json'
state = dict(state='ACTIVE', pid=os.getpid(), root=str(OUT), phase='publication wait checks/build/export', started_unix=time.time())
window.write_text(json.dumps(state, indent=2), encoding='utf-8')
steps = []
try:
    for name, cmd in [
        ('directed', [go, 'test', './internal/cache', './internal/config', './cmd/gateway', '-run', '^TestSemantic(AnswerGuard|Lifecycle|EvictionWaterline)', '-count=1', '-v']),
        ('api', [go, 'test', './internal/api', '-run', '^TestAnswerGuardHTTPAndSSEAdmission$', '-count=1', '-v']),
        ('full', [sys.executable, str(RUN/'run_checks.py'), checks]),
        ('race', [sys.executable, str(RUN/'run_race.py'), race]),
        ('build', [go, 'build', '-trimpath', '-ldflags', '-X main.version=l3-lifecycle-goal-20261113-'+version, '-o', str(RUN/'gateway.exe'), './cmd/gateway']),
        ('qualify', [sys.executable, str(RUN/'qualify.py'), version, checks, race+'.json']),
        ('export', [sys.executable, str(RUN/'export_handoff.py'), version]),
    ]:
        print(name+': starting', flush=True)
        began = time.monotonic()
        with (OUT/(name+'.log')).open('xb') as log:
            result = subprocess.run(cmd, cwd=SOURCE, env=env, stdout=log, stderr=subprocess.STDOUT, creationflags=subprocess.CREATE_NO_WINDOW)
        steps.append(dict(name=name, command=cmd, exit_code=result.returncode, seconds=time.monotonic()-began))
        (OUT/'results.json').write_text(json.dumps(steps, indent=2), encoding='utf-8')
        print(json.dumps(steps[-1]), flush=True)
        if result.returncode:
            print((OUT/(name+'.log')).read_text(encoding='utf-8', errors='replace')[-7000:], flush=True)
            raise RuntimeError(name+' failed')
    (OUT/'COMPLETE.json').write_text(json.dumps(dict(passed=True)), encoding='utf-8')
finally:
    state.update(state='RELEASED', released_unix=time.time(), driver_steps_terminal=True)
    window.write_text(json.dumps(state, indent=2), encoding='utf-8')
