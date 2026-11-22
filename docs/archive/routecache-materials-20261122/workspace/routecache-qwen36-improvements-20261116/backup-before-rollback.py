import datetime
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import zipfile

repo = Path(sys.argv[1]).resolve()
artifacts = Path(sys.argv[2]).resolve()
out = Path(sys.argv[3]).resolve()
out.mkdir(parents=True, exist_ok=False)

def git(*args):
    return subprocess.check_output(['git', *args], cwd=repo)

paths = set()
for args in [('--cached', '--others', '--exclude-standard'), ('--others', '--ignored', '--exclude-standard')]:
    paths.update(p.decode('utf-8') for p in git('ls-files', '-z', *args).split(b'\0') if p)
inputs = []
for name in sorted(paths):
    p = repo / name
    if p.is_file():
        if not p.resolve().is_relative_to(repo):
            raise RuntimeError('Source escapes checkout: ' + name)
        inputs.append(('worktree/' + name, p))
    elif p.exists():
        raise RuntimeError('Unsupported source entry: ' + name)
for p in sorted(artifacts.rglob('*')):
    if p.is_file():
        if not p.resolve().is_relative_to(artifacts):
            raise RuntimeError('Artifact escapes root')
        inputs.append(('artifacts/v6-l3-refresh-fix/' + p.relative_to(artifacts).as_posix(), p))

metadata = {
    'created_at': datetime.datetime.now().astimezone().isoformat(),
    'source_root': str(repo),
    'head': git('rev-parse', 'HEAD').decode().strip(),
    'branch': git('branch', '--show-current').decode().strip(),
    'status': git('status', '--porcelain=v1').decode('utf-8'),
    'artifact_root': str(artifacts),
    'includes': 'All present tracked, untracked and ignored files; complete V6 artifacts. Git history retained by backup branch.',
    'deleted_tracked_files': [p for p in sorted(paths) if not (repo / p).exists()],
}
files = {}
archive = out / 'current-worktree-and-v6.zip'
with zipfile.ZipFile(archive, 'w', compression=zipfile.ZIP_DEFLATED, compresslevel=6) as z:
    for name, p in inputs:
        data = p.read_bytes()
        files[name] = {'sha256': hashlib.sha256(data).hexdigest(), 'bytes': len(data)}
        z.writestr(name, data)
    z.writestr('backup-metadata.json', json.dumps(metadata, ensure_ascii=False, indent=2))
    z.writestr('files.json', json.dumps(files, ensure_ascii=False, indent=2))
with zipfile.ZipFile(archive) as z:
    if z.testzip() is not None:
        raise RuntimeError('ZIP CRC verification failed')
    for name, p in inputs:
        expected = files[name]['sha256']
        if hashlib.sha256(z.read(name)).hexdigest() != expected or hashlib.sha256(p.read_bytes()).hexdigest() != expected:
            raise RuntimeError('Snapshot verification/source drift: ' + name)
metadata.update(files=len(inputs), zip_sha256=hashlib.sha256(archive.read_bytes()).hexdigest(), verified=True)
(out / 'backup-receipt.json').write_text(json.dumps(metadata, ensure_ascii=False, indent=2), encoding='utf-8')
print(json.dumps({'backup':str(out), 'files':len(inputs), 'zip_bytes':archive.stat().st_size, 'sha256':metadata['zip_sha256'], 'verified':True}, ensure_ascii=False))
