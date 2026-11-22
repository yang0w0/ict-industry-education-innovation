"""Read-only verification of exact frozen index paths; never launches services."""
import argparse
import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
INDEX = ROOT / 'c32-toolchain-fixed-20261106/evidence-index.json'


def digest(path):
    h = hashlib.sha256()
    with path.open('rb') as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b''):
            h.update(chunk)
    return h.hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out', default='identity-before.json')
    args = parser.parse_args()
    index = json.loads(INDEX.read_text(encoding='utf-8-sig'))
    rows = []
    for record in index['files'] + index['references']:
        path = Path(record['path'])
        row = dict(record)
        row['exists_now'] = path.is_file()
        if row['exists_now']:
            row['actual_bytes'] = path.stat().st_size
            row['actual_sha256'] = digest(path)
            row['match'] = (row['actual_bytes'] == row['bytes'] and
                            row['actual_sha256'] == row['sha256'])
        else:
            row['match'] = False
        rows.append(row)
    result = {
        'scope': 'Exact 415 frozen delivery files + 12 references; no repository scan',
        'at_utc': datetime.now(timezone.utc).isoformat(),
        'frozen_index': {'path': str(INDEX), 'sha256': digest(INDEX)},
        'count': len(rows), 'matched': sum(r['match'] for r in rows),
        'issues': [r for r in rows if not r['match']], 'files': rows,
        'performance_load_started': False, 'new_charge_seconds': 0,
    }
    output = HERE / args.out
    if output.parent.resolve() != HERE:
        raise ValueError('Output must stay in the diagnostic directory')
    output.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding='utf-8')
    print(json.dumps({k: result[k] for k in ('count', 'matched', 'issues')}, ensure_ascii=False))
    if result['issues']:
        raise SystemExit(1)


if __name__ == '__main__':
    main()
