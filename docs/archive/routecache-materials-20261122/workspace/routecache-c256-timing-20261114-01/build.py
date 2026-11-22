"""Offline build/tests after the shared native window is granted."""
import hashlib,json,os,subprocess,time
from pathlib import Path
R=Path(__file__).resolve().parent;TEAM=R.parent/'routecache-supervisor-20261114-01'
lease=json.loads((TEAM/'integration/c256-timing-userchat-window.json').read_text('utf-8-sig'))
assert lease['state']=='GRANTED' and lease.get('executor_chat',lease.get('owner_thread'))=='01a1d907-b2b5-7e43-8cdc-d985b0695553',lease
prior=json.loads((TEAM/'member-validation/round06-query-facts/build-validation.json').read_text('utf-8-sig'))
sdk=Path(prior['environment']['GOROOT']);go=sdk/'bin/go.exe'
temp=R/'build-temp';temp.mkdir(exist_ok=True);(R/'bin').mkdir(exist_ok=True);(R/'build-logs').mkdir(exist_ok=True)
attempt=len(list((R/'build-logs').glob('attempt-*')))+1
LOG=R/'build-logs'/f'attempt-{attempt:02d}';LOG.mkdir()
env=dict(os.environ,GOROOT=str(sdk),GOTOOLCHAIN='local',GO111MODULE='off',GOWORK='off',GOFLAGS='-p=2',GOMAXPROCS='2',GOPROXY='off',GOSUMDB='off',TEMP=str(temp),TMP=str(temp),GOTMPDIR=str(temp))
out=dict(status='RUNNING',scope='copied M13 package only',attempt=attempt,steps=[]);start=time.monotonic()
steps=[('version',[str(go),'version']),('format',[str(sdk/'bin/gofmt.exe'),'-w','engine.go','main.go','iteration_trace.go','iteration_trace_test.go']),('tests',[str(go),'test','-count=1','-v','.']),('build',[str(go),'build','-o',str(R/'bin/shared-gpu-trace.exe'),'.']),('binary',[str(go),'version','-m',str(R/'bin/shared-gpu-trace.exe')])]
for name,argv in steps:
    with (LOG/f'{name}.log').open('xb') as f:p=subprocess.run(argv,cwd=R/'source',env=env,stdout=f,stderr=subprocess.STDOUT,timeout=240)
    out['steps'].append(dict(name=name,argv=argv,exit_code=p.returncode))
    if p.returncode!=0:
        out.update(status='FAILED_RETAINED',failed_step=name)
        (LOG/'result.json').write_text(json.dumps(out,indent=2)+'\n',encoding='utf-8')
        raise RuntimeError(f'{name} failed; preserved {LOG/name}.log')
out.update(status='PASS_M13_TESTS_AND_BUILD',elapsed_seconds=time.monotonic()-start,binary_sha256=hashlib.sha256((R/'bin/shared-gpu-trace.exe').read_bytes()).hexdigest(),source_sha256={p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in (R/'source').glob('*.go')})
(R/'build-result.json').write_text(json.dumps(out,ensure_ascii=False,indent=2)+'\n',encoding='utf-8');print(json.dumps({k:v for k,v in out.items() if k not in ['steps','source_sha256']}))
