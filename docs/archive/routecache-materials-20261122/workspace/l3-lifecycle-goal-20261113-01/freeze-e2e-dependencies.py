"""Seal shareable package files, excluding generated Python caches."""
import hashlib
import json
from pathlib import Path
import zipfile

root=Path(__file__).resolve().parent
binding=json.loads((root/'CURRENT-E2E-DEPENDENCIES.json').read_text(encoding='utf-8'))
packages=Path(binding['packages'])
out=packages.parent
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
files={p.relative_to(packages).as_posix():sha(p) for p in sorted(packages.rglob('*'))
       if p.is_file() and '__pycache__' not in p.parts and p.suffix!='.pyc'}
with (out/'FILES-SHA256.json').open('x',encoding='utf-8') as stream:json.dump(files,stream,indent=2)
with zipfile.ZipFile(out/'sdk-packages.zip','x',compression=zipfile.ZIP_STORED) as archive:
    for name in files:archive.write(packages/name,name)
receipt=dict(files=len(files),manifest_sha256=sha(out/'FILES-SHA256.json'),zip_sha256=sha(out/'sdk-packages.zip'),
    versions_sha256=sha(out/'VERSIONS.json'),python_abi='CPython3.12 win_amd64',versions=json.loads((out/'VERSIONS.json').read_text(encoding='utf-8')),
    scope='Test-only dependencies. Copy/extract into an independent runtime and verify every file; do not share writable packages. Generated caches excluded; use PYTHONDONTWRITEBYTECODE=1.')
with (out/'FROZEN.json').open('x',encoding='utf-8') as stream:json.dump(receipt,stream,indent=2)
print(json.dumps({k:receipt[k] for k in ['files','manifest_sha256','zip_sha256','python_abi']}))
