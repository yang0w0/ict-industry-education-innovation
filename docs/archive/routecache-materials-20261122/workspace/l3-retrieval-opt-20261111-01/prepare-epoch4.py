"""Prepare real native additions and integration checks before query timing."""
from concurrent.futures import ThreadPoolExecutor
import subprocess
import sys
import time
import harness as h

commands=[('native-append-v4',['append_native_v4.py']),('integration-v4',['build_validate.py','full'])]
def execute(item):
    name,args=item;began=time.time()
    with (h.OUT/(name+'-console.log')).open('x',encoding='utf-8') as log:
        child=subprocess.run([sys.executable,*args],cwd=h.OUT,stdout=log,stderr=subprocess.STDOUT)
    return dict(stage=name,exit_code=child.returncode,seconds=time.time()-began)
with ThreadPoolExecutor(max_workers=2) as pool:results=list(pool.map(execute,commands))
h.save(h.OUT/'prepare-v4-receipt.json',dict(results=results,all_checks_pass=all(r['exit_code']==0 for r in results)))
if any(r['exit_code'] for r in results):raise SystemExit(1)
