"""Read-only checksum validation for this frozen admission delta."""
import hashlib
import json
from pathlib import Path


def main():
    root=Path(__file__).resolve().parent
    files=json.loads((root/'DELIVERY-SHA256.json').read_text('utf8'))['files']
    for relative,expected in files.items():
        path=(root/relative).resolve()
        if not path.is_relative_to(root) or not path.is_file():raise ValueError('Invalid member: '+relative)
        with path.open('rb') as stream:actual=hashlib.file_digest(stream,'sha256').hexdigest()
        if actual!=expected['sha256'] or path.stat().st_size!=expected['bytes']:
            raise ValueError('Changed member: '+relative)
    print(json.dumps(dict(status='PASS',files=len(files),formal_execution='NOT_RUN')))


if __name__=='__main__':main()
