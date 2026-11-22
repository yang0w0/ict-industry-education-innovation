"""Offline completeness/identity gate, not a performance or quality acceptance claim."""
import json, time
from pathlib import Path
from prepare import R, INPUT, LABELS, PRIMES, save, sha

def read(path):
    return json.loads(Path(path).read_text('utf-8-sig'))

def main():
    start = time.perf_counter()
    m = read(R / 'manifest.json')
    s = read(R / 'summary.json')
    checks = []
    def check(name, passed, detail=None):
        checks.append(dict(check=name, passed=bool(passed), detail=detail))
    check('all_18_groups_complete', s['completed'] == s['planned'] == 18 and s['all_complete'])
    check('all_audits_pass', s['all_audits_pass'])
    check('same_group_order', [a['name'] for a in s['arms']] == [a['name'] for a in m['arms']])
    for path, digest in m['artifacts'].items():
        check('artifact:' + path, sha(path) == digest)
    for path, key in [(INPUT, 'inputs_sha256'), (LABELS, 'labels_sha256'), (PRIMES, 'prime_sha256')]:
        check(key, sha(path) == m[key])
    check('source_snapshot', sha(m['source_snapshot_path']) == m['source_snapshot_sha256'])
    for name, digest in m['harness_sha256'].items():
        check('harness:' + name, sha(R / name) == digest)
    total = errors = new_reuse = 0
    for a in s['arms']:
        receipt = read(R / 'runs' / a['name'] / 'receipt.json')
        total += a['requests']; errors += a['errors']; new_reuse += a['audit'].get('new_reused', 0)
        check(a['name'] + ':config_pin', sha(R / 'configs' / (a['name'] + '.json')) == m['config_sha256'][a['name']])
        check(a['name'] + ':complete', receipt['state'] == 'complete' and receipt['export_complete'])
        check(a['name'] + ':peak', a['audit']['peak_client_inflight'] == a['concurrency'])
        check(a['name'] + ':wire_pin', sha(R / 'runs' / a['name'] / 'aiperf/profile_export_raw.jsonl') == a['raw_sha256'])
        check(a['name'] + ':client_exit', receipt['aiperf_exit_code'] == 0)
        check(a['name'] + ':ports_free_at_close', receipt['ports_free'] == [19401,19402,19403,19404,19490,19491,19433,19434,19481,19482])
        check(a['name'] + ':origin_inflight_zero_at_final_snapshot', receipt.get('post_client_origin_inflight') == [0,0,0,0])
    check('zero_business_errors', errors == 0)
    check('zero_NEW_reuse', new_reuse == 0)
    check('runtime_lock_released', not (R / 'runtime.lock.json').exists())
    passed = all(c['passed'] for c in checks)
    save('verification.json', dict(status='PASS_BENCHMARK_EVIDENCE_COMPLETENESS' if passed else 'FAIL_BENCHMARK_EVIDENCE_COMPLETENESS',
                                   groups=s['completed'], requests=total, errors=errors, new_reuse=new_reuse, checks=checks,
                                   performance_acceptance='NOT_DECIDED: inspect comparisons, regressions and origin cost',
                                   real_model_performance='NOT_TESTED', semantic_answer_correctness='NOT_PROVEN_BY_MOCK',
                                   remote_release='UNKNOWN', seconds=time.perf_counter() - start))
    print('PASS_BENCHMARK_EVIDENCE_COMPLETENESS' if passed else 'FAIL_BENCHMARK_EVIDENCE_COMPLETENESS')
    if not passed:
        print(json.dumps([x for x in checks if not x['passed']], ensure_ascii=False, indent=2))
        raise SystemExit(1)

if __name__ == '__main__':
    main()
