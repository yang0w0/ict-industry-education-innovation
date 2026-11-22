"""Read-only production review via a separately authored Go overlay."""
import argparse
import datetime as dt
import json
import os
import subprocess
import time
import harness as h

parser=argparse.ArgumentParser();parser.add_argument('--attempt',required=True);args=parser.parse_args();assert args.attempt.isalnum()
folder=h.OUT/'epoch-v7/independent-safety-review';test=folder/'math_core_test.go'
overlay=folder/('math-core-overlay-'+args.attempt+'.json');receipt=folder/('math-core-'+args.attempt+'.json');assert not receipt.exists()
with overlay.open('x',encoding='utf-8') as f:json.dump({'Replace':{str(h.ROOT/'internal/cache/zz_root_v7_independent_test.go'):str(test)}},f)
paths=list((h.ROOT/'internal/cache').glob('semantic_task_ast*.go'))+[h.ROOT/'internal/cache/semantic_task_body.go',test]
before={str(p):h.sha(p) for p in paths}
audit=h.OUT.parent/'routecache-audit-opt-20261111-01';env=os.environ.copy()
env.update(GOTOOLCHAIN='local',GOENV='off',GOWORK='off',CGO_ENABLED='0',GOMAXPROCS='4',GOCACHE=str(audit/'gocache'),GOTMPDIR=str(audit/'tmp'))
command=[str(audit/'toolchain/go/bin/go.exe'),'test','-p=1','-mod=readonly','-overlay',str(overlay),'./internal/cache','-run','^TestRootV7IndependentMathAndCore$','-count=1','-v']
began=time.monotonic()
with (folder/('math-core-'+args.attempt+'.log')).open('xb') as f:result=subprocess.run(command,cwd=h.ROOT,env=env,stdout=f,stderr=subprocess.STDOUT)
after={str(p):h.sha(p) for p in paths};value=dict(at_utc=dt.datetime.now(dt.timezone.utc).isoformat(),command=command,exit_code=result.returncode,seconds=time.monotonic()-began,
    source_unchanged=before==after,source_sha256=after,independently_authored=True,scope='Finite full-binder mathematical/role/operation/adversarial checks; not arbitrary natural language proof.')
with receipt.open('x',encoding='utf-8') as f:json.dump(value,f,indent=2)
print(json.dumps(dict(exit_code=result.returncode,source_unchanged=before==after,receipt=str(receipt))))
raise SystemExit(result.returncode or (0 if before==after else 1))
