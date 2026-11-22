"""One explicit coordinated window. Compiles only a private immutable source copy."""
import argparse
import os
import subprocess
import sys
import time
from common import ROOT, digest, read, save, verify_seal
from runner import binding

def main():
    p=argparse.ArgumentParser();p.add_argument('--window',required=True);p.add_argument('--run',required=True)
    p.add_argument('--continue-run',action='store_true',help='Resume same still-owned grant after a zero-query preflight failure')
    args=p.parse_args();verify_seal();permission=read(args.window)
    if permission.get('state')!='GRANTED' or permission.get('request')!='holdout-source-v1':
        raise ValueError('explicit coordinated window grant required')
    if permission.get('granted_by_thread') not in ('01a1d1f8-f6c1-7b43-888b-d54d3aba4a66','01a1d26f-bfb4-7330-a17d-5cbcddcda329'):
        raise ValueError('unknown coordinating owner')
    base=ROOT.parents[1]
    peers=[base/'l3-lifecycle-goal-20261113-01/performance-window.json',base/'routecache-origin-routing-goal-20261113-01/performance-window.json']
    peers.extend(p for p in ROOT.parent.glob('*/performance-window.json') if p.parent!=ROOT)
    for path in peers:
        if read(path).get('state') not in ('RELEASED','IDLE','REQUESTED','WAITING_FOR_GRANTED_HANDOFF','WAITING_FOR_WINDOW'):
            raise ValueError('peer occupied; grant needs reconciliation')
    release=read(ROOT/'public/EVALUATOR-SEAL.json')
    for relative,sha in release['files'].items():
        if digest((ROOT/relative).read_bytes())!=sha:raise ValueError('evaluator drift '+relative)
    used=ROOT/'grants-used'/(digest(permission)+'.json')
    if args.continue_run:
        held=read(ROOT/'performance-window.json')
        if not used.exists() or held.get('state')!='OWNED' or held.get('grant')!=__import__('pathlib').Path(args.window).name:
            raise ValueError('continuation requires same still-owned grant; obtain fresh handoff after release')
        save(ROOT/'continuations'/(args.run+'.json'),dict(grant=permission,original_use=read(used),continued_unix=time.time()))
    else:save(used,dict(grant=permission,used_unix=time.time(),run=args.run))
    folder=ROOT/'runs'/args.run;folder.mkdir(parents=True,exist_ok=False)
    window=dict(state='ACTIVE',pid=os.getpid(),request='holdout-source-v1',grant=permission,root=str(folder),started_unix=time.time())
    path=ROOT/'performance-window.json';path.write_bytes(__import__('json').dumps(window,indent=2).encode())
    success=False;terminal=True
    try:
        src=ROOT/'source-gate/source'
        source_receipt=read(ROOT/'source-gate/SOURCE-v4.json')
        test=src/'internal/cache/zz_independent_sealed_holdout_test.go'
        assert digest(test.read_bytes())==source_receipt['added_evaluator_test_sha256']
        # Every production file is checked against the archived copy before each run.
        import zipfile
        with zipfile.ZipFile(ROOT/'candidates/functional4-G0/source.zip') as archive:
            for entry in archive.infolist():
                if not entry.is_dir() and digest((src/entry.filename).read_bytes())!=digest(archive.read(entry)):
                    raise ValueError('production source drift '+entry.filename)
        pin=read(ROOT/'source-gate/TOOLCHAIN-PIN.json')
        goroot=__import__('pathlib').Path(pin['goroot']);go=__import__('pathlib').Path(pin['go'])
        assert digest(go.read_bytes())==pin['binary_sha256'],'toolchain drift'
        version=subprocess.check_output([str(go),'version'],text=True,env=dict(os.environ,GOTOOLCHAIN='local',GOROOT=str(goroot)),timeout=15).strip()
        assert version==pin['version'],'toolchain version drift'
        save(folder/'TOOLCHAIN.json',dict(go=str(go),version=version,binary_sha256=digest(go.read_bytes())))
        temp=ROOT/'source-gate/tmp';temp.mkdir(exist_ok=True)
        env=dict(os.environ,GOTOOLCHAIN='local',GOROOT=str(goroot),GOENV='off',GOWORK='off',CGO_ENABLED='0',GOMAXPROCS='2',
            GOPROXY='off',GOSUMDB='off',GOCACHE=str(ROOT/'source-gate/gocache'),GOTMPDIR=str(temp),TEMP=str(temp),TMP=str(temp))
        for name in ['functional4-G0','functional4-v7-guard']:
            binding(name);dest=folder/name;dest.mkdir()
            bsha=digest((ROOT/'candidates'/name/'BINDING.json').read_bytes())
            env.update(HOLDOUT_ROOT=str(ROOT),HOLDOUT_OUTPUT=str(dest/'observations.jsonl'),HOLDOUT_CONFIG=str(ROOT/'candidates'/name/'config.json'))
            command=[str(go),'test','-p=1','-mod=readonly','./internal/cache','-run','^TestIndependentSealedHoldout$','-count=1','-v']
            save(dest/'OPEN.json',dict(binding_sha256=bsha,seal_sha256=digest((ROOT/'public/SEAL.json').read_bytes()),
                evaluator_seal_sha256=digest((ROOT/'public/EVALUATOR-SEAL.json').read_bytes()),command=command,started_unix=time.time()))
            began=time.monotonic()
            with (dest/'native.log').open('xb') as stream:
                try:
                    proc=subprocess.run(command,cwd=src,env=env,stdout=stream,stderr=subprocess.STDOUT,timeout=240,
                        creationflags=subprocess.CREATE_NO_WINDOW if os.name=='nt' else 0)
                except subprocess.TimeoutExpired:
                    terminal=False
                    save(dest/'TIMEOUT.json',dict(status='FAILED',child_cleanup_requires_verification=True))
                    raise
            result=dict(status='COMPLETE' if proc.returncode==0 else 'FAILED',mode='source_functional',exit_code=proc.returncode,
                seconds=time.monotonic()-began,binding_sha256=bsha,seal_sha256=digest((ROOT/'public/SEAL.json').read_bytes()),
                evaluator_seal_sha256=digest((ROOT/'public/EVALUATOR-SEAL.json').read_bytes()))
            if (dest/'observations.jsonl').exists():result['observations_sha256']=digest((dest/'observations.jsonl').read_bytes())
            save(dest/'RUN.json',result);print(__import__('json').dumps(result),flush=True)
            if proc.returncode:raise RuntimeError(name+' native failure; see '+str(dest/'native.log'))
        success=True
    finally:
        window.update(state='RELEASED' if terminal else 'RELEASE_BLOCKED',released_unix=time.time(),all_subprocesses_terminal=terminal,success=success)
        path.write_bytes(__import__('json').dumps(window,indent=2).encode())

if __name__=='__main__':main()
