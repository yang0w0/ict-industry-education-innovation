"""Seal this offline field review; no original artifacts are rewritten."""
import hashlib
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent


def h(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def write(name, value):
    (ROOT / name).write_text(json.dumps(value, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')


def main():
    assert not (ROOT / 'DELIVERY.json').exists()
    anchors = []
    for name, expected in [('quota-comparability', 'fa0f9b91e75608b93459d4bc3511b0bc159f2ab899c9547e0e1cda9649103908'),
        ('quota-comparability-supplement-01', '2a85532efe0709c7c56461b44de0f58321a6fa2a59959ca6b7bdf15f910cac1f'),
        ('quota-comparability-supplement-02', '35080b11d908249b91f599be23d32c035154bf09508b51ccc85eda97b5442dd7')]:
        folder = ROOT.parent / name
        assert h(folder / 'DELIVERY.json') == expected
        delivery = json.loads((folder / 'DELIVERY.json').read_text(encoding='utf-8'))
        assert h(folder / 'FILES-SHA256.json') == delivery['manifest_sha256']
        manifest = json.loads((folder / 'FILES-SHA256.json').read_text(encoding='utf-8'))
        assert all(h(folder / filename) == digest for filename, digest in manifest.items())
        anchors.append({'directory': str(folder), 'delivery_sha256': expected, 'payloads_unchanged': len(manifest)})
    write('FROZEN-PACKAGE-ANCHORS.json', anchors)
    checked = subprocess.run([sys.executable, '-B', str(ROOT / 'verify_review.py')], capture_output=True, text=True, check=True)
    write('VALIDATION.json', {**json.loads(checked.stdout), 'old_payloads_unchanged': [19, 7, 7],
        'method': 'Existing raw same-ID join, field/unit counts, original rule-source SHA/keys and evidence integrity only; not runtime performance qualification'})
    files = {p.name: h(p) for p in sorted(ROOT.iterdir()) if p.is_file() and p.name not in ['FILES-SHA256.json', 'DELIVERY.json']}
    write('FILES-SHA256.json', files)
    write('DELIVERY.json', {'status': 'ORIGINAL_RULES_AND_SAME_ID_NATIVE_FIELD_REVIEW_COMPLETE_FORMAL_ADAPTER_UNKNOWN',
        'payload_files': len(files), 'manifest_sha256': h(ROOT / 'FILES-SHA256.json'),
        'key_files': {name: files[name] for name in ['SAME-ID-FIELD-REVIEW.json', 'REQUEST-FIELD-MAPPING.csv',
            'ORIGINAL-CONTRACT-BINDING.json', 'CONDITIONAL-NORMALIZATION-RULES.json', 'VALIDATION.json']},
        'original_linear_population_unit_rule_source': 'LOCKED_ACTUAL_PLAN_VERIFIED',
        'final_native_schema_adapter': 'UNKNOWN_NOT_BOUND', 'formal_TPOT': 'UNKNOWN', 'formal_PASS': False,
        'prior19_7_7_unchanged': True, 'new_runtime_or_financial_actions': 0,
        'E2E_W1_failure_closeout_blocked': False})
    assert all(h(ROOT / name) == digest for name, digest in files.items())
    print(json.dumps({'status': 'PASS', 'payload_files': len(files),
        'delivery_sha256': h(ROOT / 'DELIVERY.json'), 'manifest_sha256': h(ROOT / 'FILES-SHA256.json'),
        'key_files': json.loads((ROOT / 'DELIVERY.json').read_text(encoding='utf-8'))['key_files']}))


if __name__ == '__main__':
    main()
