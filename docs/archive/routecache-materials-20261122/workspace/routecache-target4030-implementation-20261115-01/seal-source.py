"""Bind the candidate build to preserved source without changing the checkout."""
import datetime
import hashlib
import json
from pathlib import Path
import shutil
import subprocess

ROOT = Path(__file__).resolve().parent
REPO = ROOT.parent / 'routecache-stage-delivery-20261106/ch15-main'
DEST = ROOT / 'source-seal'

def digest(path):
    with path.open('rb') as handle:
        return hashlib.file_digest(handle, 'sha256').hexdigest()

def main():
    assert not DEST.exists(), 'source seal already exists'
    DEST.mkdir()
    (ROOT / 'bin').mkdir(exist_ok=True)
    files = subprocess.check_output(
        ['git', '-c', 'core.quotepath=false', 'ls-files', '-z', '--cached', '--others', '--exclude-standard'],
        cwd=REPO).decode('utf-8').split('\0')
    entries = {}
    for name in sorted(set(filter(None, files))):
        path = REPO / name
        if path.is_file():
            entries[name] = dict(sha256=digest(path), bytes=path.stat().st_size)
    patch = subprocess.check_output(['git', 'diff', '--binary', '--no-ext-diff'], cwd=REPO)
    (DEST / 'tracked-wip.patch').write_bytes(patch)
    untracked = subprocess.check_output(
        ['git', '-c', 'core.quotepath=false', 'ls-files', '-z', '--others', '--exclude-standard'], cwd=REPO
    ).decode('utf-8').split('\0')
    for name in filter(None, untracked):
        path = REPO / name
        if path.is_file():
            target = DEST / 'untracked' / name
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(path, target)
    receipt = dict(schema='target4030-source-seal-v1', repo=str(REPO),
                   timestamp=datetime.datetime.now().astimezone().isoformat(),
                   git_head=subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=REPO).decode().strip(),
                   files=entries, tracked_patch_sha256=digest(DEST / 'tracked-wip.patch'),
                   initial_wip_receipt=str(ROOT / 'initial-source-sha256.json'),
                   note='Contains all original WIP; no commit/reset/clean. Build receipt is recorded separately.')
    target = DEST / 'receipt.json'
    target.write_text(json.dumps(receipt, ensure_ascii=False, indent=2)+'\n', encoding='utf-8')
    print(json.dumps(dict(files=len(entries), receipt=str(target), sha256=digest(target)), ensure_ascii=False))

if __name__ == '__main__':
    main()
