"""Verify the frozen local acceptance preparation delivery, without writing files."""
import json
from pathlib import Path

from independent_metrics import require, sha


def main():
    root = Path(__file__).resolve().parent
    seal = json.loads((root/'DELIVERY-SHA256.json').read_text(encoding='utf8'))
    for relative, expected in seal['files'].items():
        path = (root/relative).resolve()
        require(path.is_relative_to(root), 'delivery path escapes acceptance directory')
        require(path.is_file() and path.stat().st_size == expected['bytes'] and
                sha(path) == expected['sha256'], 'delivery mismatch: '+relative)
    print(json.dumps(dict(status='PASS', files=len(seal['files']),
                          formal_execution='NOT_RUN', ledger_writes=0)))


if __name__ == '__main__':
    main()
