import datetime as dt
import hashlib
import json
from pathlib import Path, PureWindowsPath

ROOT = Path(__file__).resolve().parent


def read(name):
    return json.loads((ROOT / name).read_text(encoding='utf-8'))


def write(name, value):
    (ROOT / name).write_text(json.dumps(value, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')


def sha(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


comparison, audit = read('comparison.json'), read('independent-review.json')
assert comparison['measurement_integrity_pass'] and audit['measurement_integrity_pass']
assert comparison['state'] == audit['state'] == 'MEASURED_WITH_SHUTDOWN_ERRORS'
assert not comparison['all_checks_pass'] and not audit['all_checks_pass']
arms = comparison['arms']
assert len(arms) == 4 and all(row['errors'] == row['wrong_reuse'] == row['new_reuse'] == 0 for row in arms.values())
failures = {name: {'events': row['shutdown_events'], 'gateway_close': next(
    value for key, value in row['process_closures'].items() if PureWindowsPath(key).as_posix() == 'instance/closed.json')}
    for name, row in arms.items() if row['shutdown_events']}
assert set(failures) == {'gateway_r1', 'gateway_r2'}
write('FINAL-RECEIPT.json', {
    'at_utc': dt.datetime.now(dt.timezone.utc).isoformat(),
    'measurement_completed': True, 'measurement_integrity_pass': True,
    'full_run_health_pass': False, 'all_checks_pass': False, 'state': comparison['state'],
    'concurrency': 32, 'dispatch_seconds_per_arm': 60, 'rounds': 2,
    'order': ['baseline_r1', 'gateway_r1', 'gateway_r2', 'baseline_r2'],
    'total_requests': sum(row['requests'] for row in arms.values()),
    'main_HTTP_errors': 0, 'wrong_reuse': 0, 'NEW_reuse': 0,
    'comparison': comparison['comparison'], 'shutdown_failures': failures,
    'report': 'REPORT.md', 'independent_review': 'independent-review.json',
    'initial_startup_failure_retained': '../aiperf-full-c32-2round-20261113-01',
    'initial_report_retained': 'before-report-review',
    'source_and_original_bank_unchanged': True,
    'measurement_repeated_after_report_review': False,
    'sustained_throughput_verified': False, 'real_model_performance_verified': False,
    'next_step_prompt_not_executed': 'NEXT-STEP.txt',
})
prefixes = tuple(f'isolated/{arm}/{folder}/' for arm in ('G1', 'G2')
                 for folder in ('storage_path', 'snapshots_path', 'temp_path'))
files = {path.relative_to(ROOT).as_posix(): sha(path) for path in sorted(ROOT.rglob('*'))
         if path.is_file() and path.name != 'delivery-sha256.json' and '__pycache__' not in path.parts
         and not path.relative_to(ROOT).as_posix().startswith(prefixes)}
write('delivery-sha256.json', {
    'at_utc': dt.datetime.now(dt.timezone.utc).isoformat(), 'file_count': len(files),
    'excluded': ['delivery-sha256.json', '**/__pycache__/**',
                 'isolated/G*/storage_path/**', 'isolated/G*/snapshots_path/**', 'isolated/G*/temp_path/**'],
    'exclusion_reason': 'Private mutable Qdrant data is retained locally; qualified copy manifests and before/after logical ID-payload-float32 fingerprints are sealed instead.',
    'files': files,
})
assert all(sha(ROOT / name) == digest for name, digest in files.items())
print(json.dumps({'state': comparison['state'], 'requests': sum(row['requests'] for row in arms.values()),
                  'main_errors': 0, 'wrong_reuse': 0, 'sealed_files': len(files), 'verified': True}))
