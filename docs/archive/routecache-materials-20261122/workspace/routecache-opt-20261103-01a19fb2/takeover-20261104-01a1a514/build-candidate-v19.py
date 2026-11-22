"""Seal v19-r2 using the unchanged native CGO0 build provenance procedure."""
import difflib
import hashlib
import inspect
from pathlib import Path
import subprocess
import build_candidate as prior

HERE=Path(__file__).resolve().parent
if prior.sha(Path(prior.__file__))!='11e6433f3932de8fa4602653e95055debbf51826be05237f5e6345fe6f95a3fb':
    raise RuntimeError('Pinned v18 builder changed')
prior.ROOT=HERE/'overlap-v19'
freeze=prior.ROOT/'m11-source-freeze-v19-r2.json'
frozen=prior.json.loads(freeze.read_text('utf-8'))
for name,digest in frozen['source_files'].items():
    if prior.sha(prior.SOURCE/name)!=digest:
        raise RuntimeError('M11 source changed after r2 freeze')
owned=['internal/config/config.go','internal/config/semantic_overlap_config_test.go',
    'docs/interfaces/config.md','config/config.example.yaml',*frozen['source_files']]
patch=[]
for name in sorted(owned):
    before=prior.ROOT/'before'/name
    if before.exists():
        old=before.read_text('utf-8').splitlines(keepends=True)
    else:
        tracked=subprocess.check_output(['git','ls-files','--',name],cwd=prior.SOURCE).decode().strip()
        if tracked:
            raise RuntimeError('Missing parent backup for tracked file: '+name)
        old=[]
    new=(prior.SOURCE/name).read_text('utf-8').splitlines(keepends=True)
    patch.extend(difflib.unified_diff(old,new,fromfile='a/'+name if old else '/dev/null',tofile='b/'+name))
with (prior.ROOT/'v18-to-v19.patch').open('x',encoding='utf-8',newline='\n') as out:
    out.writelines(patch)
source=inspect.getsource(prior.main)
changes={
    "parent_path = BASE/'round-004/candidate-v16.json'":"parent_path = ROOT.parent/'candidate-v18.json'",
    "name.startswith('internal/cache/') or name=='docs/interfaces/cache.md'":"name.startswith(('internal/api/','internal/config/')) or name in ('docs/interfaces/api.md','docs/interfaces/config.md','config/config.example.yaml')",
    'Missing M8 change or unowned source drift':'Missing M0/M11 change or unowned source drift',
    "patch = ROOT/'m8-early-reject/early-reject.patch'":"patch = ROOT/'v18-to-v19.patch'",
    'Safe necessary-condition rejection after the original shortlist; semantic thresholds and competitors unchanged':'Overlap semantic lookup with the one real upstream request; preserve response ownership through actual Close and retain real non-cancel errors',
    'Unchanged v16 single-Mock overlay; no wait/concurrency parameter change':'New default-off cache.l3.overlap_upstream; planned false/true single-Mock O/O keeps all other configuration unchanged',
    'Avoid waiting for rerank only when every shortlisted candidate already violates a required acceptance gate; separately observe new mixed/shortlist veto coverage.':'Reduce costly MISS fallback by overlapping lookup and genuine upstream wait. Count every speculative or canceled backend request and actual Mock work; no claim of NEW generation acceleration.'}
for before,after in changes.items():
    if source.count(before)!=1: raise RuntimeError('Builder adaptation anchor changed: '+before)
    source=source.replace(before,after)
for token in ('gateway-cgo0-v18.exe','go-tmp-v18','source-before-v18.json','build-native-v18.log','candidate-v18.json','build-receipt-v18.json'):
    # The parent reference intentionally stays v18.
    if token=='candidate-v18.json':
        source=source.replace("ROOT/'candidate-v18.json'","ROOT/'candidate-v19.json'")
    else:
        source=source.replace(token,token.replace('v18','v19'))
source=source.replace("'revision':18","'revision':19")
source=source.replace("'schema':'routecache_candidate_seal_v1','revision':19,",
    "'schema':'routecache_candidate_seal_v1','revision':19,'implementation_revision':'v19-r2',")
exec(compile(source,__file__+'::pinned-cgo0-builder', 'exec'),prior.__dict__)
if __name__=='__main__':
    prior.main()
