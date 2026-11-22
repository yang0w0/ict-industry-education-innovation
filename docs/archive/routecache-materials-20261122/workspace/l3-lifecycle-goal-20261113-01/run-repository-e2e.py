"""Run the required unmodified repository regression against owned services."""
import json
import os
from pathlib import Path
import subprocess
import sys
import time
import zipfile

import yaml
import benchlib as b

b.require_no_parallel_jobs()
out=b.ROOT/(sys.argv[1] if len(sys.argv)>1 else 'repository-e2e-01')
peer=b.ROOT.parent/'routecache-origin-routing-goal-20261113-01/performance-window.json'
assert b.a.read(peer)['state']=='RELEASED','peer owns window'
assert b.a.read(b.ROOT/'performance-window.json')['state']=='RELEASED','local job still active'
version=sys.argv[2] if len(sys.argv)>2 else 'v6-publication-wait'
qualified=b.ROOT/'qualified'/version
receipt=b.a.read(qualified/'QUALIFIED.json')
dependency=b.a.read(b.ROOT/'CURRENT-E2E-DEPENDENCIES.json')
deps=Path(dependency['packages'])
assert b.a.sha(Path(dependency['versions_path']))==dependency['versions_sha256']
assert b.a.sha(qualified/'gateway.exe')==receipt['binary_sha256']
assert b.a.sha(qualified/'tested-source.zip')==receipt['source_zip_sha256']
b.a.free_ports([28099,9001,9002,9003])
out.mkdir(exist_ok=False)
source=out/'source'
with zipfile.ZipFile(qualified/'tested-source.zip') as archive:
    assert set(archive.namelist())==set(receipt['source_sha256'])
    assert all(not Path(name).is_absolute() and '..' not in Path(name).parts for name in archive.namelist())
    archive.extractall(source)
support_root=b.ROOT/'handoff/v6-structure-support-01'
support=b.a.read(support_root/'SUPPORT.json')
assert b.a.sha(support_root/'source-support.zip')==support['support_zip_sha256']
assert not set(receipt['source_sha256']) & set(support['files_sha256'])
with zipfile.ZipFile(support_root/'source-support.zip') as archive:
    assert set(archive.namelist())==set(support['files_sha256'])
    archive.extractall(source)
assert all(b.a.sha(source/name)==sha for name,sha in receipt['source_sha256'].items()),'exported source drift since qualification'
assert all(b.a.sha(source/name)==sha for name,sha in support['files_sha256'].items())
b.save(out/'source-bootstrap.json',dict(version=version,native_source_zip_sha256=receipt['source_zip_sha256'],
    native_files_unchanged=True,support_zip_sha256=support['support_zip_sha256'],support_files_sha256=support['files_sha256']))
state=dict(state='ACTIVE',pid=os.getpid(),root=str(out),phase='required repository run-all; no benchmark',started_unix=time.time())
window=b.ROOT/'performance-window.json'
window.write_text(json.dumps(state,indent=2),encoding='utf-8')
services=[]
try:
    config=yaml.safe_load((source/'config/config.dev.yaml').read_text(encoding='utf-8'))
    config['server']['listen']='127.0.0.1:28099'
    config['cache']['l3']['enabled']=False
    # Original functional scripts act as the loopback trusted proxy and send
    # tenant headers; production authentication behavior is unchanged.
    config['auth']['trusted_proxies']=['127.0.0.1/32']
    b.save(out/'config.json',config)
    for port,node,model in [(9001,'mock-a','qwen2.5-14b-instruct'),(9002,'mock-b','qwen2.5-14b-instruct'),(9003,'mock-c','mock-small')]:
        # config.dev's existing collector filter is model_name=mock.
        command=[str(b.a.MOCK),'-addr',f'127.0.0.1:{port}','-node-id',node,'-model-name','mock',
                 '-base-latency-ms','120','-tpot-ms','8','-tokens-min','16','-tokens-max','40',
                 '-max-inflight','200','-prefix-cache-capacity','0']
        proc,log=b.start(out,node,command,f'http://127.0.0.1:{port}/health',[port])
        services.append((node,proc,log))
    command=[str(qualified/'gateway.exe'),'-config',str(out/'config.json'),'-semantic-shutdown-drain','8s']
    proc,log=b.start(out,'gateway',command,'http://127.0.0.1:28099/readyz',[28099])
    services.append(('gateway',proc,log))
    goroot=Path(subprocess.check_output([str(b.ROOT.parent/'tools/go127/bin/go.exe'),'env','GOROOT'],cwd=source,text=True).strip())
    temporary=Path(b.ROOT.anchor)/'routecache-lifecycle-temp-20261113-01'
    env=dict(os.environ,GOTOOLCHAIN='local',GOENV='off',GOWORK='off',CGO_ENABLED='0',GOROOT=str(goroot),GOMAXPROCS='4',
        GOTMPDIR=str(temporary),TEMP=str(temporary),TMP=str(temporary),
        PATH=str(goroot/'bin')+os.pathsep+str(b.a.AIPERF.parent)+os.pathsep+os.environ['PATH'],
        MAAS_GATEWAY_PROJECT_ROOT=str(source),MAAS_GATEWAY_ARTIFACTS_ROOT=str(out/'artifacts'),
        GATEWAY_BASE='http://127.0.0.1:28099',GATEWAY_KEY='sk-dev-local-only',GATEWAY_ADMIN_KEY='sk-admin-local-only',
        GATEWAY_MODEL='qwen2.5-14b-instruct',PYTHONIOENCODING='utf-8',PYTHONDONTWRITEBYTECODE='1')
    env['PYTHONPATH']=str(deps)
    command=['pwsh','-NoProfile','-File',str(source/'tests/run-all.ps1')]
    began=time.monotonic()
    print('required tests/run-all.ps1: starting',flush=True)
    with (out/'run-all.log').open('xb') as log:
        result=subprocess.run(command,cwd=source,env=env,stdout=log,stderr=subprocess.STDOUT,timeout=900,creationflags=subprocess.CREATE_NO_WINDOW)
    b.save(out/'RESULT.json',dict(command=command,exit_code=result.returncode,seconds=time.monotonic()-began,
        gateway_sha256=receipt['binary_sha256'],config_sha256=b.a.sha(out/'config.json'),
        native_source_zip_sha256=receipt['source_zip_sha256'],support_zip_sha256=support['support_zip_sha256'],
        SDK_versions_sha256=dependency['versions_sha256'],qualified_version=version,
        scope='Sealed source functional suite; L3 disabled for default compatibility. Versioned P1 client repair is included only when present in this qualified archive; native L3 validation is separate.',
        test_setup_overrides=['owned listen port','L3 disabled','loopback trusted proxy for original tenant-header tests','Mock metric label=mock matching original dev collector filter'],
        race='run-all uses CGO_ENABLED=0 fallback; separate cache/API race receipt is bound by this qualified version'))
    print((out/'run-all.log').read_text(encoding='utf-8',errors='replace')[-4500:].encode('ascii','backslashreplace').decode('ascii'),flush=True)
    if result.returncode:raise RuntimeError('repository regression failed; inspect original log')
finally:
    for role,proc,log in reversed(services):b.a.close_owned(proc,log,out/(role+'-closed.json'))
    state.update(state='RELEASED',released_unix=time.time(),all_owned_services_stopped=all(proc.poll() is not None for _,proc,_ in services))
    window.write_text(json.dumps(state,indent=2),encoding='utf-8')
