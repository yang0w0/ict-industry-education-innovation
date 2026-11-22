"""Check only public fixture data/contracts. No product execution, imports or network."""
from collections import Counter
from pathlib import Path
import csv
import hashlib
import json
import sys

ROOT = Path(__file__).resolve().parent


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def load(name):
    return json.loads((ROOT / name).read_text(encoding='utf-8-sig'))


def save(name, obj):
    (ROOT / name).write_text(json.dumps(obj, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')


def check(condition, reason):
    if not condition:
        raise AssertionError(reason)


def safe_rel(name):
    p = Path(name)
    check(not p.is_absolute() and '..' not in p.parts, 'nonlocal artifact reference')
    return ROOT / p


def audit_ledger(planned, rows):
    """Contract-only completeness check, independent of runtime outcome/answer logic."""
    expected = {p['request_id'] for p in planned}
    count = Counter(row['request_id'] for row in rows)
    return {'missing': sorted(expected - count.keys()),
            'unexpected': sorted(count.keys() - expected),
            'duplicate': sorted(k for k, v in count.items() if v > 1),
            'planned_denominator': len(expected)}


def complete(audit):
    return not (audit['missing'] or audit['unexpected'] or audit['duplicate'])


def main():
    if '--verify' in sys.argv:
        manifest = load('FILES-SHA256.json')
        for item in manifest['files']:
            raw = safe_rel(item['path']).read_bytes()
            check(sha(raw) == item['sha256'] and len(raw) == item['bytes'], 'sealed artifact drift: ' + item['path'])
        actual = {p.relative_to(ROOT).as_posix() for p in ROOT.rglob('*') if p.is_file()
                  and p.name not in {'FILES-SHA256.json', 'DELIVERY.json'}}
        check(actual == {x['path'] for x in manifest['files']}, 'manifest inventory mismatch')
        delivery = load('DELIVERY.json')
        check(sha((ROOT / 'FILES-SHA256.json').read_bytes()) == delivery['manifest_sha256'], 'manifest SHA mismatch')
        check(load('OFFLINE-VALIDATION.json')['status'] == 'PASS_OFFLINE_ONLY', 'validation not PASS')
        print(json.dumps({'status': 'SEALED_PUBLIC_ARTIFACTS_VERIFIED', 'files': len(actual), 'runtime': 'NOT_RUN'}))
        return

    checks = []
    request = load('fixtures/request.json')
    ctx = load('fixtures/request-context.json')
    check(request['messages'][0]['content'] == '矩形长12厘米、宽5厘米，求面积，以平方厘米为单位。仅输出一个整数。', 'public request changed')
    check(str(12 * 5) == ctx['oracle']['answer'] == '60', 'public oracle mismatch')
    for name, wanted in [('good-answer.json', '60'), ('historical-wrong-answer.json', '61')]:
        obj = load('fixtures/' + name)
        check(obj['choices'][0]['message']['content'] == wanted and obj['choices'][0]['finish_reason'] == 'stop', name)
    try:
        load('fixtures/historical-malformed-answer.json')
    except json.JSONDecodeError:
        pass
    else:
        raise AssertionError('malformed fixture unexpectedly valid')
    check(load('fixtures/historical-incomplete-answer.json')['choices'][0]['finish_reason'] is None, 'incomplete historical fixture')
    checks.append('public 12*5 oracle and complete/wrong/malformed/incomplete historical data')

    fixture_meta = load('FIXTURES.json')
    fixture_index = {x['id']: x for x in fixture_meta['fixtures']}
    fixture_facts = []
    for f in fixture_meta['fixtures']:
        raw = safe_rel(f['path']).read_bytes()
        check(sha(raw) == f['sha256'] and len(raw) == f['wire_bytes'], 'fixture digest/size: ' + f['id'])
        text = raw.decode('utf-8')
        content, roles, events, finishes, dones = [], [], [], [], 0
        event_data, pending_data = [], []
        for line in text.splitlines():
            if not line:
                if pending_data:
                    event_data.append('\n'.join(pending_data))
                    pending_data = []
                continue
            if line.startswith(':'):
                check(len(line.encode('utf-8')) + 1 <= 4096, 'oversized comment line')
                continue
            check(line.startswith('data: '), 'fixture is outside own simple SSE data format')
            pending_data.append(line[6:])
        check(not pending_data, 'own fixture event left un-delimited')
        for data in event_data:
            if data == '[DONE]':
                dones += 1
                continue
            obj = json.loads(data)
            events.append(obj)
            for choice in obj.get('choices', []):
                delta = choice.get('delta', {})
                if 'role' in delta:
                    roles.append(delta['role'])
                if 'content' in delta:
                    content.append(delta['content'])
                if choice.get('finish_reason') is not None:
                    finishes.append(choice['finish_reason'])
        body = ''.join(content).encode('utf-8')
        check(sha(body) == f['content_sha256'] and len(body) == f['content_utf8_bytes'], 'content digest: ' + f['id'])
        own_envelope_complete = roles == ['assistant'] and finishes == ['stop'] and dones == 1
        check(own_envelope_complete == f['envelope_complete'], 'fixture envelope marker contract: ' + f['id'])
        usage = [e['usage'] for e in events if 'usage' in e]
        timings = [e['timings'] for e in events if 'timings' in e]
        check(bool(usage) == f['usage_present'] and bool(timings) == f['timings_present'], 'metadata presence')
        if usage:
            check(len(usage) == 1 and usage[0]['completion_tokens'] == f['provider_reported_output'], 'provider declaration')
        for label, needle in [('usage', b'"usage":'), ('timings', b'"timings":'),
                              ('finish_stop', b'"finish_reason":"stop"'), ('done', b'data: [DONE]')]:
            pos = raw.find(needle)
            check((None if pos < 0 else pos) == f['offsets_zero_based'][label], 'metadata offset')
        if f['source_units'] is not None:
            units = body.decode('ascii').splitlines(keepends=True)
            check(len(units) == f['source_units'], 'source unit count')
            check(all(len(u) == 8192 and u.startswith(f'UNIT[{i:04d}]:') for i, u in enumerate(units)), 'source unit ordering/bytes')
        if f['full_replay_expected']:
            check(own_envelope_complete and len(raw) <= fixture_meta['limit_bytes'], 'impossible fixture replay eligibility')
        fixture_facts.append({'id': f['id'], 'wire_bytes': len(raw), 'done_count': dones,
                              'content_bytes': len(body), 'declared_usage': f['provider_reported_output']})
    limit = fixture_meta['limit_bytes']
    check([fixture_index[x]['wire_bytes'] for x in ['cap-minus-one', 'cap-exact', 'cap-plus-one']] == [limit - 1, limit, limit + 1], 'exact UTF8 cap boundaries')
    for name in ['late-usage', 'late-timings', 'late-both']:
        f = fixture_index[name]
        for field in ['usage', 'timings']:
            if f[field + '_present']:
                check(f['offsets_zero_based'][field] > limit, 'tail must actually be after cap')
    check(fixture_index['long-complete-128']['wire_bytes'] > limit, 'long fixture not over cap')
    check((ROOT / fixture_index['late-both-multiline']['path']).read_bytes().count(b'data: ') >
          (ROOT / fixture_index['late-both']['path']).read_bytes().count(b'data: '), 'multiline event stimulus absent')
    check(fixture_index['source-short-valid-tail']['source_units'] == 64 and
          fixture_index['source-short-valid-tail']['planned_units'] == 128 and
          fixture_index['source-short-valid-tail']['provider_reported_output'] == 128, 'short source negative lost')
    checks.append('14 SSE public fixtures: SHA/content/origin units/terminal markers/metadata offsets/exact 1MiB boundaries')

    matrix = load('MATRIX.json')
    cases = matrix['cases']
    check(len(cases) == matrix['case_count'] and len({c['id'] for c in cases}) == len(cases), 'case IDs/count')
    check(all(c['runtime_status'] == 'NOT_RUN' for c in cases), 'new cases must be NOT_RUN')
    check({c['group'] for c in cases} == {'join_history', 'replica_replay', 'sse_budget', 'cancellation', 'long_output'}, 'group coverage')
    for c in cases:
        for name in c['fixture'].split('|'):
            check(name in fixture_index or safe_rel('fixtures/' + name).is_file(), 'unknown fixture: ' + c['id'])
        check(c['trigger'] and c['expected'] and c['planned_requests'], 'missing case contract')
    with (ROOT / 'MATRIX.csv').open(encoding='utf-8-sig', newline='') as stream:
        csv_rows = list(csv.DictReader(stream))
    check(len(csv_rows) == len(cases), 'CSV row count')
    for row, case in zip(csv_rows, cases):
        for key in ['id', 'group', 'variant', 'runtime_status', 'static_assessment', 'fixture', 'trigger', 'expected']:
            check(row[key] == case[key], 'CSV/JSON mismatch: ' + key)
        check(row['planned_request_ids'] == '|'.join(r['request_id'] for r in case['planned_requests']), 'CSV request plan')
    checks.append('standalone CSV/JSON identical; all new cases NOT_RUN; five groups and explicit triggers')

    denominators = load('DENOMINATORS.json')
    planned = [dict(r, case_id=c['id']) for c in cases for r in c['planned_requests']]
    check(planned == denominators['planned_requests'], 'planned request inventory')
    check(len({r['request_id'] for r in planned}) == len(planned) == denominators['logical_request_count'], 'logical denominator')
    for cohort, ids in denominators['cohorts'].items():
        check(ids == [r['request_id'] for r in planned if cohort in r['cohorts']], 'cohort denominator: ' + cohort)
    synthetic_rows = [{'request_id': r['request_id']} for r in planned]
    selfchecks = {'complete_synthetic_schema': complete(audit_ledger(planned, synthetic_rows)),
                  'missing_row_detected': not complete(audit_ledger(planned, synthetic_rows[:-1])),
                  'duplicate_row_detected': not complete(audit_ledger(planned, synthetic_rows + synthetic_rows[:1])),
                  'unexpected_id_detected': not complete(audit_ledger(planned, synthetic_rows + [{'request_id': 'UNPLANNED'}])),
                  'empty_runtime_not_pass': not complete(audit_ledger(planned, []))}
    check(all(selfchecks.values()), 'ledger negative selfcheck failed')
    check(audit_ledger(planned, synthetic_rows[:-1])['planned_denominator'] == len(planned), 'missing row shrank denominator')
    runtime = load('RUNTIME-RESULTS.json')
    check(runtime['status'] == 'NOT_RUN' and runtime['rows'] == [] and runtime['origin_attempts'] == [], 'unexecuted runtime results changed')
    evidence = load('EVIDENCE-CONTRACT.json')
    check(set(evidence['ledgers']) == {'request_result', 'origin_attempt', 'harness_trace_storage', 'process_health'}, 'evidence ledger scope')
    check(evidence['unknown_representation']['value'] is None, 'unknown must not become zero')
    checks.append('fixed independent logical denominators; missing/duplicate/unplanned/empty-ledger negatives rejected')

    source = load('SOURCE-INDEX.json')
    frozen_hashes = {}
    candidate_drift = []
    for f in source['files']:
        path = Path(f['root']) / f['relative_path']
        current = sha(path.read_bytes())
        if f['owner_snapshot'] == 'final888_tested':
            check(current == f['sha256'], 'frozen source drift')
            frozen_hashes[f['relative_path']] = current
        elif current != f['sha256']:
            candidate_drift.append({'root': f['root'], 'file': f['relative_path'], 'snapshot_sha': f['sha256'], 'now_sha': current})
    for anchor in source['anchors']:
        raw = Path(anchor['absolute_path']).read_bytes()
        check(sha(raw) == anchor['file_sha256'], 'source anchor digest')
        lines = raw.decode('utf-8-sig').splitlines()
        for line in anchor['excerpt']:
            check(lines[line['line'] - 1] == line['text'], 'source anchor line drift')
    history = load('HISTORY.json')
    for item in history['evidence']:
        check(sha(Path(item['path']).read_bytes()) == item['sha256'], 'historical sealed reference drift')
    check(history['new_matrix']['runtime_status'] == 'NOT_RUN' and not history['new_matrix']['promotion_from_history'], 'history promotion forbidden')
    config = load('CONFIG-CONTRACT.json')
    check(config['common_required']['cache.l3.execution_core'] == 'legacy' and
          config['common_required']['cache.singleflight.delivery_mode'] == 'complete_replay', 'config key contract')
    checks.append('frozen source anchors/line numbers and original receipt/RESULT hashes verified; candidate snapshots labelled separately')
    review = load('REVIEW-SOURCE.json')
    review_raw = Path(review['path']).read_bytes()
    check(sha(review_raw) == review['sha256'], 'review source digest drift')
    review_lines = review_raw.decode('utf-8-sig').splitlines()
    check({r['table_row'] for r in review['rows']} == {'03', '15', '17', '23', '24', '25', '26'}, 'review row scope')
    for row in review['rows']:
        check(review_lines[row['line'] - 1] == row['source_text'], 'review source line mismatch')
    backlog = load('FUTURE-BACKLOG.json')
    check({r['table_row'] for r in backlog['items']} == {'23', '25', '26'} and
          backlog['status'] == 'NOT_RUN_NOT_AUTHORIZED_NO_CURRENT_CASE_EXPANSION', 'future backlog scope')
    check(len(cases) == 38, 'new review must not expand current 38 cases')
    checks.append('new static review rows 03/15/17/24 indexed; 23/25/26 future NOT_RUN only; current 38 cases retained')

    save('OFFLINE-VALIDATION.json', {
        'status': 'PASS_OFFLINE_ONLY', 'runtime_status': 'NOT_RUN', 'checks': checks,
        'case_count': len(cases), 'planned_logical_requests': len(planned),
        'cohort_denominators': {g: len(ids) for g, ids in denominators['cohorts'].items()},
        'sse_fixtures': fixture_facts, 'ledger_synthetic_selfchecks': selfchecks,
        'candidate_drift_since_snapshot': candidate_drift,
        'not_validated': ['product behavior', 'production fixes', 'Go/native tests', 'HTTP/services',
                          'private blind/v3 inputs', 'real tokenizer/model accuracy/performance', 'formal acceptance'],
        'checker_scope': 'data format and contract only; simple known synthetic SSE layout, no production validation implementation',
    })
    files = []
    for path in sorted(ROOT.rglob('*')):
        if path.is_file() and path.name not in {'FILES-SHA256.json', 'DELIVERY.json'}:
            raw = path.read_bytes()
            files.append({'path': path.relative_to(ROOT).as_posix(), 'bytes': len(raw), 'sha256': sha(raw)})
    save('FILES-SHA256.json', {'scope': 'public artifacts only; excludes this file and DELIVERY.json', 'files': files})
    primary = ['SPEC.txt', 'MATRIX.json', 'MATRIX.csv', 'SOURCE-INDEX.json', 'DENOMINATORS.json',
               'EVIDENCE-CONTRACT.json', 'HISTORY.json', 'REVIEW-SOURCE.json', 'FUTURE-BACKLOG.json', 'OFFLINE-VALIDATION.json', 'NEXT-STEP-PROMPT.txt']
    save('DELIVERY.json', {'status': 'PUBLIC_OFFLINE_SPEC_COMPLETE_RUNTIME_NOT_RUN',
                           'path': str(ROOT), 'case_count': len(cases), 'planned_logical_requests': len(planned),
                           'sse_fixtures': len(fixture_facts), 'manifest_files': len(files),
                           'manifest_sha256': sha((ROOT / 'FILES-SHA256.json').read_bytes()),
                           'primary_files': [{'path': x, 'sha256': sha((ROOT / x).read_bytes())} for x in primary],
                           'direct_leader': '01a1d4a5-a285-7a91-ba62-c3b0d6c07853',
                           'native_runtime': 'NOT_RUN_NO_NEW_TICKET', 'original_final888': 'SEALED_NOT_RERUN'})
    print(json.dumps({'status': 'PASS_OFFLINE_ONLY', 'cases': len(cases), 'planned_requests': len(planned),
                      'sse_fixtures': len(fixture_facts), 'files': len(files), 'runtime': 'NOT_RUN'}))


if __name__ == '__main__':
    main()
