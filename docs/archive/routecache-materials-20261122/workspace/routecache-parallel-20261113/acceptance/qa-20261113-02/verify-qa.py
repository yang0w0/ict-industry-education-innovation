"""Read-only verification of the incremental QA delivery."""
import hashlib
import json
from pathlib import Path


def main():
    root=Path(__file__).resolve().parent
    seal=json.loads((root/'DELIVERY-SHA256.json').read_text(encoding='utf8'))
    for relative,expected in seal['files'].items():
        path=(root/relative).resolve()
        if not path.is_relative_to(root) or not path.is_file():
            raise ValueError('Invalid delivery member: '+relative)
        with path.open('rb') as stream:
            actual=hashlib.file_digest(stream,'sha256').hexdigest()
        if actual!=expected['sha256'] or path.stat().st_size!=expected['bytes']:
            raise ValueError('Delivery bytes changed: '+relative)
    print(json.dumps(dict(status='PASS',files=len(seal['files']),formal_admission='NO_GO')))


if __name__=='__main__':
    main()
