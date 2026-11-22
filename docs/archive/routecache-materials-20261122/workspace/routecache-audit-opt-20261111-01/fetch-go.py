"""Install a verified official toolchain alongside the retained historical one."""
import hashlib
import json
from pathlib import Path
import urllib.request
import zipfile

HERE = Path(__file__).resolve().parent
metadata = json.loads((HERE / 'go-release-metadata.json').read_text(encoding='utf-8'))
release = next(v for v in metadata if v['version'] == 'go1.27.4')
file = next(f for f in release['files'] if f['os'] == 'windows' and f['arch'] == 'amd64' and f['kind'] == 'archive')
url = 'https://dl.google.com/go/' + file['filename']
archive = HERE / file['filename']
target = HERE / 'toolchain'
if target.exists() and any(target.iterdir()):
    raise SystemExit('refusing to overwrite an existing toolchain directory')
if not archive.exists():
    with urllib.request.urlopen(url, timeout=30) as response, archive.open('xb') as output:
        total = 0
        while chunk := response.read(1 << 20):
            output.write(chunk)
            total += len(chunk)
            if total % (16 << 20) == 0:
                print(f'downloaded {total} bytes', flush=True)
digest = hashlib.sha256(archive.read_bytes()).hexdigest()
if archive.stat().st_size != file['size'] or digest != file['sha256']:
    raise SystemExit('official archive size/SHA256 mismatch; retained for diagnosis')
target.mkdir(parents=True, exist_ok=True)
with zipfile.ZipFile(archive) as package:
    for member in package.infolist():
        resolved = (target / member.filename).resolve()
        if target.resolve() not in resolved.parents or (member.external_attr >> 16) & 0o170000 == 0o120000:
            raise SystemExit('unsafe archive member')
    package.extractall(target)
receipt = {'url': url, 'version': release['version'], 'sha256': digest, 'size': file['size'],
           'binary': str(target / 'go/bin/go.exe'), 'historical_toolchain_modified': False}
(HERE / 'toolchain-receipt.json').write_text(json.dumps(receipt, indent=2), encoding='utf-8')
print(json.dumps(receipt), flush=True)
