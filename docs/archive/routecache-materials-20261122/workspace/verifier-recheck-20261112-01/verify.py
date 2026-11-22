"""Fresh read-only verification; all earlier evidence remains untouched."""
import datetime as dt
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import time

out=Path(__file__).resolve().parent;root=out.parent/'routecache-final-engineering-20261106'
previous=out.parent/'verifier-complete-20261112-01'
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
accepted=json.loads((previous/'FINAL-RECEIPT.json').read_text(encoding='utf-8'))
names=list(accepted['source_after'])
before={name:sha(root/'internal/cache'/name) for name in names}
assert before==accepted['source_after'],'source changed after component acceptance'
original=json.loads((out.parent/'l3-retrieval-opt-20261111-01/epoch-v7/source-after.json').read_text(encoding='utf-8'))
assert all(sha(root/name)==value['sha256'] for name,value in original.items())
evidence=json.loads((previous/'delivery-sha256.json').read_text(encoding='utf-8'))
assert all(sha(Path(name))==value['sha256'] for name,value in evidence['files'].items())
audit=out.parent/'routecache-audit-opt-20261111-01';go=audit/'toolchain/go/bin/go.exe'
env=os.environ.copy();env.update(GOTOOLCHAIN='local',GOENV='off',GOWORK='off',CGO_ENABLED='0',GOMAXPROCS='4',GOCACHE=str(audit/'gocache'),GOTMPDIR=str(audit/'tmp'))
checks=[('component',[str(go),'test','-p=1','-mod=readonly','./internal/cache','-run','^TestSemanticReuse','-count=1','-v']),
    ('independent',[str(go),'test','-p=1','-mod=readonly','-overlay',str(out.parent/'verifier-review-20261112-01/overlay.json'),'./internal/cache','-run','^TestExternalVerifier','-count=1','-v']),
    ('vet',[str(go),'vet','-p=1','-mod=readonly','./internal/cache'])]
results=[]
def run(name,command,options):
    start=time.monotonic()
    with (out/(name+'.log')).open('xb') as f:r=subprocess.run(command,cwd=root,env=options,stdout=f,stderr=subprocess.STDOUT)
    value=dict(name=name,command=command,exit_code=r.returncode,seconds=time.monotonic()-start)
    results.append(value);print(json.dumps(value),flush=True)
    return r.returncode
try:
    for name,command in checks:
        if run(name,command,env):raise RuntimeError('verification failed: '+name)
    volume=Path(out.anchor);ascii_audit=volume/'routecache-audit-20261111';gcc=volume/'routecache-audit-gcc16-20261111'
    race_env=env.copy();race_env.update(GOROOT=str(ascii_audit/'toolchain/go'),GOCACHE=str(ascii_audit/'gocache'),GOMODCACHE=str(ascii_audit/'gomodcache'),
        GOTMPDIR=str(ascii_audit/'tmp'),TEMP=str(ascii_audit/'tmp'),TMP=str(ascii_audit/'tmp'),GOPROXY='off',GOSUMDB='off',CGO_ENABLED='1',
        GOFLAGS='',GOOS='windows',GOARCH='amd64',GOAMD64='v1',
        CC=str(gcc/'bin/gcc.exe').replace('\\','/')+' -B'+str(gcc/'lib/gcc/x86_64-w64-mingw32/16.2.0').replace('\\','/')+'/ -B'+str(gcc/'x86_64-w64-mingw32/lib').replace('\\','/')+'/',
        PATH=str(gcc/'bin')+os.pathsep+env['PATH'])
    race=[str(ascii_audit/'toolchain/go/bin/go.exe'),'test','-race','-p=1','-mod=readonly',
        '-ldflags=-extldflags=-Wl,--disable-dynamicbase,--disable-high-entropy-va,--image-base,0x140000000',
        './internal/cache','-run','^TestSemanticReuse','-count=1','-v']
    run('race',race,race_env)
finally:
    after={name:sha(root/'internal/cache'/name) for name in names}
    original_unchanged=all(sha(root/name)==value['sha256'] for name,value in original.items())
    evidence_unchanged=all(sha(Path(name))==value['sha256'] for name,value in evidence['files'].items())
    counts={}
    for name in ('component','independent','race'):
        p=out/(name+'.log')
        if p.exists():
            test_names=re.findall(r'^=== RUN\s+(\S+)',p.read_text(encoding='utf-8',errors='replace'),re.M)
            counts[name]=dict(top_tests=sum('/' not in n for n in test_names),subtests=sum('/' in n for n in test_names))
    result=dict(at_utc=dt.datetime.now(dt.timezone.utc).isoformat(),all_checks_pass=len(results)==4 and all(r['exit_code']==0 for r in results) and before==after and original_unchanged and evidence_unchanged,
        checks=results,counts=counts,source_sha256=after,source_unchanged=before==after,original_787_files_unchanged=original_unchanged,previous_19_evidence_files_unchanged=evidence_unchanged,
        real_model_used=False,production_integrated=False,L3_hit_rate_improvement_verified=False,
        race_scope='Only race test image uses existing fixed-image Go/GCC compatibility flags; no production build/configuration changes.')
    with (out/'RESULT.json').open('x',encoding='utf-8') as f:json.dump(result,f,ensure_ascii=False,indent=2)
    print(json.dumps(dict(all_checks_pass=result['all_checks_pass'],counts=counts,report=str(out/'RESULT.json'))))
