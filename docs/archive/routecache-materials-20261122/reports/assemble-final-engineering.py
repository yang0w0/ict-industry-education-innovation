from pathlib import Path
import hashlib, json, shutil, subprocess

home = Path(__file__).resolve().parent
exp = home / 'routecache-opt-20261103-01a19fb2'
dest = home / 'routecache-final-engineering-20261106'
canonical = home / 'routecache-stage-delivery-20261106/canonical'
if not dest.exists():
    shutil.copytree(canonical, dest, ignore=shutil.ignore_patterns('.git', '*.exe', '__pycache__'))
release = dest / 'docs/releases/final-engineering-20261106'
release.mkdir(parents=True, exist_ok=True)

def read(p): return json.loads(p.read_text(encoding='utf-8-sig'))
def sha(p): return hashlib.sha256(p.read_bytes()).hexdigest()
def save(p, v):
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(v, ensure_ascii=False, indent=2)+'\n', encoding='utf-8')

b24 = read(exp / 'continuation-20261104-01a1a6b3/candidate-b24/candidate-v24.json')
inputs = read(exp / 'dg22-parser-pair-20261105/prepare/build-inputs-v2.json')
seal = read(exp / 'scheduler-followup-20261105/native-dg22/source-candidate.json')
srcroot = Path(inputs['source']['source_root'])
records = {}
# Restore all compiler inputs from verified frozen bytes, including uncommitted files.
for source, expected in inputs['source']['production_go_and_module_files'].items():
    source = Path(source)
    assert sha(source) == expected, source
    rel = source.relative_to(srcroot)
    target = dest / rel
    target.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(source, target)
    records[rel.as_posix()] = expected
# Restore the candidate's tests and contracts as well.
for rel, expected in seal['candidate_source_files'].items():
    source = srcroot / rel
    assert sha(source) == expected, source
    target = dest / rel
    target.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(source, target)
for source, expected in inputs['overlay_replacement_sha256'].items():
    source = Path(source)
    if source.parent.name != 'patched': continue
    assert sha(source) == expected, source
    rel = Path('internal/cache') / source.name
    shutil.copyfile(source, dest / rel)
    records[rel.as_posix()] = expected
baseline = dest / 'docs/releases/b24/source'
# Small explicit rollback overlay; independent of local worktrees or git history.
for rel in sorted(set(records) | set(seal['candidate_source_files'])):
    original = home / 'routecache-stage-delivery-20261106/ch15-main' / rel
    final = dest / rel
    if not original.exists() or original.read_bytes() != final.read_bytes():
        if original.exists():
            target = baseline / (rel+'.txt' if rel.endswith('.go') else rel)
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(original, target)
save(dest / 'docs/releases/b24/rollback.json', {
    'baseline': 'B24', 'base_commit': b24['source_commit'],
    'restore': {p.relative_to(baseline).as_posix().removesuffix('.txt'): sha(p) for p in sorted(baseline.rglob('*')) if p.is_file()},
    'remove': [rel for rel in sorted(set(records) | set(seal['candidate_source_files'])) if not (home/'routecache-stage-delivery-20261106/ch15-main'/rel).exists()],
    'original_46_file_seal': b24['source_files'],
})
save(release/'recovery.json', {
    'candidate':'DG22+P', 'online_epochs':'excluded',
    'historical_base':inputs['source']['HEAD'],
    'compiler_inputs_from_frozen_hashes': records,
    'source_seal_sha256':sha(exp/'scheduler-followup-20261105/native-dg22/source-candidate.json'),
    'build_inputs_sha256':sha(exp/'dg22-parser-pair-20261105/prepare/build-inputs-v2.json'),
    'overlay_sha256':sha(exp/'dg22-parser-pair-20261105/prepare/production-overlay-P.json'),
    'historical_G_binary_sha256':'2721b8a0a4cd51402139a3f15e0ee435af7f9513516ce1689dece36abadebe9d',
    'performance_status':'NEW_BUILD_REQUIRES_FINAL_ACCEPTANCE',
})
print(f'Restored {len(records)} production compiler inputs; delivery {dest}')
