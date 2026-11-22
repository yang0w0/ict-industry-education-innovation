"""Verify immutable inputs and seal the storage-gated, unexecuted ABBA result."""
from pathlib import Path
from datetime import datetime, timezone
import csv
import hashlib
import json

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent


def read(path):
    return json.loads(Path(path).read_text(encoding='utf-8-sig'))


def identity(path):
    path = Path(path)
    with path.open('rb') as stream:
        digest = hashlib.file_digest(stream, 'sha256').hexdigest()
    return {'path': str(path), 'bytes': path.stat().st_size, 'sha256': digest}


def verify(record):
    actual = identity(record['path'])
    assert actual['sha256'] == record['sha256'], record['path']
    if 'bytes' in record:
        assert actual['bytes'] == record['bytes'], record['path']


def save(name, value):
    (HERE / name).write_text(json.dumps(value, ensure_ascii=False, indent=2), encoding='utf-8')


def main():
    candidate = ROOT / 'c32-online-epochs-candidate-20261106'
    source = read(candidate / 'source-identity.json')
    for record in source['source_inputs'] + [source['binary']]:
        verify(record)
    old = read(ROOT / 'c32-toolchain-fixed-20261106/evidence-index.json')
    for record in old['files'] + old['references']:
        verify(record)
    race = read(HERE / 'race/race-result.json')
    assert race['verdict'] == 'PASS' and race['negative_control_DATA_RACE_observed']
    formal_log = (HERE / 'race/candidate-fixed-internal-race.log').read_text(encoding='utf-8')
    assert sum(line.startswith('--- PASS:') for line in formal_log.splitlines()) == 21
    assert 'WARNING: DATA RACE' not in formal_log
    assert 'WARNING: DATA RACE' in (HERE / 'race/smoke-final-negative.log').read_text(encoding='utf-8')
    assert race['source_matches_freeze'] and race['candidate_normal_binary_unchanged']
    assert race['process_cleanup']['active_count'] == 0
    verify(race['old_failure_preserved'])
    freeze = read(HERE / 'adjudication/freeze-v2.json')
    for record in freeze['artifacts']:
        verify({'path': str(HERE / 'adjudication' / record['name']), **record})
    verify(freeze['prior_preregistration_unchanged_identity'])
    admission = read(HERE / 'final-resource/resource-preflight.json')
    stock = read(HERE / 'final-resource/stock-current.json')
    assert not admission['verdict']['admitted']
    assert admission['verdict']['failures'] == ['aggregate_early_gate']
    assert not stock['errors']
    roots = {str(Path(row['root']).resolve()).lower() for row in stock['roots']}
    old_roots = read(ROOT / 'dg22-parser-pair-20261105/runner-v3/inventory-roots.json')['roots']
    assert {str(Path(p).resolve()).lower() for p in old_roots}.issubset(roots)
    assert sum(row['unique_logical_bytes'] for row in stock['roots']) == stock['logical_bytes']
    assert sum(row['unique_allocated_bytes'] for row in stock['roots']) == stock['allocated_bytes']
    assert admission['shortfall_bytes'] == admission['gate_bytes'] + admission['group_projected_bytes'] - admission['limit_bytes']
    ledger = identity(ROOT / 'load-ledger.jsonl')
    assert ledger == read(HERE / 'initial-identity.json')['ledger_before']
    cache = candidate / 'scratch/go-cache'
    cache_files = [path for path in cache.rglob('*') if path.is_file()]
    resources = {'final_snapshot': identity(HERE / 'final-resource/stock-current.json'),
        'inventory_entries': len(stock['roots']), 'unique_roots': len(roots), 'original_roots_preserved': len(old_roots),
        'logical_bytes': stock['logical_bytes'], 'allocated_bytes': stock['allocated_bytes'],
        'gate_bytes': admission['gate_bytes'], 'gate_limit_bytes': admission['limit_bytes'],
        'group_projected_bytes': admission['group_projected_bytes'], 'shortfall_bytes': admission['shortfall_bytes'],
        'inventory_errors': [], 'scan_is_atomic': stock['scan_is_atomic'],
        'candidate_shared_cache_now_files': len(cache_files),
        'candidate_shared_cache_now_logical_bytes': sum(path.stat().st_size for path in cache_files),
        'race_attributed_cache_growth': 'UNKNOWN; no race-start cache snapshot',
        'cache_removed': False, 'historical_evidence_deleted_or_archived': False,
        'stable_prearm_memory_gate': 'NOT_RUN after independent storage NO-GO',
        'inherited_resource_targets_are_performance_criteria': False,
        'performance_rules_authority': identity(HERE / 'adjudication/freeze-v2.json')}
    save('resource-admission-result.json', resources)
    metric_names = ['request_total', 'success', 'errors', 'timeouts', 'cancelled',
                    'ttft_mean_ms', 'ttft_p50_ms', 'ttft_p95_ms', 'ttft_p99_ms',
                    'tpot_mean_ms_per_mock_unit', 'tpot_p50_ms_per_mock_unit', 'tpot_p95_ms_per_mock_unit', 'tpot_p99_ms_per_mock_unit',
                    'successful_rps', 'output_mock_units_per_second', 'HIT', 'MISS', 'correct_HIT', 'origin_work_units']
    arms = [{'arm': label, 'mode': 'frozen' if label.startswith('A') else 'online_epochs',
             'started': False, 'issued_requests': 0, 'status': 'NOT_RUN',
             'reason': 'aggregate_early_gate', 'metrics': {name: None for name in metric_names}}
            for label in ['A1', 'B1', 'B2', 'A2']]
    save('all-arm-metrics.json', {'schema': 'unexecuted_ABBA_metrics_v1', 'null_means': 'NOT_RUN, never zero-valued measured performance', 'arms': arms})
    with (HERE / 'all-arm-metrics.csv').open('w', encoding='utf-8-sig', newline='') as stream:
        writer = csv.DictWriter(stream, fieldnames=['arm', 'mode', 'status', 'issued_requests'] + metric_names)
        writer.writeheader()
        for arm in arms:
            writer.writerow({key: arm[key] for key in ('arm', 'mode', 'status', 'issued_requests')} | arm['metrics'])
    budget = {'ledger': ledger, 'planned_group_maximum_seconds': 5200,
              'actual_group_reserved_seconds': 0, 'actual_new_charge_seconds': 0,
              'charged_total_seconds': admission['charged_total'], 'limit_seconds': 86400,
              'protected_seconds': 14640, 'C64_reserved_seconds': 1000, 'unreserved_seconds': admission['unreserved_seconds'],
              'no_ledger_entry_appended': True, 'failed_performance_starts': 0, 'performance_processes_started': 0}
    save('budget-receipt.json', budget)
    save('process-cleanup.json', {'performance_processes_started': 0, 'performance_cleanup_required': False,
        'race_process_cleanup': race['process_cleanup'], 'other_processes_terminated': 0,
        'dispatch_lock_available_at_resource_probe': admission['dispatch_lock_available_at_probe'],
        'build_or_load_processes_at_final_probe': admission['build_or_load_processes_at_probe']})
    result = {'at_utc': datetime.now(timezone.utc).isoformat(), 'overall': 'NO_GO_STORAGE',
              'race': 'PASS', 'criteria': 'FROZEN_V2', 'performance': 'NOT_RUN',
              'performance_candidate_verdict': 'NOT_EVALUATED', 'pairs': {'A1/B1': 'NOT_EVALUATED', 'A2/B2': 'NOT_EVALUATED'},
              'performance_improvement': 'UNKNOWN', 'candidate_source_changed': False,
              'B24_retained': True, 'resource': resources, 'budget': budget}
    save('result.json', result)
    artifacts = [identity(path) for path in sorted(HERE.rglob('*')) if path.is_file()
                 and path != HERE / 'evidence-index.json' and '__pycache__' not in path.relative_to(HERE).parts]
    save('evidence-index.json', {'schema': 'online_epochs_race_rules_admission_stopped_before_ABBA_v1',
        'at_utc': result['at_utc'], 'entrypoint': str(HERE / 'RESULT.md'), 'status': result['overall'],
        'source_identity': identity(candidate / 'source-identity.json'), 'candidate_binary': source['binary'],
        'artifacts': artifacts, 'artifact_count_excluding_self': len(artifacts),
        'artifact_bytes_excluding_self': sum(record['bytes'] for record in artifacts), 'self_excluded': True})
    print(json.dumps({'race': result['race'], 'overall': result['overall'],
        'unique_roots': len(roots), 'shortfall_bytes': resources['shortfall_bytes'],
        'shared_cache_bytes': resources['candidate_shared_cache_now_logical_bytes'],
        'budget': budget, 'artifacts': len(artifacts)}, ensure_ascii=False))


if __name__ == '__main__':
    main()
