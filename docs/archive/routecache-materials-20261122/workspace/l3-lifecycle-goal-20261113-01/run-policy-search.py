"""Run the opt-in production-policy screen with structured native arguments."""
import json
import hashlib
import os
from pathlib import Path
import subprocess
import sys
import time

RUN=Path(__file__).resolve().parent
folder=RUN/(sys.argv[1] if len(sys.argv)>1 else 'search/coarse-01')
executable=RUN/(sys.argv[2] if len(sys.argv)>2 else 'policy-search.exe')
command=[str(executable),'-test.run=^TestSemanticEvictionSearch$','-test.v=true','-test.timeout=15m']
env=dict(os.environ,MAAS_GATEWAY_LIFECYCLE_SEARCH='1',MAAS_GATEWAY_ARTIFACTS_ROOT=str(folder),GOMAXPROCS='4')
began=time.monotonic()
with (folder/'run-console.log').open('xb') as log:
    result=subprocess.run(command,cwd=RUN.parent/'routecache-final-engineering-20261106',env=env,stdout=log,stderr=subprocess.STDOUT)
receipt=dict(command=command,exit_code=result.returncode,seconds=time.monotonic()-began,
    executable_sha256=hashlib.sha256(executable.read_bytes()).hexdigest(),
    spec_sha256=hashlib.sha256((folder/'spec.json').read_bytes()).hexdigest())
(folder/'execution.json').write_text(json.dumps(receipt,indent=2),encoding='utf-8')
print(json.dumps(receipt),flush=True)
print((folder/'run-console.log').read_text(encoding='utf-8',errors='replace')[-4000:],flush=True)
sys.exit(result.returncode)
