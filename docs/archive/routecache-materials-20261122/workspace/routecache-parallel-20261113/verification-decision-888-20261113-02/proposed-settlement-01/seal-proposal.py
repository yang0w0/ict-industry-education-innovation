"""Seal only this new proposal; never change old evidence."""
import hashlib
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent


def write(name, value):
    (ROOT / name).write_text(json.dumps(value, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')


def main():
    assert not (ROOT / 'DELIVERY.json').exists(), 'Already published; no reseal.'
    result = subprocess.run([sys.executable, '-B', str(ROOT / 'verify_proposal.py')],
                            capture_output=True, text=True, check=True)
    (ROOT / 'OFFLINE-VALIDATION.log').write_text(result.stdout, encoding='utf-8')
    write('VALIDATION.json', json.loads(result.stdout))
    files = {p.name: hashlib.sha256(p.read_bytes()).hexdigest()
             for p in sorted(ROOT.iterdir()) if p.is_file() and p.name not in ['FILES-SHA256.json', 'DELIVERY.json']}
    write('FILES-SHA256.json', files)
    write('DELIVERY.json', {
        'status': 'PROPOSED_SETTLEMENT_NOT_EXECUTED', 'label': '拟核销、未执行',
        'manifest': 'FILES-SHA256.json',
        'manifest_sha256': hashlib.sha256((ROOT / 'FILES-SHA256.json').read_bytes()).hexdigest(),
        'payload_files': len(files), 'decision_rows': 34, 'original_gap_rows': 29,
        'original_finance_delivery_sha256': '028073609d5ee026cbea0e56f266d23d18610b350b5a4969707d3d8166a0d164',
        'resource_supplement_delivery_sha256': '6496fe3a56efcf95c6944a47fa0072c0c126abcefcc4c724d6cf73adff83b422',
        'key_files': {name: files[name] for name in ['PROPOSED-SETTLEMENT-TABLE.json', 'DECISION-GAP-INDEX.json',
                    'OWNING-AUTHORITY.json', 'FUTURE-MEASUREMENT-PLAN.json', 'CONSOLIDATED-SOURCE-REQUESTS.json',
                    'PENDING-ITEM-VIEW.json', 'VALIDATION.json']},
        'canonical_replayed': False, 'current_charge_or_currency_amount': None,
        'ledger_writes': 0, 'refunds': 0, 'funding_transfers': 0, 'new_machine_runs': 0,
        '891_preparation_waits_for_currency': False,
        'current_actual_user_financial_decisions_required': [],
        'publication_rule': 'Immutable; later owner documents require separate supplement, never overwrite this snapshot.'})
    print(json.dumps({'payload_files': len(files),
        'delivery_sha256': hashlib.sha256((ROOT / 'DELIVERY.json').read_bytes()).hexdigest(),
        'manifest_sha256': hashlib.sha256((ROOT / 'FILES-SHA256.json').read_bytes()).hexdigest()}, ensure_ascii=True))


if __name__ == '__main__':
    main()
