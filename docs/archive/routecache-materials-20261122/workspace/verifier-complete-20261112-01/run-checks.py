"""Validate only the verifier repair; preserve every earlier receipt."""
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
env=os.environ.copy()
env.update(GOTOOLCHAIN='local',GOENV='off',GOWORK='off',CGO_ENABLED='0',GOMAXPROCS='4',GOCACHE=str(audit/'gocache'),GOTMPDIR=str(audit/'tmp'))
names=('semantic_reuse_verifier.go','semantic_reuse_verifier_http.go','semantic_reuse_verifier_test.go')
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
before={name:sha(root/'internal/cache'/name) for name in names}
commands=[
    ('external-counterexamples',[str(go),'test','-p=1','-mod=readonly','-overlay',str(out.parent/'verifier-review-20261112-01/overlay.json'),'./internal/cache','-run','^TestExternalVerifier','-count=1','-v']),
    ('vet',[str(go),'vet','-p=1','-mod=readonly','./internal/cache']),
    ('cache-regression',[str(go),'test','-p=1','-mod=readonly','./internal/cache','-count=1']),
    ('build',[str(go),'build','-p=1','-mod=readonly','./...']),
]
results=[]
def run(name,command,options):
    start=time.monotonic()
    with (out/(name+'.log')).open('xb') as f:result=subprocess.run(command,cwd=root,env=options,stdout=f,stderr=subprocess.STDOUT)
    value=dict(name=name,command=command,exit_code=result.returncode,seconds=time.monotonic()-start,log=str(out/(name+'.log')))
    results.append(value);print(json.dumps(value),flush=True)
    return result.returncode
try:
    for name,command in commands:
        if run(name,command,env):raise RuntimeError('check failed: '+name)
    ascii_audit=out.parent/'routecache-audit-20261111';gcc=out.parent/'routecache-audit-gcc16-20261111'
    race_env=env.copy()
    race_env.update(GOROOT=str(ascii_audit/'toolchain/go'),GOCACHE=str(ascii_audit/'gocache'),GOMODCACHE=str(ascii_audit/'gomodcache'),
        GOTMPDIR=str(ascii_audit/'tmp'),TEMP=str(ascii_audit/'tmp'),TMP=str(ascii_audit/'tmp'),GOPROXY='off',GOSUMDB='off',CGO_ENABLED='1',
        GOFLAGS='',GOOS='windows',GOARCH='amd64',GOAMD64='v1',
        CC=str(gcc/'bin/gcc.exe').replace('\\','/')+' -B'+str(gcc/'lib/gcc/x86_64-w64-mingw32/16.2.0').replace('\\','/')+'/ -B'+str(gcc/'x86_64-w64-mingw32/lib').replace('\\','/')+'/',
        PATH=str(gcc/'bin')+os.pathsep+env['PATH'])
    race=[str(ascii_audit/'toolchain/go/bin/go.exe'),'test','-race','-p=1','-mod=readonly',
        '-ldflags=-extldflags=-Wl,--disable-dynamicbase,--disable-high-entropy-va,--image-base,0x140000000',
        './internal/cache','-run','^TestSemanticReuse','-count=1','-v']
    run('race-verifier',race,race_env)
finally:
    after={name:sha(root/'internal/cache'/name) for name in names}
    value=dict(at_utc=dt.datetime.now(dt.timezone.utc).isoformat(),results=results,source_before=before,source_after=after,source_unchanged=before==after,
        all_checks_pass=all(r['exit_code']==0 for r in results) and len(results)==5 and before==after,
        race_scope='Existing ASCII Go/GCC toolchain; fixed image flags only for the race test executable. Production build/configuration unchanged.',
        no_real_model_gateway_or_external_API=True)
    with (out/'checks.json').open('x',encoding='utf-8') as f:json.dump(value,f,indent=2)
