"""Offline 32-window evidence gate. It does not decide statistical stability."""
import json
import math
import time
from pathlib import Path
from prepare import R, INPUT, LABELS, PRIMES, save, sha

def read(path):
    return json.loads(Path(path).read_text('utf-8-sig'))

def finite(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)

def flag(command, option):
    return command[command.index(option) + 1]

def main():
    begin = time.perf_counter()
    assert not (R / 'statistics-ready.json').exists(), 'completion receipt already exists; never replace it'
    manifest, summary = read(R / 'manifest.json'), read(R / 'summary.json')
    windows = read(R / 'windows.json')
    closed = read(R / 'closed.json') if (R / 'closed.json').exists() else {}
    checks, totals, request_hashes, closure_hashes = [], {}, {}, {}
    def check(name, passed, detail=None):
        checks.append(dict(check=name, passed=bool(passed), detail=detail))
    check('all_32_complete', summary['completed'] == summary['planned'] == 32 and summary['all_complete'])
    check('all_request_audits_pass', summary['all_audits_pass'])
    check('all_groups_closed', closed.get('all_ports_free') is True and not (R / 'runtime.lock.json').exists())
    names = [a['name'] for a in manifest['arms']]
    check('same_group_order', [a['name'] for a in summary['arms']] == names == [w['id'] for w in windows])
    check('C32_before_C128', [a['concurrency'] for a in manifest['arms']] == [32] * 16 + [128] * 16)
    for path, digest in manifest['artifacts'].items():
        check('artifact:' + path, sha(path) == digest)
    for path, key in [(INPUT, 'inputs_sha256'), (LABELS, 'labels_sha256'), (PRIMES, 'prime_sha256')]:
        check(key, sha(path) == manifest[key])
    check('source_snapshot', sha(manifest['source_snapshot_path']) == manifest['source_snapshot_sha256'])
    check('admission_pin', sha(R / 'admission.json') == manifest['admission_sha256'])
    for name, digest in manifest['harness_sha256'].items():
        check('harness:' + name, sha(R / name) == digest)
    for concurrency in [32, 128]:
        cache_by_scenario = {}
        for scenario in ['ISO', 'FULL']:
            selected = [a for a in manifest['arms'] if a['concurrency'] == concurrency and a['scenario'] == scenario]
            check(f'{concurrency}_{scenario}:two_symmetric_blocks', [a['arm'] for a in selected] == list('ABBABAAB') and len({a['pair_id'] for a in selected}) == 4)
            for pair in {a['pair_id'] for a in selected}:
                pair_arms = [a for a in selected if a['pair_id'] == pair]
                check(pair + ':one_A_one_B', len(pair_arms) == 2 and {a['arm'] for a in pair_arms} == {'A', 'B'})
            b = next(a for a in selected if a['arm'] == 'B')
            cache_by_scenario[scenario] = read(R / 'configs' / (b['name'] + '.json'))['cache']
        check(f'C{concurrency}:same_complete_cache_in_ISO_FULL', cache_by_scenario['ISO'] == cache_by_scenario['FULL'])
    total_requests = errors = new_reuse = payload_mismatch = echo_mismatch = duplicate_do = 0
    forced_closures = 0
    for arm in summary['arms']:
        name, audit = arm['name'], arm['audit']
        check(arm['name'] + ':declared_offline_analyzer_v2', arm.get('analyzer_sha256') == '12d5f422dca2871bf60b5e6554c99258b7b8b3195f1d60fe9a3f5af6f731b2aa' and sha(R / 'analyze_offline_v2.py') == '12d5f422dca2871bf60b5e6554c99258b7b8b3195f1d60fe9a3f5af6f731b2aa')
        folder = R / 'runs' / name
        receipt, config = read(folder / 'receipt.json'), read(R / 'configs' / (name + '.json'))
        rows = read(folder / 'requests-audited.json')
        total_requests += arm['requests']; errors += arm['errors']; new_reuse += audit.get('new_reused', 0)
        payload_mismatch += audit.get('payload_mismatch', 0); echo_mismatch += audit.get('mock_echo_mismatch', 0)
        duplicate_do += audit.get('duplicate_do_calls_observed', 0)
        check(name + ':config_pin', sha(R / 'configs' / (name + '.json')) == manifest['config_sha256'][name])
        check(name + ':native_N_and_success', arm['native_request_count'] == arm['requests'] == len(rows) == arm['success_request_count'])
        check(name + ':all_stream_clocks_present', all(finite(row.get('raw_ttft_ms')) and row['raw_ttft_ms'] >= 0 and finite(row.get('tpot_ms')) and row['tpot_ms'] >= 0 for row in rows))
        check(name + ':complete_export', receipt['state'] == 'complete' and receipt['export_complete'] and receipt['aiperf_exit_code'] == 0)
        check(name + ':raw_pin', sha(folder / 'aiperf/profile_export_raw.jsonl') == arm['raw_sha256'])
        check(name + ':native_pin', sha(folder / 'aiperf/profile_export.jsonl') == arm['native_sha256'])
        check(name + ':peak_concurrency', audit['peak_client_inflight'] == arm['concurrency'])
        check(name + ':zero_NEW_reuse_independent', not any(row['cached'] and row['cohort'] == 'NEW' for row in rows))
        check(name + ':registration120', receipt.get('bootstrap_environment_override') == {'AIPERF_SERVICE_REGISTRATION_TIMEOUT': '120'})
        command = receipt['aiperf_command']
        check(name + ':fixed_profile_flags', all(flag(command, k) == value for k, value in {
            '--concurrency': str(arm['concurrency']), '--benchmark-duration': '60', '--benchmark-grace-period': '120',
            '--workers-max': '4', '--record-processors': '2', '--random-seed': str(manifest['seed']), '--input-file': manifest['inputs_path']}.items()))
        check(name + ':closed_ports', receipt['ports_free'] == [19401,19402,19403,19404,19490,19491,19433,19434,19481,19482])
        check(name + ':origin_inflight_zero_at_snapshot', receipt.get('post_client_origin_inflight') == [0,0,0,0])
        processes, closures = read(folder / 'processes.json'), read(folder / 'closures.json')
        check(name + ':owned_processes_all_closed', {p['pid'] for p in processes} == {p['pid'] for p in closures} and
              all(p.get('exit_code') is not None and not p.get('cleanup_error') for p in closures))
        forced_closures += sum(bool(p.get('forced')) for p in closures)
        check(name + ':cache_A_B_flags', config['cache']['enabled'] == (arm['arm'] == 'B') and config['cache']['l3']['enabled'] == (arm['arm'] == 'B'))
        l3 = config['cache']['l3']
        check(name + ':fixed_L3_candidate', l3['sync_budget_ms'] == 100 and l3['execution_core'] == 'staged' and l3['overlap_upstream'] is True and l3['max_concurrent_queries'] == 4 and l3['stage1']['enabled'] is True)
        request_hashes[name] = sha(folder / 'requests-audited.json')
        closure_hashes[name] = dict(receipt=sha(folder / 'receipt.json'), processes=sha(folder / 'processes.json'), closures=sha(folder / 'closures.json'))
    check('zero_business_errors', errors == 0)
    check('zero_NEW_reuse', new_reuse == 0)
    check('zero_input_payload_mismatch', payload_mismatch == 0)
    check('zero_observed_origin_mock_echo_mismatch', echo_mismatch == 0)
    check('zero_duplicate_Do_where_observed', duplicate_do == 0)
    passed = all(x['passed'] for x in checks)
    verification = dict(status='PASS_CACHE_STABILITY_EVIDENCE' if passed else 'FAIL_CACHE_STABILITY_EVIDENCE',
                        groups=summary['completed'], requests=total_requests, errors=errors, new_reuse=new_reuse,
                        payload_mismatch=payload_mismatch, origin_mock_echo_mismatch=echo_mismatch,
                        wrong_reuse=None, semantic_answer_correctness='UNKNOWN', real_model_performance='NOT_TESTED',
                        actual_Do_count_without_access_log='UNKNOWN', remote_compute_release='UNKNOWN',
                        forced_owned_closures=forced_closures, checks=checks, request_sha256=request_hashes,
                        closure_evidence_sha256=closure_hashes, windows_sha256=sha(R / 'windows.json'),
                        summary_sha256=sha(R / 'summary.json'), manifest_sha256=sha(R / 'manifest.json'),
                        verifier_sha256=sha(Path(__file__)), elapsed_seconds=time.perf_counter() - begin,
                        stability_decision='NOT_DECIDED: independent window-level statistics required')
    # Keep every offline gate attempt, including a prematurely invoked or
    # failing gate; verification.json is only the latest named projection.
    save('verification-attempts/' + str(time.time_ns()) + '.json', verification)
    save('verification.json', verification)
    if passed:
        save('statistics-ready.json', dict(status='COMPLETE', groups=32, closed=True, all_audits_pass=True,
                                          requests=total_requests, errors=0, new_reuse=0, payload_mismatch=0, origin_mock_echo_mismatch=0,
                                          wrong_reuse=None, semantic_answer_correctness='UNKNOWN',
                                          manifest_sha256=sha(R / 'manifest.json'), verification_sha256=sha(R / 'verification.json'),
                                          windows_sha256=verification['windows_sha256'], summary_sha256=verification['summary_sha256'],
                                          request_sha256=request_hashes, source_snapshot_sha256=manifest['source_snapshot_sha256'],
                                          candidate_binary_sha256=manifest['candidate_binary_sha256'],
                                          inputs_sha256=manifest['inputs_sha256'], labels_sha256=manifest['labels_sha256'], prime_sha256=manifest['prime_sha256'],
                                          verification_status=verification['status'], verifier_sha256=sha(Path(__file__))))
    print(verification['status'], 'groups', summary['completed'], 'requests', total_requests)
    if not passed:
        print(json.dumps([x for x in checks if not x['passed']], ensure_ascii=False))
        raise SystemExit(1)

if __name__ == '__main__':
    main()
