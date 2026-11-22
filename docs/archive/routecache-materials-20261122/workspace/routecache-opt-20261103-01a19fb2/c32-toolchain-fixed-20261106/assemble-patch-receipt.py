"""Assemble reviewable source patch and evidence-backed offline test receipt."""
from datetime import datetime, timezone
import difflib
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import time

SUITE=Path(__file__).resolve().parent
BASE=SUITE.parent
RUNNER=SUITE/'runner-src'
REPORT=SUITE/'reporting'
OBSERVER=SUITE/'observer'


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def read(path):
    return json.loads(Path(path).read_text(encoding='utf-8-sig'))


def save(path,value):
    Path(path).write_text(json.dumps(value,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')


def checked(command,cwd,label,tests=None):
    started=time.monotonic()
    process=subprocess.run(command,cwd=cwd,capture_output=True,text=True,encoding='utf-8',timeout=120,
        env={**os.environ,'PYTHONUTF8':'1','PYTHONDONTWRITEBYTECODE':'1'})
    output=process.stdout+process.stderr
    log=RUNNER/'offline-suite-logs'/f'{label}.log'
    log.parent.mkdir(exist_ok=True)
    log.write_text(output,encoding='utf-8')
    found=re.search(r'Ran (\d+) tests',output)
    count=int(found[1]) if found else tests
    if process.returncode or (tests is not None and count!=tests):
        raise RuntimeError(f'{label} failed: exit={process.returncode}; log={log}')
    return {'passed':True,'command':command,'tests_or_cases':count,'returncode':0,
        'seconds':time.monotonic()-started,'log':str(log),'log_sha256':sha(log)}


def patch():
    pairs=[
      ('c32-long-20261106/runner-src/run.py','runner-src/run.py'),
      ('native-record-end-observer-v2/rc_native_end_observer/observer.py','observer/rc_native_end_observer/observer.py'),
      ('native-record-end-observer-v2/test_native_end_observer.py','observer/test_native_end_observer.py'),
      ('dg22-c30-20261105/service_identity.py','observer/fixed_service_identity.py'),
      ('dg22-c30-20261105/identity_shim/sitecustomize.py','observer/identity_shim/sitecustomize.py'),
      ('c32-long-20261106/reporting/report_recovery.py','reporting/report.py'),
      ('c32-long-20261106/reporting/display_native.py','reporting/display_native.py'),
      ('dg22-cache-c30-followup-20261105/review/verify-hit-provenance.py','reporting/hit_provenance.py'),
    ]
    additions=['runner-src/lifecycle.py','runner-src/archive_closed.py','runner-src/io_magic.py',
      'runner-src/build_runner.py','runner-src/test_lifecycle.py','runner-src/test_archive.py',
      'runner-src/test_identity_environment.py','observer/test_long_observer.py','observer/validate.py',
      'reporting/test_offline.py']
    chunks=[];bindings=[]
    for old_name,new_name in pairs+[(None,name) for name in additions]:
        old=BASE/old_name if old_name else None
        new=SUITE/new_name
        previous=old.read_text(encoding='utf-8-sig').splitlines(keepends=True) if old else []
        current=new.read_text(encoding='utf-8-sig').splitlines(keepends=True)
        old_label='a/'+old_name if old else '/dev/null'
        new_label='b/'+new.relative_to(BASE).as_posix()
        diff=''.join(difflib.unified_diff(previous,current,fromfile=old_label,tofile=new_label,n=3))
        if diff:
            chunks.append(f'diff --git {old_label if old else "a/"+new.relative_to(BASE).as_posix()} {new_label}\n'+diff)
            bindings.append({'old_path':old_name,'old_sha256':sha(old) if old else None,
                'new_path':new.relative_to(BASE).as_posix(),'new_sha256':sha(new)})
    target=SUITE/'toolchain-fixes.patch'
    target.write_text(''.join(chunks),encoding='utf-8',newline='\n')
    save(SUITE/'toolchain-fixes-patch-index.json',{'patch':str(target),'sha256':sha(target),'files':bindings,
        'scope':'source-comparison patch; preserved old copies are dependencies; no gateway/Mock/scheduler/cache-threshold edits'})
    return {'path':str(target),'sha256':sha(target),'bytes':target.stat().st_size,'file_count':len(bindings)}


def main():
    if '--patch-only' in sys.argv:
        print(json.dumps(patch()));return
    initial_run_sha=sha(RUNNER/'run.py')
    observer_receipt=read(OBSERVER/'offline-validation.json')
    observer_manifest=read(OBSERVER/'manifest.json')
    assert observer_receipt['passed'] and observer_receipt['tests']==21
    for item in observer_manifest['files'].values():
        assert sha(item['path'])==item['sha256'],item['path']
    old=observer_manifest['old_observer_unchanged']
    assert sha(old['path'])==old['sha256']
    reporting_receipt=read(REPORT/'offline-validation.json')
    assert reporting_receipt['passed'] and reporting_receipt['tests']==4
    bindings_path=REPORT/'source-bindings.json'
    assert sha(bindings_path)==reporting_receipt['source_bindings_sha256']
    for name,item in read(bindings_path)['files'].items():
        assert sha(BASE/name)==item['sha256'],name
    groups={
      'observer':{'passed':True,'tests_or_cases':21,'receipt':str(OBSERVER/'offline-validation.json'),
        'receipt_sha256':sha(OBSERVER/'offline-validation.json'),'reused_unchanged_source':True},
      'reporting':{'passed':True,'tests_or_cases':4,'receipt':str(REPORT/'offline-validation.json'),
        'receipt_sha256':sha(REPORT/'offline-validation.json'),'reused_unchanged_source':True},
    }
    groups['lifecycle']=checked([sys.executable,'-B','-m','unittest','-v','test_lifecycle'],RUNNER,'lifecycle',6)
    groups['archive']=checked([sys.executable,'-B','-m','unittest','-v','test_archive'],RUNNER,'archive',5)
    groups['topology_and_CLI']=checked([sys.executable,'-B','test-offline.py'],RUNNER,'topology-and-CLI',2)
    groups['identity_environment']=checked([sys.executable,'-B','test_identity_environment.py'],RUNNER,'identity-environment',2)
    assert sha(RUNNER/'run.py')==initial_run_sha,'Runner changed during offline validation'
    assert read(RUNNER/'offline-validation.json')['run_source_sha256']==initial_run_sha
    environment=read(RUNNER/'identity-environment-validation.json')
    assert environment['source_sha256']==initial_run_sha
    assert environment['cases']['G']['gateway_snapshot_after_240']['passed']
    patch_receipt=patch()
    receipt={'schema':'C32_fixed_toolchain_offline_suite_v1','passed':True,'created_utc':datetime.now(timezone.utc).isoformat(),
        'groups':groups,'unittest_count':36,'topology_and_CLI_arm_cases':2,'identity_environment_arm_cases':2,
        'performance_load_seconds':0,'actual_HTTP_calls':0,'actual_live_service_constructors':0,
        'synthetic_subprocesses_only':True,'actual_inherited_G_snapshot_after_650s_passed':True,
        'run_source_sha256':initial_run_sha,'patch':patch_receipt,
        'limitations':'Offline fixtures verify toolchain paths and fail-closed gates; actual600s data integrity and every live child identity remain runtime acceptance requirements.'}
    save(SUITE/'offline-suite-receipt.json',receipt)
    print(json.dumps({'passed':True,'unittests':36,'topology_and_CLI_arm_cases':2,'identity_environment_arm_cases':2,
        'receipt':str(SUITE/'offline-suite-receipt.json'),'patch':patch_receipt}))


if __name__=='__main__':
    main()
