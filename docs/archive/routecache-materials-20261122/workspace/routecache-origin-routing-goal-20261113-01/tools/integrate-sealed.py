"""Three-way merge only sealed cache v6 and our archived-base changes."""
import hashlib
import argparse
import json
from pathlib import Path
import shutil
import subprocess
import zipfile

ROOT = Path(__file__).resolve().parents[1]
PEER = ROOT.parent / 'l3-lifecycle-goal-20261113-01'
ap=argparse.ArgumentParser();ap.add_argument('--qualified',default='qualified/v6-publication-wait')
ap.add_argument('--target',default='integration-source');ap.add_argument('--work',default='integration-merges')
ap.add_argument('--receipt',default='INTEGRATION.json')
ap.add_argument('--expected-binary',default='534fa31ff75323ee9143863e8572dae464a090a6f3979f7fdb9d0b2b1ea3531a')
ap.add_argument('--expected-archive',default='41755fa814e91a15dbac9e423846a8cd7e3d1ab6a91e70ccc4d3866d8a807126')
ap.add_argument('--archive',help='Pinned alternative ZIP relative to peer root; must reproduce the same QUALIFIED file map')
args=ap.parse_args()
OUT = (ROOT / args.target).resolve()
WORK = (ROOT / args.work).resolve()
RECEIPT = (ROOT / args.receipt).resolve()
assert all(p.is_relative_to(ROOT) for p in (OUT,WORK,RECEIPT)) and not RECEIPT.exists()

def sha(data):
    return hashlib.sha256(data).hexdigest()

def unzip_verified(archive, expected):
    assert sha(archive.read_bytes()) == expected
    with zipfile.ZipFile(archive) as z:
        result = {}
        for item in z.infolist():
            if item.is_dir():
                continue
            name = item.filename.replace('\\', '/')
            assert not name.startswith('/') and '..' not in Path(name).parts
            result[name] = z.read(item)
        return result

def norm(data):
    return data.replace(b'\r\n', b'\n')

assert not OUT.exists() and not WORK.exists()
q = (PEER / args.qualified).resolve();assert q.is_relative_to(PEER/'qualified')
qualified = json.loads((q / 'QUALIFIED.json').read_text('utf-8-sig'))
if args.archive:
    archive=(PEER/args.archive).resolve();assert archive.is_relative_to(PEER)
else:
    assert qualified['source_zip_sha256']==args.expected_archive
    archive=q/'tested-source.zip'
cache = unzip_verified(archive, args.expected_archive)
expected_map = {k.replace('\\', '/'): v for k, v in qualified['source_sha256'].items()}
assert {k: sha(v) for k, v in cache.items()} == expected_map
assert qualified['binary_sha256'] == args.expected_binary
assert sha((q / 'gateway.exe').read_bytes()) == qualified['binary_sha256']
baseline = unzip_verified(ROOT.parent / 'l3-tail-fix-20261113-01/tested-source-49bb5caf.zip',
                          'ce9ddd8a1c0dd6ea33e81d8b6d7ccb04ae1680686a6d1846c4f2ee7188617121')
own = {p.relative_to(ROOT / 'source').as_posix(): p.read_bytes()
       for p in (ROOT / 'source').rglob('*') if p.is_file()}
changed = [k for k, v in own.items() if k not in baseline or norm(v) != norm(baseline[k])]
WORK.mkdir()
OUT.mkdir()
for k, data in cache.items():
    p = OUT / k
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_bytes(data)
merges = []
conflicts = []
for i, name in enumerate(changed):
    target = OUT / name
    target.parent.mkdir(parents=True, exist_ok=True)
    if name not in baseline or name not in cache or norm(cache[name]) == norm(baseline[name]):
        target.write_bytes(own[name])
        merges.append(dict(path=name, method='own-only'))
        continue
    paths = [WORK / f'{i:02}-{tag}.txt' for tag in ('cache', 'base', 'own')]
    for p, value in zip(paths, (cache[name], baseline[name], own[name])):
        p.write_bytes(norm(value))
    result = subprocess.run(['git', 'merge-file', '-p', '--diff3', *map(str, paths)],
                            stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    (WORK / f'{i:02}-merged.txt').write_bytes(result.stdout)
    if result.returncode:
        conflicts.append(name)
    else:
        target.write_bytes(result.stdout)
    merges.append(dict(path=name, method='three-way', exit_code=result.returncode))

# Documentation missing from the original minimal archive is restored only from
# our independently SHA-verified, sealed v1 full source. No production additions.
v1 = ROOT / 'incoming-cache/v1/source'
extras = []
for p in v1.rglob('*'):
    if not p.is_file():
        continue
    name = p.relative_to(v1).as_posix()
    if name in cache or name in own:
        continue
    assert p.suffix != '.go' and p.name not in ('go.mod', 'go.sum')
    target = OUT / name
    target.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(p, target)
    extras.append(name)
receipt = dict(cache_qualified=qualified, cache_archive=str(archive),cache_archive_sha256=args.expected_archive,
               output_source=str(OUT), merge_work=str(WORK),
               baseline_sha256='ce9ddd8a1c0dd6ea33e81d8b6d7ccb04ae1680686a6d1846c4f2ee7188617121',
               own_changed=changed, merges=merges, conflicts=conflicts,
               sealed_v1_documentation_extras=extras,
               output_sha256={p.relative_to(OUT).as_posix(): sha(p.read_bytes())
                              for p in OUT.rglob('*') if p.is_file()},
               stage='MERGE_CONFLICTS' if conflicts else 'MERGED_UNTESTED')
RECEIPT.write_text(json.dumps(receipt, indent=2), encoding='utf-8')
print(json.dumps(dict(changed=changed, conflicts=conflicts, documentation_extras=len(extras))))
assert not conflicts, 'Resolve only retained three-way conflict files, then update receipt.'
