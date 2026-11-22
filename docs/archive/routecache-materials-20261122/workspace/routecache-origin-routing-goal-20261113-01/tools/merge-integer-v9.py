"""Offline pinned three-file v9 merge plus already sealed M16 probe delta."""
import hashlib
import json
from pathlib import Path
import subprocess
import zipfile

ROOT = Path(__file__).resolve().parents[1]
PEER = ROOT.parent / 'l3-lifecycle-goal-20261113-01'
OUT = ROOT / 'integration-integer-v9-source'
WORK = ROOT / 'integration-integer-v9-merges'
sha = lambda b: hashlib.sha256(b).hexdigest()
read = lambda p: json.loads(p.read_text('utf-8-sig'))

def unpack(path, expected):
    assert sha(path.read_bytes()) == expected, path
    with zipfile.ZipFile(path) as z:
        result = {}
        for item in z.infolist():
            if item.is_dir():
                continue
            name = item.filename.replace('\\', '/')
            assert not Path(name).is_absolute() and '..' not in Path(name).parts
            assert name not in result
            result[name] = z.read(item)
        return result

base_sha = '63f4d5ae6d031f31d88277a79cbb0b8d1c86aa18b01222749ac07e366b20b3d9'
own_sha = '603362b119fc5b620e40009c4c5f5d0f35242573eafa22fe6107e82a6f0b66e4'
v9_sha = '4d0efef317b6d74405ede68fb1dc85d15cd7fe739ab34acf04a9e7e53566729c'
base = unpack(ROOT.parent / 'routecache-parallel-20261113/answer/delivery/source.zip', base_sha)
ours = unpack(ROOT / 'handoff/sealed-answer-combination-01/source.zip', own_sha)
theirs = unpack(PEER / 'handoff/v9-integer-guard/source.zip', v9_sha)
export = read(PEER / 'handoff/v9-integer-guard/EXPORT.json')
changes = sorted(k for k, v in theirs.items() if base.get(k) != v)
assert set(changes) == set(export['changed']) and len(changes) == 3
assert export['baseline_source_zip_sha256'] == base_sha
assert export['candidate_source_zip_sha256'] == v9_sha
assert not OUT.exists() and not WORK.exists()
OUT.mkdir(); WORK.mkdir()
merged = dict(ours); merges = []
norm = lambda b: b.replace(b'\r\n', b'\n')
for i, name in enumerate(changes):
    assert sha(theirs[name]) == export['changed_sha256'][name]
    assert (sha(base[name]) if name in base else None) == export['original_changed_sha256'][name]
    if name not in base or norm(ours[name]) == norm(base[name]):
        merged[name] = theirs[name]
        merges.append(dict(path=name, method='v9-only'))
    else:
        paths = [WORK / f'{i:02}-{tag}.txt' for tag in ('ours', 'base', 'v9')]
        for path, data in zip(paths, (ours[name], base[name], theirs[name])):
            path.write_bytes(norm(data))
        p = subprocess.run(['git', 'merge-file', '-p', '--diff3', *map(str, paths)], capture_output=True)
        (WORK / f'{i:02}-merged.txt').write_bytes(p.stdout)
        assert p.returncode == 0, f'Conflict retained: {name}'
        merged[name] = p.stdout
        merges.append(dict(path=name, method='three-way-clean'))
m16 = read(PEER / 'handoff/m16-adaptive-probe-v8-01/EXPORT.json')
assert m16['parent_source_zip_sha256'] == own_sha
probe = unpack(PEER / 'handoff/m16-adaptive-probe-v8-01/source.zip', m16['source_zip_sha256'])
assert set(probe) == set(m16['files']) and len(probe) == 2
for name, data in probe.items():
    assert sha(merged[name]) == m16['files'][name]['before']
    assert sha(data) == m16['files'][name]['after']
    merged[name] = data
    merges.append(dict(path=name, method='sealed-M16-exact'))
for name, data in merged.items():
    path = OUT / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)
delta = sorted(k for k, v in merged.items() if ours.get(k) != v)
assert len(delta) == 5
assert [k for k in delta if k.endswith('.go')] == [
    'internal/cache/semantic_answer_guard.go',
    'internal/cache/semantic_answer_integer_development_test.go']
packet = ROOT / 'handoff/sealed-integer-v9-combination-01'
packet.mkdir(parents=True, exist_ok=False)
with zipfile.ZipFile(packet / 'source.zip', 'w', zipfile.ZIP_DEFLATED, compresslevel=1) as z:
    for name, data in sorted(merged.items()):
        z.writestr(name, data)
file_map = {k: sha(v) for k, v in sorted(merged.items())}
(packet / 'FILES-SHA256.json').write_text(json.dumps(file_map, indent=2), encoding='utf-8')
receipt = dict(status='OFFLINE_MERGED_NOT_BUILT_OR_RUN', output_source=str(OUT),
    own_source_zip_sha256=own_sha, v9_base_sha256=base_sha, v9_source_zip_sha256=v9_sha,
    m16_source_zip_sha256=m16['source_zip_sha256'], changed_from_909d_source=delta,
    merges=merges, source_files=len(merged), source_zip_sha256=sha((packet/'source.zip').read_bytes()),
    file_map_sha256=sha((packet/'FILES-SHA256.json').read_bytes()),
    source_map=file_map, upstream_v9_status=export['status'],
    validation='SHA maps and exact delta only; no compiler, service or load started',
    preserved='M7 unchanged; default speculation delay0; all frozen cache policy/runtime settings unchanged')
(ROOT / 'INTEGRATION-integer-v9.json').write_text(json.dumps(receipt, indent=2), encoding='utf-8')
(packet / 'SEALED.json').write_text(json.dumps({k:v for k,v in receipt.items() if k!='source_map'}, indent=2), encoding='utf-8')
print(json.dumps({k:v for k,v in receipt.items() if k not in ('source_map','merges')}, ensure_ascii=False))
