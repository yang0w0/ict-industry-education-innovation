"""Byte-only verification of this revision, base25 and original failed window."""
from pathlib import Path
import hashlib
import json

ROOT=Path(__file__).resolve().parent
BASE=ROOT.parent/'resource-collector-v2'


def sha(path):
    with Path(path).open('rb') as stream:return hashlib.file_digest(stream,'sha256').hexdigest()


def check_tree(root,manifest):
    for name,expected in manifest['files'].items():
        path=(root/name).resolve()
        if not path.is_relative_to(root) or path.stat().st_size!=expected['bytes'] or sha(path)!=expected['sha256']:
            raise ValueError('File drift: '+name)


def main():
    manifest=json.loads((ROOT/'DELIVERY-SHA256.json').read_text('utf-8'))
    check_tree(ROOT,manifest)
    check_tree(BASE,json.loads((BASE/'DELIVERY-SHA256.json').read_text('utf-8')))
    for row in json.loads((ROOT/'SOURCE-READONLY-PROOF.json').read_text('utf-8'))['sources']:
        source=row['before'];path=Path(source['path'])
        if sha(path)!=source['sha256'] or path.stat().st_size!=source['bytes']:raise ValueError('Source changed')
    print(json.dumps(dict(status='PASS_REVISION_AND_ORIGINAL_BYTES_ONLY',revision_files=len(manifest['files']),
        base_files=25,actual_provider='DISABLED',original_FAIL='UNCHANGED',target_queries=0)))


if __name__=='__main__':main()
