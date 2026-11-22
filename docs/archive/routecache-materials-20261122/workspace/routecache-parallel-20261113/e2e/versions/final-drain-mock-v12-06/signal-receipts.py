"""Bind original full-Go signal artifacts to this exact qualified executable."""
from pathlib import Path
from prepare import ROOT, read, sha


def collect(out, binaries):
    expected = read(ROOT / 'GO-SHA256.json')
    rows = []
    for path in (out / 'artifacts/signal').rglob('receipt.json'):
        row = read(path)
        identity = row['gateway_identity']
        assert row['passed'] is True and row['helper_reaped'] is True and row['forced_cleanup'] is False
        assert row['dependency_active_after_reap'] == 0 and not row['mock_errors']
        assert row['test_source_unchanged'] is True and identity['injected'] is True
        assert identity['expected_SHA_verified'] is True and identity['provided_production_equals_current'] is True
        assert Path(identity['path']).resolve() == (ROOT / 'bin/gateway.exe').resolve()
        assert identity['sha256'] == sha(Path(identity['path'])) == binaries['gateway.exe']
        assert read(Path(identity['source_go_manifest_path'])) == expected
        assert read(path.parent / 'source-go-after.json') == expected
        assert read(Path(identity['provided_source_manifest_path'])) == read(ROOT / 'FILES-SHA256.json')
        assert sha(path.parent / 'gateway.log') == row['raw_log_sha256']
        assert 0 <= row['signal_to_exit_ms'] <= 10000
        case = row['case']
        assert row['exit_code'] == (0 if case == 'success' else 1)
        if case == 'success':
            assert row['unique_puts'] == row['put_points'] == 12
        elif case == 'embedding503':
            assert row['embedding_503'] == 12 and row['unique_puts'] == 0
        elif case == 'put503':
            assert row['put_503'] == 12 and row['unique_puts'] == 0
        elif case == 'total_budget_timeout':
            assert 0 < row['unique_puts'] < 12
        else:
            raise AssertionError('Unexpected signal case: ' + case)
        rows.append({'case': case, 'pid': row['pid'], 'exit_code': row['exit_code'],
            'expected_negative_exit': case != 'success', 'unique_puts': row['unique_puts'],
            'helper_reaped': True, 'forced_cleanup': False, 'dependency_active_after_reap': 0,
            'binary_sha256': identity['sha256'], 'receipt_sha256': sha(path),
            'raw_log_sha256': row['raw_log_sha256'], 'path': str(path)})
    assert len(rows) == 4 and {r['case'] for r in rows} == {'success','embedding503','put503','total_budget_timeout'}
    return rows
