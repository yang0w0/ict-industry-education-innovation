"""Run the verifier race tests with the already qualified local test toolchain."""
import datetime as dt
import hashlib
import json
import os
from pathlib import Path
import subprocess
import time

out=Path(__file__).resolve().parent;volume=Path(out.anchor)
root=out.parent/'routecache-final-engineering-20261106'
audit=volume/'routecache-audit-20261111';gcc=volume/'routecache-audit-gcc16-20261111'
go=audit/'toolchain/go/bin/go.exe'
assert go.is_file() and (gcc/'bin/gcc.exe').is_file()
env=os.environ.copy()
env.update(GOROOT=str(audit/'toolchain/go'),GOCACHE=str(audit/'gocache'),GOMODCACHE=str(audit/'gomodcache'),GOTMPDIR=str(audit/'tmp'),
    TEMP=str(audit/'tmp'),TMP=str(audit/'tmp'),GOTOOLCHAIN='local',GOENV='off',GOWORK='off',GOPROXY='off',GOSUMDB='off',CGO_ENABLED='1',GOMAXPROCS='4',
    GOFLAGS='',GOOS='windows',GOARCH='amd64',GOAMD64='v1',
    CC=str(gcc/'bin/gcc.exe').replace('\\','/')+' -B'+str(gcc/'lib/gcc/x86_64-w64-mingw32/16.2.0').replace('\\','/')+'/ -B'+str(gcc/'x86_64-w64-mingw32/lib').replace('\\','/')+'/',
    PATH=str(gcc/'bin')+os.pathsep+env['PATH'])
command=[str(go),'test','-race','-p=1','-mod=readonly','-ldflags=-extldflags=-Wl,--disable-dynamicbase,--disable-high-entropy-va,--image-base,0x140000000',
    './internal/cache','-run','^TestSemanticReuse','-count=1','-v']
paths=list((root/'internal/cache').glob('*.go'))
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
before={str(p):sha(p) for p in paths};began=time.monotonic()
with (out/'race-verifier-02.log').open('xb') as f:result=subprocess.run(command,cwd=root,env=env,stdout=f,stderr=subprocess.STDOUT)
after={str(p):sha(p) for p in paths}
value=dict(at_utc=dt.datetime.now(dt.timezone.utc).isoformat(),command=command,exit_code=result.returncode,seconds=time.monotonic()-began,
    source_unchanged=before==after,source_sha256=after,
    initial_tooling_issue='run_checks.py used a workspace-child path for the ASCII toolchain; process creation failed before race execution. Prior normal checks and failure receipt retained.',
    scope='Only the race test executable uses the pre-existing fixed-image link flags; production build and configuration keep normal flags.')
with (out/'race-result.json').open('x',encoding='utf-8') as f:json.dump(value,f,indent=2)
print(json.dumps(dict(exit_code=result.returncode,seconds=value['seconds'],source_unchanged=before==after,receipt=str(out/'race-result.json'))))
raise SystemExit(result.returncode or (0 if before==after else 1))
