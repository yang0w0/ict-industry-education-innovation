"""Build and seal the owned early-rejection candidate; never activate load."""
import datetime as dt
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess

ROOT = Path(__file__).resolve().parent
BASE = ROOT.parent
SOURCE = BASE.parent/'routecache-main-integration-20261102-5c07abf'

def sha(path):
    with Path(path).open('rb') as f:
        return hashlib.file_digest(f, 'sha256').hexdigest()

def save(path, value):
    with Path(path).open('x', encoding='utf-8') as f:
        json.dump(value, f, indent=2, ensure_ascii=True)
        f.write('\n')

def main():
    parent_path = BASE/'round-004/candidate-v16.json'
    parent = json.loads(parent_path.read_text('utf-8'))
    names = set(parent['source_files'])
    names.update(subprocess.check_output(['git','diff','--name-only','HEAD'],cwd=SOURCE).decode().splitlines())
    names.update(subprocess.check_output(['git','ls-files','--others','--exclude-standard'],cwd=SOURCE).decode().splitlines())
    current = {name:sha(SOURCE/name) for name in sorted(names)}
    changed = [name for name in current if current[name] != parent['source_files'].get(name)]
    if not changed or any(not (name.startswith('internal/cache/') or name=='docs/interfaces/cache.md') for name in changed):
        raise RuntimeError('Missing M8 change or unowned source drift: '+repr(changed))
    patch = ROOT/'m8-early-reject/early-reject.patch'
    if not patch.is_file():
        raise RuntimeError('Owner incremental patch must be frozen before build')
    source_commit = subprocess.check_output(['git','rev-parse','HEAD'],cwd=SOURCE).decode().strip()
    if source_commit != parent['source_commit']:
        raise RuntimeError('Source HEAD changed')
    go = shutil.which('go')
    if not go:
        raise RuntimeError('Go executable unavailable')
    binary = ROOT/'gateway-cgo0-v18.exe'
    if binary.exists():
        raise FileExistsError('Retain every build attempt')
    temp = ROOT/'go-tmp-v18'
    temp.mkdir(exist_ok=False)
    env = os.environ.copy()
    env.update({'CGO_ENABLED':'0','GOMAXPROCS':'4','GOFLAGS':'','GOTMPDIR':str(temp)})
    argv = [go,'build','-trimpath','-buildvcs=true','-p','4','-o',str(binary),'./cmd/gateway']
    patch_info = {'path':str(patch),'sha256':sha(patch)}
    save(ROOT/'source-before-v18.json',{'source_root':str(SOURCE),'source_commit':source_commit,
        'source_files':current,'parent_candidate_sha256':sha(parent_path),'patch':patch_info})
    log = ROOT/'build-native-v18.log'
    with log.open('xb') as out:
        result = subprocess.run(argv,cwd=SOURCE,env=env,stdout=out,stderr=subprocess.STDOUT)
    if result.returncode:
        raise RuntimeError('Build failed; preserve log '+str(log))
    after = {name:sha(SOURCE/name) for name in current}
    if after != current:
        raise RuntimeError('Source changed during build')
    info = subprocess.check_output([go,'version','-m',str(binary)]).decode('utf-8')
    if 'CGO_ENABLED=0' not in info or 'vcs.revision='+source_commit not in info:
        raise RuntimeError('Binary build identity mismatch')
    build = {'argv':argv,'command':subprocess.list2cmdline(argv),'exit_code':0,'buildinfo':info,
        'environment':{k:env[k] for k in ('CGO_ENABLED','GOMAXPROCS','GOFLAGS','GOTMPDIR')},
        'log':{'path':str(log),'sha256':sha(log)}}
    binary_info = {'path':str(binary),'sha256':sha(binary),'bytes':binary.stat().st_size}
    candidate = {'schema':'routecache_candidate_seal_v1','revision':18,
        'at_utc':dt.datetime.now(dt.timezone.utc).isoformat(),
        'source_root':str(SOURCE),'source_commit':source_commit,'source_dirty':True,
        'base_tested_source_commit':parent['base_tested_source_commit'],
        'source_files':current,'binary':binary_info,'build':build,'patch':patch_info,
        'parent_candidate_receipt':{'path':str(parent_path),'sha256':sha(parent_path)},
        'patch_chain':[*parent['patch_chain'],patch_info],
        'configuration_difference':{'runtime':'Safe necessary-condition rejection after the original shortlist; semantic thresholds and competitors unchanged',
            'configuration':'Unchanged v16 single-Mock overlay; no wait/concurrency parameter change'},
        'main_hypothesis':'Avoid waiting for rerank only when every shortlisted candidate already violates a required acceptance gate; separately observe new mixed/shortlist veto coverage.',
        'performance_measured':False,'formal_correctness_measured':False,
        'proposed_inherited_complete_candidate_slot':3,'slot_admitted':False}
    save(ROOT/'candidate-v18.json',candidate)
    save(ROOT/'build-receipt-v18.json',{'source_root':str(SOURCE),'source_commit':source_commit,
        'source_files':current,'source_before':current,'source_after':after,'binary':binary_info,
        'build':build,'candidate_receipt_sha256':sha(ROOT/'candidate-v18.json')})
    print(json.dumps({'revision':18,'changed_files':changed,'binary_sha256':binary_info['sha256'],
        'build_succeeded':True,'performance_proven':False}))

if __name__=='__main__':
    main()
