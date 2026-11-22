"""Losslessly archive only verified-closed owned Qdrant directories.

Raw load records, logs, receipts and the common initial bank remain in place.
Every archived byte is SHA-verified before removing its redundant directory.
"""
import argparse
import hashlib
import json
from pathlib import Path
import shutil
import time
import zipfile
import psutil

ROOT=Path(__file__).resolve().parents[1]
ap=argparse.ArgumentParser();ap.add_argument('batch',type=Path);args=ap.parse_args()
batch=args.batch.resolve();assert batch.is_relative_to(ROOT/'runs')
assert json.loads((batch/'COMPLETE.json').read_text('utf-8-sig'))['all_checks_pass']
def digest_file(p):
    h=hashlib.sha256()
    with p.open('rb') as f:
        while data:=f.read(1024*1024):h.update(data)
    return h.hexdigest()
for arm in sorted(batch.iterdir()):
    target=arm/'qdrant'
    if not target.is_dir():continue
    resolved=target.resolve()
    assert resolved==target and resolved.is_relative_to(ROOT/'runs') and resolved.name=='qdrant'
    closure=json.loads((arm/'qdrant-closed.json').read_text('utf-8-sig'))
    assert closure['forced'] is False and closure['exit_code'] in (0,3221225786)
    assert not psutil.pid_exists(closure['pid']),'Live or reused PID; defer rather than touching it'
    files=[]
    for p in sorted(target.rglob('*')):
        assert not p.is_symlink() and not p.is_junction() and p.resolve().is_relative_to(resolved)
        if p.is_file():files.append(p)
    manifest={p.relative_to(target).as_posix():dict(bytes=p.stat().st_size,sha256=digest_file(p)) for p in files}
    archive=arm/'qdrant-data.zip';receipt=arm/'qdrant-data-archive.json'
    assert not archive.exists() and not receipt.exists()
    start=time.time()
    with zipfile.ZipFile(archive,'x',compression=zipfile.ZIP_DEFLATED,compresslevel=1,allowZip64=True) as z:
        for p in files:z.write(p,p.relative_to(target).as_posix())
    with zipfile.ZipFile(archive) as z:
        assert set(z.namelist())==set(manifest)
        for name,item in manifest.items():
            h=hashlib.sha256();size=0
            with z.open(name) as f:
                while data:=f.read(1024*1024):h.update(data);size+=len(data)
            assert h.hexdigest()==item['sha256'] and size==item['bytes']
    assert {p.relative_to(target).as_posix():dict(bytes=p.stat().st_size,sha256=digest_file(p)) for p in files}==manifest
    result=dict(original_target=str(resolved),source_unchanged_during_archive=True,
        source_files=manifest,closure=closure,archive_sha256=digest_file(archive),
        original_bytes=sum(x['bytes'] for x in manifest.values()),archive_bytes=archive.stat().st_size,
        elapsed_seconds=time.time()-start,archive_roundtrip_all_SHA256_pass=True,
        redundant_directory_removed=False,restore='Extract sibling qdrant-data.zip into a NEW sibling qdrant directory, verify every file using source_files; never start or overwrite another goal database')
    receipt.write_text(json.dumps(result,indent=2),encoding='utf-8')
    # Resolve again immediately before recursive removal, within this one Python
    # filesystem operation. The archive lives outside the removed directory.
    assert target.resolve()==resolved and resolved.is_relative_to(ROOT/'runs') and resolved.name=='qdrant'
    assert not psutil.pid_exists(closure['pid']) and archive.parent==target.parent
    shutil.rmtree(target)
    result['redundant_directory_removed']=True
    receipt.write_text(json.dumps(result,indent=2),encoding='utf-8')
    print(json.dumps(dict(arm=arm.name,original_bytes=result['original_bytes'],archive_bytes=result['archive_bytes'],verified=True)),flush=True)
