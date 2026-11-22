"""Bind the exact passed native binary and stage only its six M8 changes."""
import difflib
import hashlib
import json
from pathlib import Path
import shutil
import zipfile
import benchlib as b

read = lambda p: json.loads(p.read_text(encoding='utf-8-sig'))
root = Path(__file__).resolve().parent
source = root/'v11-integer-reuse-gate-01/source'
active = root.parent/'routecache-final-engineering-20261106'
qualified = root/'qualified/v11-integer-reuse'
gate = read(qualified/'QUALIFIED.json')
parent = read(root/'qualified/v10-minimal-development/QUALIFIED.json')
mapping = gate['source_sha256']
assert all(b.a.sha(source/n) == h for n, h in mapping.items())
assert b.a.sha(qualified/'tested-source.zip') == gate['source_zip_sha256']
assert b.a.sha(qualified/'gateway.exe') == gate['binary_sha256']
assert all(x['exit_code'] == 0 for x in read(Path(gate['full_checks'])))
assert read(Path(gate['race_check']))['exit_code'] == 0
native = root/'service/integer-contract-v11-01'
old = root/'service/integer-contract-v10-01'
result, prior = read(native/'RESULT.json'), read(old/'RESULT.json')
protocol = read(native/'PROTOCOL.json')
assert result['passed'] and result['requests'] == 24 and result['L3_recall'] == {'hits': 4, 'total': 4}
assert not prior['passed'] and prior['L3_recall'] == {'hits': 0, 'total': 4}
assert read(native/'CLOSED.json')['passed']
assert protocol['binary_sha256'] == gate['binary_sha256']
assert protocol['source_zip_sha256'] == gate['source_zip_sha256']
assert protocol['scripts_sha256'] == read(old/'PROTOCOL.json')['scripts_sha256']
assert protocol['config_sha256'] == read(old/'PROTOCOL.json')['config_sha256']
before_rows, after_rows = read(old/'observations.json'), read(native/'observations.json')
identity = lambda rows: [{k: r[k] for k in ('case', 'stream', 'expected_status', 'actual', 'expected')} for r in rows]
assert identity(before_rows) == identity(after_rows)
assert result['bad_reused'] == 0
assert result['semantic_final']['failures'] == result['semantic_final']['timeouts'] == 0
changed = {n for n, h in parent['source_sha256'].items() if mapping[n] != h}
added = set(mapping) - set(parent['source_sha256'])
assert changed == {'internal/cache/semantic.go', 'internal/cache/semantic_stage1.go', 'internal/cache/semantic_task_view.go', 'docs/interfaces/cache.md'}
assert added == {'internal/cache/semantic_guarded_integer_task.go', 'internal/cache/semantic_integer_reuse_test.go'}
assert all((not (active/n).exists()) if n in added else b.a.sha(active/n) == parent['source_sha256'][n] for n in changed | added)
out = root/'handoff/v11-integer-reuse'
out.mkdir(exist_ok=False)
stage = root/'v11-integer-reuse-stage'
stage.mkdir(exist_ok=False)
for n in sorted(changed | added):
    if n in changed:
        p = stage/'before'/n
        p.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(active/n, p)
    p = active/n
    p.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(source/n, p)
assert all(b.a.sha(active/n) == h for n, h in mapping.items() if n.endswith('.go') or Path(n).name in ('go.mod', 'go.sum'))
m16 = root/'handoff/m16-adaptive-probe-v8-01/source.zip'
assert b.a.sha(m16) == 'cc3a0415d9ff19d495de365badbbc4d189a2b26de7de9686490bc8185def6c68'
with zipfile.ZipFile(qualified/'tested-source.zip') as z:
    data = {i.filename: z.read(i) for i in z.infolist() if not i.is_dir()}
with zipfile.ZipFile(m16) as z:
    for i in z.infolist():
        if i.is_dir(): continue
        assert i.filename in {'tests/p1-routing.ps1', 'docs/interfaces/tests.md'}
        assert b.a.sha(active/i.filename) == hashlib.sha256(z.read(i)).hexdigest()
        data[i.filename] = z.read(i)
with zipfile.ZipFile(out/'source.zip', 'x', zipfile.ZIP_DEFLATED) as z:
    for n, content in sorted(data.items()): z.writestr(n, content)
new_map = {n: hashlib.sha256(content).hexdigest() for n, content in sorted(data.items())}
b.save(out/'FILES-SHA256.json', new_map)
patch = []
with zipfile.ZipFile(root/'qualified/v10-minimal-development/tested-source.zip') as z:
    for n in sorted(changed | added):
        old_text = z.read(n).decode('utf-8').splitlines(keepends=True) if n in changed else []
        patch.extend(difflib.unified_diff(old_text, (source/n).read_bytes().decode('utf-8').splitlines(keepends=True), fromfile='a/'+n if n in changed else '/dev/null', tofile='b/'+n))
(out/'changes.patch').write_text(''.join(patch), encoding='utf-8', newline='')
receipt = dict(status='M8_FULL_BUILD_STRUCTURE_REAL_RACE_NATIVE24_PASS_M16_SCRIPT_OVERLAY_NOT_RUN_ALL',
    source_zip_sha256=b.a.sha(out/'source.zip'), source_files=len(new_map), source_map_sha256=b.a.sha(out/'FILES-SHA256.json'),
    native_source_zip_sha256=gate['source_zip_sha256'], binary_sha256=gate['binary_sha256'],
    runtime_production_identical_to_native=True, only_post_native_overlay=['tests/p1-routing.ps1', 'docs/interfaces/tests.md'],
    native_result_sha256=b.a.sha(native/'RESULT.json'), native_closed_sha256=b.a.sha(native/'CLOSED.json'),
    previous_failure_sha256=b.a.sha(old/'RESULT.json'), paired_fixture_scripts_identical=True, paired_config_identical=True,
    paired24_messages_and_expected_answers_identical=True, old_L3_hits=0, new_L3_hits=4, total_aliases=4,
    changed_m8={n: dict(before=parent['source_sha256'].get(n), after=mapping[n]) for n in sorted(changed | added)},
    qualification=str(qualified/'QUALIFIED.json'), native_evidence=str(native),
    limits='Four closed development arithmetic tasks only. Guard OFF remains conservative. No generic heldout accuracy or native performance/optimal eviction claim. M16 and final composed public run-all remain pending; v8 unchanged lifecycle evidence reused.')
b.save(out/'EXPORT.json', receipt)
b.save(stage/'ACTIVE-INTEGRATION.json', receipt)
print(json.dumps({k:v for k,v in receipt.items() if k != 'changed_m8'}, ensure_ascii=True))
