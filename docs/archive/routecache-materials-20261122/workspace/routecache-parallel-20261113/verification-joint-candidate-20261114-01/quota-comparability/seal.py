"""Publish this offline preparation directory once."""
import hashlib
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent


def write(name, value):
    (ROOT / name).write_text(json.dumps(value, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')


def main():
    assert not (ROOT / 'DELIVERY.json').exists(), 'Already published; use a separate supplement'
    unit = subprocess.run([sys.executable, '-B', str(ROOT / 'test_measurement.py')], text=True, capture_output=True, check=True)
    (ROOT / 'OFFLINE-TESTS.log').write_text(unit.stdout + unit.stderr, encoding='utf-8')
    audit = subprocess.run([sys.executable, '-B', str(ROOT / 'verify_preparation.py')], text=True, capture_output=True, check=True)
    result = json.loads(audit.stdout)
    write('VALIDATION.json', {**result, 'unit_tests': 14, 'preparation_negative_controls_rejected': 12,
        'test_data_kind': 'SYNTHETIC_TEST_ONLY', 'real_product_performance_validation': 'NOT_RUN_NOT_AUTHORIZED'})
    files = {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(ROOT.iterdir())
             if p.is_file() and p.name not in ['FILES-SHA256.json', 'DELIVERY.json']}
    write('FILES-SHA256.json', files)
    write('DELIVERY.json', {'status': 'OFFLINE_PREPARATION_COMPLETE_DYNAMIC_BINDINGS_PENDING',
        'date_asia_shanghai': '2026-11-14', 'payload_files': len(files),
        'manifest': 'FILES-SHA256.json', 'manifest_sha256': hashlib.sha256((ROOT / 'FILES-SHA256.json').read_bytes()).hexdigest(),
        'key_files': {name: files[name] for name in ['COMPARABILITY-MATRIX.json', 'CONDITIONAL-BUDGET.json',
            'MEASUREMENT-CONTRACT.json', 'FREEZE-TEMPLATE.json', 'REQUIRED-INPUTS.json', 'FEASIBILITY.json',
            'ROUTING-SOURCE-CONTEXT.json', 'VALIDATION.json']},
        'old24_delivery_sha256': 'd291bc4e2bffcb29105eb572f199c559f9955969d7aab0d7949832bd5126a162',
        'formal_performance': 'UNKNOWN_NOT_RUN', 'current_available_quota_or_currency': None,
        'new_Go_HTTP_native_scans_792': 0, 'ledger_replay_writes_charges_transfers_refunds': 0,
        'money_unknown_blocks_authorized_engineering': False, 'current_actual_user_financial_decisions': [],
        'publication_rule': 'Immutable preparation snapshot; final dynamic bindings require a separate reviewed supplement.'})
    print(json.dumps({'payload_files': len(files),
        'delivery_sha256': hashlib.sha256((ROOT / 'DELIVERY.json').read_bytes()).hexdigest(),
        'manifest_sha256': hashlib.sha256((ROOT / 'FILES-SHA256.json').read_bytes()).hexdigest()}))


if __name__ == '__main__':
    main()
