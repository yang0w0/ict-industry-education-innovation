"""Preserve source ownership and produce reviewable deltas, without deleting files."""
import argparse
import difflib
import hashlib
import json
from pathlib import Path
import zipfile

parser = argparse.ArgumentParser()
parser.add_argument('mode', choices=['before', 'after'])
parser.add_argument('--root', type=Path, required=True)
parser.add_argument('--output', type=Path, required=True)
args = parser.parse_args()
root, out = args.root.resolve(), args.output.resolve()
if not root.is_dir() or root == out or root in out.parents:
    raise SystemExit('output must be outside the source tree')
out.mkdir(parents=True, exist_ok=True)
folders = ['internal', 'cmd', 'config', 'services', 'deploy', 'tools', 'tests', '.github',
           'docs/interfaces', 'docs/operations', 'docs/governance']
extensions = {'.go', '.mod', '.sum', '.py', '.md', '.json', '.yaml', '.yml', '.toml', '.ps1', '.sh', '.cmd', '.txt', '.example'}
paths = set()
for folder in folders:
    for path in (root / folder).rglob('*'):
        if path.is_file() and not path.is_symlink() and (path.suffix.lower() in extensions or path.name == 'Dockerfile') and '__pycache__' not in path.parts:
            paths.add(path)
for name in ['go.mod', 'go.sum', 'README.md', 'AGENTS.md', 'CHANGELOG.md', 'SECURITY.md',
             '.env.example', '.gitignore', '.dockerignore', 'requirements.txt', 'docs/INTERFACES.md']:
    if (root / name).is_file():
        paths.add(root / name)
inventory = {p.relative_to(root).as_posix(): {'sha256': hashlib.sha256(p.read_bytes()).hexdigest(), 'bytes': p.stat().st_size}
             for p in sorted(paths)}
if args.mode == 'before':
    with zipfile.ZipFile(out / 'source-before.zip', 'x', compression=zipfile.ZIP_DEFLATED) as archive:
        for path in sorted(paths):
            archive.write(path, path.relative_to(root).as_posix())
    (out / 'source-before.json').write_text(json.dumps(inventory, indent=2), encoding='utf-8')
    print(json.dumps({'files': len(paths), 'source_bytes': sum(v['bytes'] for v in inventory.values()),
                      'backup_bytes': (out / 'source-before.zip').stat().st_size}))
else:
    original = json.loads((out / 'source-before.json').read_text(encoding='utf-8'))
    supplemental = out / 'source-before-supplemental.json'
    if supplemental.exists():
        original.update(json.loads(supplemental.read_text(encoding='utf-8'))['files'])
    changed = [name for name in sorted(original.keys() | inventory.keys()) if original.get(name) != inventory.get(name)]
    patch = []
    with zipfile.ZipFile(out / 'source-before.zip') as archive:
        for name in changed:
            if name in archive.namelist():
                previous = archive.read(name)
            elif name in original:
                previous = (out / 'source-before-supplemental' / name).read_bytes()
            else:
                previous = b''
            before = previous.decode('utf-8', errors='replace').replace('\r\n', '\n').replace('\r', '\n').splitlines(keepends=True)
            after = (root / name).read_text(encoding='utf-8', errors='replace').splitlines(keepends=True) if name in inventory else []
            patch.extend(difflib.unified_diff(before, after, fromfile='before/' + name, tofile='after/' + name))
    (out / 'changes.patch').write_text(''.join(patch), encoding='utf-8')
    (out / 'source-after.json').write_text(json.dumps(inventory, indent=2), encoding='utf-8')
    (out / 'changed-files.json').write_text(json.dumps(changed, indent=2), encoding='utf-8')
    print(json.dumps({'changed_files': len(changed), 'files': changed}, ensure_ascii=False))
