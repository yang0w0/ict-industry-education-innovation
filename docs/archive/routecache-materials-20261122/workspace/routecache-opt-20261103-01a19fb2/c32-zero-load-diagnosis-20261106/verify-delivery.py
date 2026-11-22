"""Validate this diagnostic delivery, exact inputs and CSV populations; no load."""
import csv
import hashlib
import json
import math
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent


def read(relative):
    return json.loads((HERE / relative).read_text(encoding='utf-8-sig'))


def identity(path):
    path = Path(path)
    with path.open('rb') as stream:
        digest = hashlib.file_digest(stream, 'sha256').hexdigest()
    return {'path': str(path), 'bytes': path.stat().st_size, 'sha256': digest}


def median(values):
    values = sorted(values)
    n = len(values)
    return (values[(n - 1) // 2] + values[n // 2]) / 2


def main():
    for transient in ('guard-source/go-cache', 'guard-source/go-tmp'):
        assert not (HERE / transient).exists(), f'Clean owned transient first: {transient}'
    checks = {}
    for stage in ('before', 'after'):
        audit = read(f'identity-{stage}.json')
        assert audit['count'] == audit['matched'] == 427 and not audit['issues']
        checks[f'original_identity_{stage}'] = '427/427'
    assert read('identity-before.json')['frozen_index'] == read('identity-after.json')['frozen_index']
    inputs = []
    inputs += read('guard-source/source-input-index.json')['inputs']
    inputs += read('guard-logs/input-sha256.json')
    inputs += read('p50/input-identities.json')
    unique = {}
    for expected in inputs:
        path = expected['path']
        if path not in unique:
            unique[path] = identity(path)
        actual = unique[path]
        assert actual['bytes'] == expected['bytes'] and actual['sha256'] == expected['sha256'], path
        if expected.get('frozen_expected_sha256'):
            assert actual['sha256'] == expected['frozen_expected_sha256'], path
    checks['unique_input_hashes_verified'] = len(unique)
    mechanism = read('guard-source/mechanism-test-receipt.json')
    assert mechanism['exit_code'] == 0
    assert mechanism['production_sha256'] == mechanism['expected_sha256'] == mechanism['copied_sha256']
    assert (HERE / 'guard-source/mechanism-test.log').read_text(encoding='utf-8').count('--- PASS:') == 3
    checks['real_guard_controlled_clock_tests'] = '3/3 PASS (isolated, compile stubs for unused integration)'
    guard = read('guard-logs/guard-summary.json')
    assert guard['measured_MISS'] == 16282 and guard['measured_HIT'] == 3746
    assert guard['accepted_history_vs_all_evaluation_snapshot_mismatches'] == 0
    assert sum(guard['reason_counts'].values()) == 16282
    assert guard['coverage_ladder']['both_nodes_supported'] == 740
    assert guard['coverage_ladder']['actually_redirected_to_different_backend'] == 733
    assert guard['continuous_unsupported']['MISS'] == guard['continuous_unsupported']['chosen_equals_S1_original'] == 14659
    checks['guard_snapshots'] = 'All 15,736 evaluation snapshots matched reconstructed history; 0 mismatch'
    p50 = read('p50/analysis.json')
    assert p50['counts'] == {'D': 11807, 'G': 20028, 'common': 11807, 'G_extra': 8221, 'D_only': 0}
    counts = {}
    for arm in ('D', 'G'):
        with (HERE / f'p50/requests-{arm}.csv').open(encoding='utf-8-sig', newline='') as stream:
            rows = list(csv.DictReader(stream))
        counts[arm] = len(rows)
        assert len(rows) == p50['counts'][arm]
        for field, native in [('ttft_ms', 'time_to_first_token'), ('tpot_ms', 'inter_token_latency')]:
            measured = median([float(row[field]) for row in rows])
            assert math.isclose(measured, p50['native_values'][arm][native]['p50'], abs_tol=1e-7), (arm, field)
    with (HERE / 'p50/paired-requests.csv').open(encoding='utf-8-sig', newline='') as stream:
        paired_count = sum(1 for _ in csv.DictReader(stream))
    assert paired_count == 11807
    assert sum(v['n'] for k, v in p50['paired'].items() if k != 'ALL_COMMON') == 11807
    checks['full_request_csv_population'] = counts
    checks['paired_request_csv_population'] = paired_count
    checks['native_medians_independently_recomputed_from_full_CSV'] = True
    mock = read('mock-source-identity.json')
    assert mock['all_assertions_passed']
    assert identity(HERE / 'mock-main.frozen.go.txt')['sha256'] == mock['source']['sha256']
    for key in ('binary', 'release_manifest', 'source_manifest'):
        assert identity(mock[key]['path'])['sha256'] == mock[key]['sha256']
    checks['mock_packaged_source_identity'] = True
    result = {
        'at_utc': datetime.now(timezone.utc).isoformat(), 'passed': True, 'checks': checks,
        'new_performance_load_seconds': 0, 'production_changes': False,
        'git_commit_push_deploy': False, 'B24_retained': True,
        'budget': {'charged_total': 61562, 'limit': 86400, 'protected': 14640, 'C64_reserved': 1000, 'unreserved': 9198},
        'limitations': ['No production integration or performance test; guard mechanism tests use compile scaffolding.',
                        'Pairing diagnoses observed trajectories; it does not identify causal component effects.'],
    }
    (HERE / 'validation.json').write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding='utf-8')
    artifacts = [identity(path) for path in sorted(HERE.rglob('*')) if path.is_file() and path.name != 'evidence-index.json']
    index = {
        'schema': 'RouteCache_C32_zero_load_diagnosis_v1', 'at_utc': result['at_utc'],
        'entrypoint': str(HERE / 'DIAGNOSIS.md'), 'new_charge_seconds': 0,
        'original_frozen_index': read('identity-after.json')['frozen_index'],
        'inputs': list(unique.values()), 'mock_packaged_source_binding': mock,
        'artifacts': artifacts, 'artifact_count_excluding_self': len(artifacts),
        'artifact_bytes_excluding_self': sum(x['bytes'] for x in artifacts), 'self_excluded': True,
    }
    (HERE / 'evidence-index.json').write_text(json.dumps(index, ensure_ascii=False, indent=2), encoding='utf-8')
    print(json.dumps({'passed': True, 'checks': checks, 'artifacts': len(artifacts), 'artifact_bytes': index['artifact_bytes_excluding_self']}, ensure_ascii=False))


if __name__ == '__main__':
    main()
