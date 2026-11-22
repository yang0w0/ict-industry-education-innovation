"""Evidence-only v14 source/overlay review. No candidate build or native load."""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import time

import psutil

HERE = Path(__file__).resolve().parent
BASE = HERE.parent
SOURCE = BASE.parent / 'routecache-main-integration-20261102-5c07abf'
sys.path.insert(0, str(BASE))
from helpers import stop_benchmark, utc


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def write(path, value):
    with path.open('x', encoding='utf-8') as stream:
        json.dump(value, stream, ensure_ascii=False, indent=2)
        stream.write('\n')


def run(name, overlay, pattern):
    argv = [str(BASE.parent / 'tools/go127/bin/go.exe'), 'test', '-overlay', str(overlay),
            '-p', '1', '-count=1', '-timeout=40s', '-json', './internal/cache', '-run', pattern]
    env = os.environ.copy()
    temporary = HERE / 'independent-v14-gotmp'
    temporary.mkdir(exist_ok=True)
    env.update(CGO_ENABLED='0', GOMAXPROCS='4', GOTMPDIR=str(temporary))
    stdout_path, stderr_path = HERE / (name + '.jsonl'), HERE / (name + '.stderr.log')
    children, timed_out = {}, False
    with stdout_path.open('xb') as stdout, stderr_path.open('xb') as stderr:
        process = subprocess.Popen(argv, cwd=SOURCE, env=env, stdout=stdout, stderr=stderr,
                                   creationflags=subprocess.CREATE_NO_WINDOW)
        started = time.monotonic()
        while process.poll() is None:
            try:
                for child in psutil.Process(process.pid).children(recursive=True):
                    children[child.pid] = child.create_time()
            except psutil.NoSuchProcess:
                pass
            if time.monotonic() - started > 55:
                timed_out = True
                break
            time.sleep(.05)
        remaining = stop_benchmark(process, children)
    events = [json.loads(line) for line in stdout_path.read_text(encoding='utf-8').splitlines() if line.startswith('{')]
    return {'argv': argv, 'exit_code': process.poll(), 'parent_timeout': timed_out,
            'owned_remaining': remaining, 'log': str(stdout_path), 'log_sha256': sha(stdout_path),
            'stderr': str(stderr_path), 'pass_events': sum(row.get('Action') == 'pass' and 'Test' in row for row in events),
            'failed_tests': [row.get('Test') for row in events if row.get('Action') == 'fail' and 'Test' in row],
            'failure_output': [row.get('Output', '').strip() for row in events if 'first_call_not_earliest' in row.get('Output', '')]}


def main():
    frozen_path = HERE / 'm8-observer-freeze-v14.json'
    freeze = json.loads(frozen_path.read_text(encoding='utf-8'))
    expected = freeze['complete_m8_source21_sha256']
    before = {name: sha(SOURCE / name) for name in expected}
    assert before == expected
    candidate_path = HERE / 'candidate-v14.json'
    candidate = json.loads(candidate_path.read_text(encoding='utf-8'))
    assert sha(candidate_path) == '7c42ea7b4268535a827166824186f0f345357c34822ec4ed93ee4f243a28e897'
    assert sha(candidate['binary']['path']) == candidate['binary']['sha256'] == '2638db7fac6bc8bb2147029bdf88daaa8c3163b3d83ed9a2d80ff69cb0def684'
    assert all(sha(HERE / 'source-v14' / name) == digest for name, digest in candidate['source_files'].items())

    regular = HERE / 'independent-v14-overlay-002.json'
    write(regular, {'Replace': {
        str(SOURCE / 'internal/cache/independent_observer_review_test.go'): str(HERE / 'independent-observer-cache_test.go'),
        str(SOURCE / 'internal/cache/independent_occupancy_review_test.go'): str(HERE / 'independent-v14-occupancy_test.go')}})
    ordinary = run('independent-v14-occupancy-tests-002', regular,
                   '^(TestSemanticObservation|TestIndependentScalar|TestIndependentOccupancy)')

    original = (HERE / 'source-v14/internal/cache/semantic_observation.go').read_bytes()
    target = b'\t\tstamp := time.Since(semanticStage2Clock).Nanoseconds() + 1'
    assert original.count(target) == 1
    newline = b'\r\n' if b'\r\n' in original else b'\n'
    added = target + newline + b'\t\tif independentSlotStampHook != nil { independentSlotStampHook(stamp) }'
    instrumented = original.replace(target, added) + newline + b'var independentSlotStampHook func(int64)' + newline
    instrumented_path = HERE / 'independent-v14-first-call-instrumented-002.go'
    with instrumented_path.open('xb') as stream:
        stream.write(instrumented)
    assert instrumented.replace(newline + b'\t\tif independentSlotStampHook != nil { independentSlotStampHook(stamp) }', b'').removesuffix(newline + b'var independentSlotStampHook func(int64)' + newline) == original
    negative_overlay = HERE / 'independent-v14-first-call-overlay-002.json'
    write(negative_overlay, {'Replace': {
        str(SOURCE / 'internal/cache/semantic_observation.go'): str(instrumented_path),
        str(SOURCE / 'internal/cache/independent_first_call_review_test.go'): str(HERE / 'independent-v14-first-call_test.go')}})
    negative = run('independent-v14-first-call-negative-002', negative_overlay,
                   '^TestIndependentOccupancyFirstCallEarliestSample$')
    after = {name: sha(SOURCE / name) for name in expected}
    assert before == after
    assert ordinary['exit_code'] == 0 and not ordinary['owned_remaining']
    assert negative['exit_code'] == 1 and negative['failed_tests'] == ['TestIndependentOccupancyFirstCallEarliestSample'] and negative['failure_output']
    result = {'schema': 'independent_m8_source_review_v14', 'at_utc': utc(), 'accepted': False,
              'acceptance_scope': 'offline_source_correctness_screening_only',
              'candidate_receipt': {'path': str(candidate_path), 'sha256': sha(candidate_path)},
              'binary': candidate['binary'], 'patch': candidate['patch'],
              'source_freeze': {'path': str(frozen_path), 'sha256': sha(frozen_path)},
              'source_sha256_before': before, 'source_sha256_after': after,
              'candidate_source30_snapshot_verified': True, 'ordinary_overlay': ordinary, 'negative_overlay': negative,
              'finding': {'priority': 2, 'file': 'internal/cache/semantic_observation.go', 'line': 246,
                  'issue': 'firstCall CAS(0,stamp) records first publisher rather than minimum sampled monotonic acquire stamp',
                  'contract': 'cache.md earliest/latest actual observed helper call times',
                  'required': 'Atomic minimum for first stamp; keep failed v14 source, binary and negative receipt; new freeze/build/review'},
              'negative_method': 'Evidence-only source overlay adds a pause immediately after stamp sampling and a hook variable; all frozen production publication statements remain byte-identical. It deterministically schedules the earlier sample to publish after the later sample. This is an instrumented scheduling proof, not execution of the candidate executable.',
              'unchanged_scope': ['No production source file changed', 'No candidate executable built',
                  'No benchmark service or native load', 'No performance or final acceptance'],
              'limitations': ['Race detector not run under required CGO0',
                  'Counters cover observer workers only; independently sampled fields are not atomic tuple snapshots',
                  'Finished lifetime hold mean has unfinished right censoring and cross-window owners; not occupancy integral',
                  'Candidate13 observer/API/source tests inherited only where hashes identical; new lifecycle and HTTP/parity overlays actually rerun']}
    path = HERE / 'm8-source-review-v14.json'
    write(path, result)
    print(json.dumps({'path': str(path), 'sha256': sha(path), 'accepted': False,
                      'ordinary_pass_events': ordinary['pass_events'], 'negative': negative['failure_output']}))


if __name__ == '__main__':
    main()
