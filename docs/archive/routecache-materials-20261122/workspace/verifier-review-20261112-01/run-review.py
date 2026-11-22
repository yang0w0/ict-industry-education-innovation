import datetime as dt
import hashlib
import json
import os
from pathlib import Path
import subprocess
import time

out=Path(__file__).resolve().parent
root=out.parent/'routecache-final-engineering-20261106'
audit=out.parent/'routecache-audit-opt-20261111-01'
go=audit/'toolchain/go/bin/go.exe'
overlay=out/'overlay.json'
with overlay.open('x',encoding='utf-8') as f:json.dump({'Replace':{str(root/'internal/cache/zz_external_verifier_review_test.go'):str(out/'external_contract_test.go')}},f)
paths=[root/'internal/cache'/name for name in ('semantic_reuse_verifier.go','semantic_reuse_verifier_http.go','semantic_reuse_verifier_test.go')]
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
before={str(p):sha(p) for p in paths}
env=os.environ.copy();env.update(GOTOOLCHAIN='local',GOENV='off',GOWORK='off',CGO_ENABLED='0',GOMAXPROCS='4',GOCACHE=str(audit/'gocache'),GOTMPDIR=str(audit/'tmp'))
commands=[('submitted-tests',[str(go),'test','-p=1','-mod=readonly','./internal/cache','-run','^TestSemanticReuse','-count=1','-v']),
    ('independent-contract-tests',[str(go),'test','-p=1','-mod=readonly','-overlay',str(overlay),'./internal/cache','-run','^TestExternalVerifier','-count=1','-v'])]
results=[]
for name,cmd in commands:
    start=time.monotonic()
    with (out/(name+'.log')).open('xb') as f:r=subprocess.run(cmd,cwd=root,env=env,stdout=f,stderr=subprocess.STDOUT)
    result=dict(name=name,command=cmd,exit_code=r.returncode,seconds=time.monotonic()-start,log=str(out/(name+'.log')))
    results.append(result);print(json.dumps(result),flush=True)
after={str(p):sha(p) for p in paths}
value=dict(at_utc=dt.datetime.now(dt.timezone.utc).isoformat(),results=results,source_before=before,source_after=after,source_unchanged=before==after,
    scope='Read-only production review; external overlay, local httptest and no real model/network API. Failed independent assertions retained as findings.')
with (out/'validation.json').open('x',encoding='utf-8') as f:json.dump(value,f,indent=2)
print(json.dumps(dict(source_unchanged=before==after,receipt=str(out/'validation.json'))))
