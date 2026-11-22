"""Verify exact historical identities and unchanged performance ledger, read-only."""
from pathlib import Path
from datetime import datetime, timezone
import hashlib
import json

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent


def sha(path):
    with Path(path).open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def main():
    baseline = json.loads((HERE / 'baseline-identity.json').read_text(encoding='utf-8-sig'))
    frozen_index = ROOT / 'c32-toolchain-fixed-20261106/evidence-index.json'
    index = json.loads(frozen_index.read_text(encoding='utf-8-sig'))
    records = index['files'] + index['references']
    issues = []
    for record in records:
        path = Path(record['path'])
        if not path.is_file() or path.stat().st_size != record['bytes'] or sha(path) != record['sha256']:
            issues.append(str(path))
    receipt = json.loads((ROOT / 'dg22-parser-pair-20261105/prepare/build-receipt.json').read_text(encoding='utf-8-sig'))
    for path, expected in receipt['source_before']['production_go_and_module_files'].items():
        if sha(path) != expected:
            issues.append(path)
    ledger = baseline['ledger_before']
    assert sha(ledger['path']) == ledger['sha256']
    assert Path(ledger['path']).stat().st_size == ledger['bytes']
    assert not issues, issues
    result = {
        'at_utc': datetime.now(timezone.utc).isoformat(), 'passed': True,
        'historical_index': {'path': str(frozen_index), 'sha256': sha(frozen_index)},
        'historical_index_files_and_references': len(records),
        'original_production_source_files': len(receipt['source_before']['production_go_and_module_files']),
        'ledger_unchanged': ledger, 'new_performance_charge_seconds': 0,
        'charged_total': 61562, 'limit': 86400, 'protected': 14640,
        'C64_reserved': 1000, 'unreserved': 9198, 'performance': 'NOT_RUN',
    }
    (HERE / 'frozen-input-verification.json').write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding='utf-8')
    print(json.dumps(result, ensure_ascii=False))


if __name__ == '__main__':
    main()
