"""Readonly identities; no service, collector, archive or ledger mutation."""
from pathlib import Path
import argparse, hashlib, json, os

HERE = Path(__file__).resolve().parent
BASE = HERE.parent
OLD = BASE / 'c32-online-execution-v5-20261106'


def read(path):
    return json.loads(path.read_text(encoding='utf-8-sig'))


def identity(path):
    with path.open('rb') as stream:
        digest = hashlib.file_digest(stream, 'sha256').hexdigest()
    stat = path.stat()
    return dict(path=str(path), bytes=stat.st_size, sha256=digest, mtime_ns=stat.st_mtime_ns)


def audit():
    index = read(OLD / 'evidence-index.json')
    binding = read(OLD / 'inventory-binding.json')
    records = index['files'] + index['archive_targets'] + index['physical_owner_files'] + binding['artifacts']
    records += [identity(OLD / 'evidence-index.json'), identity(BASE / 'load-ledger.jsonl')]
    unique, failures = {}, []
    for expected in records:
        path = expected['path']
        if path in unique:
            continue
        actual = identity(Path(path))
        unique[path] = actual
        if any(actual[key] != expected[key] for key in ('bytes', 'sha256')):
            failures.append(dict(expected=expected, actual=actual))
    budget = read(OLD / 'final/budget-final.json')
    ledger = unique[str(BASE / 'load-ledger.jsonl')]
    expected_ledger = budget['final_ledger']
    assert all(ledger[key] == expected_ledger[key] for key in ('bytes', 'sha256')), 'Ledger changed'
    assert (budget['charged_after_seconds'], budget['unreserved_seconds'], budget['protected_seconds'], budget['C64_reserved_seconds']) == (64912, 5848, 14640, 1000)
    assert not failures, failures
    return dict(passed=True, checked_files=len(unique), old_evidence_files=len(index['files']),
                original_collector_dependencies=len(binding['artifacts']), failures=failures,
                identities=list(unique.values()), charged_seconds=64912, unreserved_seconds=5848,
                protected_seconds=14640, C64_reserved_seconds=1000,
                new_charge_seconds=0, new_reserved_seconds=0)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('phase', choices=('before', 'after'))
    args = parser.parse_args()
    result = audit()
    if args.phase == 'after':
        before = read(HERE / 'preservation-before.json')
        assert result['identities'] == before['identities'], 'Historical bytes, SHA or mtime changed'
        result['before_after_identical'] = True
    with (HERE / f'preservation-{args.phase}.json').open('x', encoding='utf-8') as stream:
        json.dump(result, stream, ensure_ascii=False, indent=2)
        stream.write('\n')
        stream.flush()
        os.fsync(stream.fileno())
    print(json.dumps({key: value for key, value in result.items() if key != 'identities'}))


if __name__ == '__main__':
    main()
