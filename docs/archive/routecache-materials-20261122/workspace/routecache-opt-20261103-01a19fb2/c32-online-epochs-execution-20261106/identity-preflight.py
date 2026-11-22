"""Read-only frozen identities and current ledger; never activates services."""
from pathlib import Path
from datetime import datetime, timezone
import hashlib
import json

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
APPROVED_SHA = '665d72da8d2f683b73e052bfb9a96a759182d706b3dc5e26b7e9f50b46f55e69'


def read(p):
    return json.loads(Path(p).read_text(encoding='utf-8-sig'))


def identity(p):
    p = Path(p)
    with p.open('rb') as stream:
        digest = hashlib.file_digest(stream, 'sha256').hexdigest()
    return dict(path=str(p), bytes=p.stat().st_size, sha256=digest)


def check(row):
    actual = identity(row['path'])
    assert actual['sha256'] == row['sha256'], row['path']
    assert actual['bytes'] == row['bytes'], row['path']


def main():
    plan = ROOT / 'c32-online-epochs-space-plan-20261106/file-plan.json'
    assert identity(plan)['sha256'] == APPROVED_SHA
    assert len(read(plan)['files']) == 16
    candidate = read(ROOT / 'c32-online-epochs-candidate-20261106/source-identity.json')
    for row in candidate['source_inputs'] + [candidate['binary']]:
        check(row)
    race = ROOT / 'c32-online-epochs-abba-20261106/race/race-result.json'
    receipt = read(race)
    assert receipt['verdict'] == 'PASS' and receipt['negative_control_DATA_RACE_observed']
    freeze_dir = ROOT / 'c32-online-epochs-abba-20261106/adjudication'
    for row in read(freeze_dir / 'freeze-v2.json')['artifacts']:
        check(dict(row, path=str(freeze_dir / row['name'])))
    ledger = ROOT / 'load-ledger.jsonl'
    rows = [json.loads(line) for line in ledger.read_text(encoding='utf-8-sig').splitlines() if line]
    charged = [r['charged_total_seconds'] for r in rows if 'charged_total_seconds' in r][-1]
    result = dict(at_utc=datetime.now(timezone.utc).isoformat(), approved_file_plan=identity(plan),
        approved_scope_count=16, candidate_source_inputs_verified=len(candidate['source_inputs']),
        candidate_binary=identity(candidate['binary']['path']), race_reused=identity(race),
        race_rerun=False, ledger=identity(ledger), charged_total_seconds=charged,
        protected_seconds=14640, C64_reserved_seconds=1000,
        unreserved_seconds=86400-charged-14640-1000, new_reserved_seconds=0, new_charge_seconds=0)
    (HERE / 'initial-identity-budget.json').write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding='utf-8')
    print(json.dumps({k:result[k] for k in ['approved_scope_count','candidate_source_inputs_verified','charged_total_seconds','unreserved_seconds']}))


if __name__ == '__main__':
    main()
