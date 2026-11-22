"""Validate file receipts only; no measurement, controller or kernel imports."""
from pathlib import Path
import hashlib
import json

ROOT=Path(__file__).resolve().parent


def sha(path):
    with Path(path).open('rb') as stream:return hashlib.file_digest(stream,'sha256').hexdigest()


def main():
    manifest=json.loads((ROOT/'DELIVERY-SHA256.json').read_text('utf-8'))
    for name,want in manifest['files'].items():
        path=(ROOT/name).resolve()
        if not path.is_relative_to(ROOT) or path.stat().st_size!=want['bytes'] or sha(path)!=want['sha256']:
            raise ValueError('Delivery byte drift: '+name)
    for source in json.loads((ROOT/'SOURCE-INDEX.json').read_text('utf-8'))['sources']:
        path=Path(source['path'])
        if path.stat().st_size!=source['bytes'] or sha(path)!=source['sha256']:raise ValueError('Original source drift')
    identity=json.loads((ROOT/'CONTROLLER-AUTHORITY-INTEGRATION.json').read_text('utf-8'))
    for row in identity['original_controller_modules']:
        for ref in [row['source'],row['copy']]:
            if sha(ref['path'])!=ref['sha256']:raise ValueError('Existing controller module drift')
    print(json.dumps(dict(status='PASS_FILE_INTEGRITY_ONLY_NOT_MEASUREMENT',files=len(manifest['files']),
        existing_controller_modules=17,real_provider='DISABLED',target_queries=0,collector_runs=0)))


if __name__=='__main__':main()
