"""Seal this offline revision only; never activate or mutate old evidence."""
from pathlib import Path
import difflib, hashlib, json, os

HERE = Path(__file__).resolve().parent
OLD = HERE.parent / 'c32-online-execution-v5-20261106'


def identity(path):
    with path.open('rb') as stream:
        digest = hashlib.file_digest(stream, 'sha256').hexdigest()
    return dict(path=str(path), bytes=path.stat().st_size, sha256=digest)


def write(path, value):
    with path.open('x', encoding='utf-8') as stream:
        json.dump(value, stream, ensure_ascii=False, indent=2)
        stream.write('\n'); stream.flush(); os.fsync(stream.fileno())


def main():
    assert not (HERE / 'SOURCE-FREEZE.json').exists(), 'Revision already sealed'
    preserved = json.loads((HERE / 'preservation-after.json').read_text(encoding='utf-8'))
    assert preserved['passed'] and preserved['before_after_identical']
    runs = []
    for directory in sorted((HERE / 'tests').glob('run[0-9][0-9]')):
        result_path = directory / 'result.json'
        result = json.loads(result_path.read_text(encoding='utf-8'))
        runs.append(dict(receipt=identity(result_path), planned=result['planned'], executed=result['executed'],
                         passed=result['passed'], failed=result['failed'], not_run=result['not_run'],
                         successful=result['successful'], wall_seconds=result['wall_seconds']))
    assert runs and runs[-1]['successful']
    last = json.loads(Path(runs[-1]['receipt']['path']).read_text(encoding='utf-8'))
    for expected in last['sources']:
        assert identity(Path(expected['path'])) == expected, 'Source changed after final targeted tests'
    diff = []
    for name in ('diagnostic.py', 'coverage_watch.py'):
        diff.extend(difflib.unified_diff((OLD / name).read_text(encoding='utf-8').splitlines(True),
                                        (HERE / name).read_text(encoding='utf-8').splitlines(True),
                                        fromfile=str(OLD / name), tofile=str(HERE / name)))
    diff.extend(difflib.unified_diff([], (HERE / 'stop_control.py').read_text(encoding='utf-8').splitlines(True),
                                    fromfile='/dev/null', tofile=str(HERE / 'stop_control.py')))
    with (HERE / 'control.patch').open('x', encoding='utf-8') as stream:
        stream.write(''.join(diff)); stream.flush(); os.fsync(stream.fileno())
    names = ('diagnostic.py', 'coverage_watch.py', 'stop_control.py', 'test_stop_control.py',
             'run_stop_tests.py', 'audit_preservation.py', 'seal_revision.py', 'analysis/analyze_failure.py')
    write(HERE / 'SOURCE-FREEZE.json', dict(schema='offline_stop_control_revision_freeze_v1',
        source_artifacts=[identity(HERE / name) for name in names],
        original_source_artifacts=[identity(OLD / name) for name in ('diagnostic.py', 'coverage_watch.py')],
        targeted_runs=runs, production_collector_modified=False, live_binding_activated=False,
        performance_candidate='UNVERIFIED', execution_decision='NO_GO',
        services_started=0, new_charge_seconds=0, new_reserved_seconds=0))
    paths = sorted(path for path in HERE.rglob('*') if path.is_file())
    write(HERE / 'evidence-index.json', dict(schema='offline_stop_control_evidence_v1',
        files=[identity(path) for path in paths], includes_self=False,
        historical_preservation=identity(HERE / 'preservation-after.json'),
        final_decision='NO_GO', charged_seconds=64912, unreserved_seconds=5848,
        protected_seconds=14640, C64_reserved_seconds=1000,
        new_charge_seconds=0, new_reserved_seconds=0))
    index = json.loads((HERE / 'evidence-index.json').read_text(encoding='utf-8'))
    assert all(identity(Path(row['path'])) == row for row in index['files'])
    print(json.dumps(dict(passed=True, files=len(paths), bytes=sum(row['bytes'] for row in index['files']),
                          targeted_runs=runs, index=identity(HERE / 'evidence-index.json'))))


if __name__ == '__main__':
    main()
