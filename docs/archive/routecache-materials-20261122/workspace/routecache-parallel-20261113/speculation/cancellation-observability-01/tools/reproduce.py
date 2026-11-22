"""Byte-verified diagnostic patch reproduction in a new private destination."""
import argparse
import hashlib
import json
from pathlib import Path
import zipfile

ROOT=Path(__file__).resolve().parents[1]


def sha(data):return hashlib.sha256(data).hexdigest()


def main():
    ap=argparse.ArgumentParser();ap.add_argument('--out',default='reproduction/source');a=ap.parse_args()
    target=(ROOT/a.out).resolve();assert target.is_relative_to(ROOT);target.mkdir(parents=True,exist_ok=False)
    baseline=json.loads((ROOT/'BASELINE.json').read_text('utf-8'))
    changes=json.loads((ROOT/'PATCH-MANIFEST.json').read_text('utf-8'))['changed']
    export=json.loads((ROOT/'EXPORT.json').read_text('utf-8'))
    archive=ROOT/'source.zip';assert sha(archive.read_bytes())==export['source_zip_sha256']
    for rel,expected in baseline['source_sha256'].items():
        src=Path(baseline['owner'])/rel;data=src.read_bytes();assert sha(data)==expected, rel
        dst=target/rel;assert dst.resolve().is_relative_to(target);dst.parent.mkdir(parents=True,exist_ok=True);dst.write_bytes(data)
    with zipfile.ZipFile(archive) as z:
        staged=[]
        for change in changes:
            rel=change['path'];dst=target/rel;assert dst.resolve().is_relative_to(target)
            if change['baseline_sha256'] is None:assert not dst.exists(),rel
            else:assert sha(dst.read_bytes())==change['baseline_sha256'],rel
            data=z.read(rel);assert sha(data)==change['sha256'],rel
            staged.append((dst,data))
        for dst,data in staged:dst.parent.mkdir(parents=True,exist_ok=True);dst.write_bytes(data)
        expected={name:sha(z.read(name)) for name in z.namelist() if not name.endswith('/')}
    actual={p.relative_to(target).as_posix():sha(p.read_bytes()) for p in target.rglob('*') if p.is_file()}
    assert actual==expected,'patched files do not reproduce candidate'
    result=dict(status='PASS',files=len(expected),changed_files=len(changes),byte_exact=True,
        baseline_owner_untouched=True,source_zip_sha256=export['source_zip_sha256'],target=str(target))
    (target.parent/'REPRODUCTION.json').write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps(result,ensure_ascii=False))


if __name__=='__main__':main()
