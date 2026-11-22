"""Offline paired audit of the frozen 24-request native integer fixture."""
import argparse
import json
from pathlib import Path
from prepare import ROOT, read, save, sha, copy_verified


def flatten(value, prefix=''):
    if isinstance(value, dict):
        return {k: v for name, item in value.items() for k, v in flatten(item, prefix + ('.' if prefix else '') + name).items()}
    if isinstance(value, list):
        return {k: v for i, item in enumerate(value) for k, v in flatten(item, prefix + '.' + str(i)).items()}
    return {prefix: value}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--baseline', type=Path, required=True)
    parser.add_argument('--candidate-run', type=Path, required=True)
    parser.add_argument('--candidate-version', type=Path, required=True)
    parser.add_argument('--allow-config-path', action='append', default=[])
    parser.add_argument('--out', type=Path, required=True)
    args = parser.parse_args()
    assert args.out.resolve().is_relative_to(ROOT) and not args.out.exists()
    for name, expected in read(args.baseline / 'RAW-SHA256.json').items():
        assert sha(args.baseline / 'raw' / name) == expected, 'Frozen baseline drift: ' + name
    old = read(args.baseline / 'raw/PROTOCOL.json')
    spec = read(args.baseline / 'REPLAY-SPEC.json')
    protocol = read(args.candidate_run / 'PROTOCOL.json')
    result = read(args.candidate_run / 'RESULT.json')
    rows = read(args.candidate_run / 'observations.json')
    closed = read(args.candidate_run / 'CLOSED.json')
    frozen = read(args.candidate_version / 'SOURCE-FROZEN.json')
    binary = sha(args.candidate_version / 'bin/gateway.exe')
    assert binary == protocol['binary_sha256'] == frozen['binaries']['gateway.exe'] != old['binary_sha256']
    assert protocol['source_zip_sha256'] == frozen['source_zip_sha256'] != old['source_zip_sha256']
    assert protocol['cases'] == old['cases'] == spec['positive_seed_cases']
    for script in ('run_integer_contract.py', 'rectangle_oracle.py'):
        assert protocol['scripts_sha256'][script] == old['scripts_sha256'][script], 'Fixture changed: rerun both old/new candidates under the same revised fixture'
    assert sha(args.candidate_run / 'gateway/config.json') == sha(args.candidate_run / 'gateway-restart/config.json') == protocol['config_sha256']
    before, after = flatten(old['config']), flatten(protocol['config'])
    diff = {p: {'before': before.get(p), 'after': after.get(p)} for p in set(before) | set(after) if before.get(p) != after.get(p)}
    assert set(diff) <= set(args.allow_config_path), 'Unreviewed config difference: ' + json.dumps(sorted(diff))
    assert all(any(word in p.lower() for word in ('collection', 'namespace', 'listen', '.url')) for p in args.allow_config_path), 'Safety/score/budget/fence changes cannot be waived as fixture paths'
    assert len(rows) == result['requests'] == 24
    old_rows = read(args.baseline / 'raw/observations.json')
    assert [(x['case'], x['stream']) for x in rows] == [(x['case'], x['stream']) for x in old_rows]
    checks = []
    def check(name, ok):
        checks.append({'name': name, 'passed': bool(ok)})
    for name, question, answer in protocol['cases']:
        group = [x for x in rows if x['case'] == name]
        check(name + ': bad source returned unchanged as MISS', len(group) == 4 and group[0]['status'] == 'MISS' and group[0]['actual'] == str(int(answer) + 1))
        check(name + ': subsequent valid origin still MISS', group[1]['status'] == 'MISS' and group[1]['actual'] == answer)
        check(name + ': JSON/SSE exact hits correct', all(x['status'] == 'HIT' and x['actual'] == answer for x in group[2:]))
    for case in spec['swapped_L3_cases']:
        row = next(x for x in rows if x['case'] == case['case'])
        check(case['case'] + ': correct HIT at L3', row['status'] == 'HIT' and row['layer'] == 'L3' and row['actual'] == case['answer'])
    for case in spec['negative_cases']:
        row = next(x for x in rows if x['case'] == case['case'])
        check(case['case'] + ': MISS and exact expected answer', row['status'] == 'MISS' and row['actual'] == case['answer'])
    check('summary admits four correct L3 cases and zero bad reuse', result['passed'] and result['new_L3_contract_pass'] and result['L3_recall'] == {'hits': 4, 'total': 4} and result['bad_reused'] == 0 and result['correct_exact_hits'] == 8)
    check('all four deliberately wrong sources rejected for semantic learning', result['semantic_snapshot']['answer_guard']['admission_rejected'] >= 4)
    check('closed fixture with zero pending/active and bounded unforced join', closed['passed'] and all(not x['forced'] for x in closed['closures']) and all(x['worker_joined'] and x['active_work_after_join'] == x['pending_semantic_tasks'] == 0 and x['forced_cancel'] is False and x['elapsed_ms'] <= 8000 for x in closed['drains']))
    for d in ('gateway', 'gateway-restart'):
        started = read(args.candidate_run / d / 'gateway-started.json')
        stopped = read(args.candidate_run / d / 'gateway-closed.json')
        check(d + ': actual binary and clean native exit', started['executable_sha256'] == binary and started['pid'] == stopped['pid'] and stopped['exit_code'] == 0 and stopped['forced'] is False)
    args.out.mkdir(parents=True)
    raw_files = [args.candidate_run / n for n in ('PROTOCOL.json', 'RESULT.json', 'observations.json', 'CLOSED.json', 'oracle-audit.jsonl')]
    raw_files += [args.candidate_run / d / n for d in ('gateway', 'gateway-restart') for n in ('config.json', 'gateway-started.json', 'gateway-closed.json')]
    hashes = {}
    for original in raw_files:
        name = original.relative_to(args.candidate_run).as_posix()
        copy_verified(original, args.out / 'raw' / name, sha(original))
        hashes[name] = sha(original)
    data = {'passed': all(x['passed'] for x in checks), 'checks': checks,
            'baseline_source': old['source_zip_sha256'], 'baseline_binary': old['binary_sha256'],
            'candidate_source': protocol['source_zip_sha256'], 'candidate_binary': binary,
            'config_differences': diff, 'explicit_fixture_path_allowlist': args.allow_config_path,
            'fixture_request_definitions_same': True, 'raw_sha256': hashes,
            'origin_work': {'initial': result['origin_initial'], 'final': result['origin_final']},
            'scope': '24 development requests only; not broad semantic generalization, performance or final formal admission',
            'full_public_run_all': 'Still requires final qualified candidate and its own valid window ticket'}
    save(args.out / 'COMPARISON.json', data)
    print(json.dumps({'paired_targeted_passed': data['passed'], 'checks': len(checks), 'failed': [x['name'] for x in checks if not x['passed']]}))
    return 0 if data['passed'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
