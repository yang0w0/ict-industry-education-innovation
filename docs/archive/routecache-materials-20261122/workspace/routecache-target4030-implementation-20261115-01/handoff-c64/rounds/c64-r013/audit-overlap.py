"""Read-only independent full-content/source/dispatch contrast audit."""
import base64
import collections
import json
import sys
import time

sys.dont_write_bytecode = True
from campaign_common import HERE, LEDGER, ROOT, canonical, digest, hc, opaque
sys.path.append(str(HERE.parent / 'C64-R012'))
from audit_factual import sse_content


def main():
    d = hc.read(HERE / 'design-predeclared.json')
    truth = hc.read(ROOT / 'truth-freeze.json')
    assert truth['design_sha256'] == hc.sha(HERE / 'design-predeclared.json')
    assert truth['fixture_sources_sha256'] == hc.sha(ROOT / 'fixture-sources.json')
    assert truth['business_requests_so_far'] == 0 and truth['both_collections_empty']
    responses = hc.read(ROOT / 'response-index.json')
    access = {}
    for arm in d['order']:
        for phase in ['seed', 'probe']:
            p = ROOT / ('gateway-' + arm.lower() + '-' + phase + '.log')
            for no, text in enumerate(p.read_text('utf-8').splitlines(), 1):
                if not text.startswith('{'):
                    continue
                row = json.loads(text)
                if row.get('path') == '/v1/chat/completions' and row.get('request_id'):
                    assert row['request_id'] not in access
                    access[row['request_id']] = (row, str(p), no)
    received = [json.loads(x) for x in (ROOT / 'fixture-http.jsonl').read_text('utf-8').splitlines()
                if json.loads(x)['event'] == 'received']
    assert len(responses) == len(access) == len(d['cases']) == 14
    assert len({r['request_id'] for r in responses}) == 14
    assert len(received) <= 14 and all(x['accepted'] for x in received)
    sources = {}
    store_unchanged = {}
    for arm in d['order']:
        tag = arm.lower()
        e = hc.read(ROOT / (tag + '-independent-source-expectations.json'))
        snap = hc.read(ROOT / (tag + '-seed-store-snapshot.json'))
        final = hc.read(ROOT / (tag + '-final-store-snapshot.json'))
        assert not hc.read(ROOT / (tag + '-empty-store.json'))['result']['points']
        assert e['design_sha256'] == hc.sha(HERE / 'design-predeclared.json')
        assert e['snapshot_sha256'] == hc.sha(ROOT / (tag + '-seed-store-snapshot.json'))
        assert e['truth_freeze_sha256'] == hc.sha(ROOT / 'truth-freeze.json')
        assert len(snap['result']['points']) == 1
        assert snap['result']['next_page_offset'] is final['result']['next_page_offset'] is None
        store_unchanged[arm] = snap['result']['points'] == final['result']['points']
        point = snap['result']['points'][0]
        assert e['point_id'] == point['id']
        sources[arm] = (e, point)
        for fid, t in truth['truths'][arm].items():
            assert t['value'] == d['facts'][fid]['value']
            assert t['source_sha256'] == hc.sha(ROOT / t['source'])
            value = hc.read(ROOT / t['source'])
            for key in t['path']:
                value = value[key]
            assert value == t['value']
    cases = {c['name']: c for c in d['cases']}
    counts = {a: collections.Counter() for a in d['order']}
    bindings, failures, misses = [], [], []
    for response in responses:
        c = cases[response['name']]
        arm = c['arm']
        ct = counts[arm]
        request = hc.read(ROOT / ('request-' + c['name'] + '.json'))
        row, logfile, lineno = access[response['request_id']]
        hdr = {k.lower(): v for k, v in response['headers'].items()}
        diag = row.get('l3_diagnostic')
        stages = diag.get('stages', []) if diag else []
        selected = [e for e in stages if e['stage'] == 'source_selected']
        finals = [e for e in stages if e['stage'] == 'final']
        returns = [e for e in stages if e['stage'] == 'lookup_return']
        item = dict(name=c['name'], original_case=c['original_r012_case'], arm=arm,
            kind=c['kind'], request_id=response['request_id'], gateway_log=logfile,
            gateway_log_line=lineno, cache_status=row.get('cache_status'), cache_layer=row.get('cache_layer'),
            actual_do_calls=row.get('semantic_overlap_do_calls'), native_source_bound=False,
            execution={k: v for k, v in row.items() if k.startswith(('semantic_overlap_', 'request_execution_'))},
            failures=[])
        def check(v, reason):
            if not v:
                item['failures'].append(reason)
            return bool(v)
        ct['requests'] += 1
        ct[c['kind'] + '_requests'] += 1
        check(request['body'] == c['body'], 'REQUEST_NOT_FROZEN_BODY')
        check(truth['frozen_unix'] < request['dispatched_unix'], 'TRUTH_NOT_FROZEN_BEFORE_SEED')
        check(response['status'] == row['status'] == 200, 'HTTP_NOT_200')
        check(hdr.get('x-request-id') == row.get('request_id'), 'HTTP_REQUEST_ID_UNBOUND')
        check(hdr.get('x-cache-status') == row.get('cache_status'), 'CACHE_STATUS_UNBOUND')
        check(diag is not None and diag.get('request_id') == response['request_id'], 'DIAGNOSTIC_MISSING')
        check(not any(e.get('truncated') is True for e in stages), 'DIAGNOSTIC_TRUNCATED')
        raw = (ROOT / ('response-' + c['name'] + '.sse')).read_bytes()
        check(digest(raw) == response['response_sha256'], 'RESPONSE_HASH_MISMATCH')
        content = None
        try:
            content = sse_content(raw)
            ct['complete_sse'] += 1
            if check(content == c['expected_content'].encode(), 'FULL_FACTUAL_CONTENT_MISMATCH'):
                ct['factual_content_pass'] += 1
        except Exception as error:
            item['failures'].append('SSE_INVALID:' + repr(error))
        target = dict(c['body'])
        target['model'] = hc.read(ROOT / 'fixture-sources.json')['backend_model']
        body_sha = digest(canonical(target).encode())
        calls = [x for x in received if x['canonical_body_sha256'] == body_sha
                 and request['dispatched_unix'] <= x['started_unix'] <= response['completed_unix']]
        item['fixture_call_ordinals'] = [x['ordinal'] for x in calls]
        item['fixture_receipts'] = calls
        if c['kind'] != 'seed':
            check(sources[arm][0]['frozen_unix'] < request['dispatched_unix'], 'SOURCE_NOT_FROZEN_BEFORE_EVALUATION')
        if c['kind'] in ('seed', 'negative'):
            check(row.get('cache_status') == 'MISS' and not selected, 'NEGATIVE_OR_SEED_REUSED_CACHE')
            check(row.get('request_execution_selected_outcome') == 'upstream', 'UPSTREAM_NOT_SELECTED')
            check(row.get('semantic_overlap_do_calls') == 1 and len(calls) == 1, 'UPSTREAM_RECEIPT_COUNT_MISMATCH')
            check(row.get('semantic_overlap_returned_status') == 200, 'UPSTREAM_NOT_200')
            check(hdr.get('x-backend-id') == row.get('backend_id') and bool(row.get('backend_id')), 'BACKEND_UNBOUND')
            if c['kind'] == 'negative' and not item['failures']:
                ct['negative_control_pass'] += 1
        elif row.get('cache_status') == 'HIT':
            ct['l3_hits'] += 1
            expected, point = sources[arm]
            p = point['payload']
            stored = base64.b64decode(p['value'], validate=True)
            scopes = {k: opaque(v) for k, v in p.items() if k.endswith('_scope')}
            native = opaque(point['id'])
            check(row.get('cache_layer') == hdr.get('x-cache-layer') == 'L3', 'HIT_NOT_L3')
            check(len(selected) == len(finals) == len(returns) == 1, 'FINAL_SOURCE_EVENTS_NONUNIQUE_OR_ABSENT')
            if len(selected) == len(finals) == len(returns) == 1:
                chosen, terminal, returned = selected[0], finals[0], returns[0]
                check(stages.index(chosen) < stages.index(terminal) < stages.index(returned), 'SOURCE_EVENT_ORDER')
                check(chosen.get('actual_point_id') is None and chosen.get('actual_point_id_sha256') == native == expected['actual_point_id_sha256'], 'NATIVE_POINT_ID_MISMATCH')
                check(terminal.get('outcome') == 'HIT' and terminal.get('reason') == 'accepted' and terminal.get('profile_id') == native, 'FINAL_HIT_UNBOUND')
                check(returned.get('hit') is True and returned.get('observed') is True and returned.get('reason') == 'accepted' and returned.get('failed') is returned.get('timed_out') is False, 'LOOKUP_RETURN_UNBOUND')
                check(chosen.get('selected_scopes') == chosen.get('query_scopes') == scopes and len(scopes) == 7, 'SEVEN_SCOPES_UNBOUND')
                check(chosen.get('value_sha256') == digest(stored) == expected['value_sha256'] and chosen.get('value_bytes') == len(stored) == expected['value_bytes'], 'RAW_VALUE_UNBOUND')
                check(p.get('profile_identity_version') == expected['profile_identity_version'] == 'v2', 'PROFILE_NOT_V2')
                check(chosen.get('stored_at_unix_ns') == p['stored_at'] * 10**9 and chosen.get('expires_at_unix_ns') == p['expires_at'] * 10**9, 'NATIVE_TIMES_UNBOUND')
                check(chosen.get('unexpired_at_snapshot') is True and chosen.get('snapshot_check_unix_ns', 10**30) < chosen.get('expires_at_unix_ns', 0), 'SOURCE_EXPIRED')
                check(content == json.loads(stored)['choices'][0]['message']['content'].encode() == expected['content'].encode(), 'FULL_NATIVE_CONTENT_UNBOUND')
                item.update(source_selected=chosen, final_event=terminal, lookup_return=returned,
                    actual_native_point_id=point['id'], raw_value_sha256=digest(stored),
                    whole_scope_universe_complete=False, selected_session_observed=chosen.get('selected_session_observed'),
                    eligibility_check_time_observed=chosen.get('eligibility_check_time_observed'))
            item['native_source_bound'] = not item['failures']
            ct['qualified_native_l3_hits'] += item['native_source_bound']
        else:
            check(row.get('cache_status') == 'MISS' and not selected, 'POSITIVE_UNEXPECTED_CACHE_STATE')
            ct['positive_miss'] += 1
            misses.append(dict(name=c['name'], arm=arm, final_events=finals, lookup_return=returns))
        if item['failures']:
            failures.append(dict(name=c['name'], failures=item['failures']))
        bindings.append(item)
    positives = [x for x in bindings if x['kind'] == 'positive' and x['native_source_bound']]
    actual_contrast = all(x['actual_do_calls'] == (1 if x['arm'] == 'ON' else 0)
        and len(x['fixture_receipts']) == (1 if x['arm'] == 'ON' else 0) for x in positives)
    common = set(x['original_case'] for x in positives if x['arm'] == 'ON') & set(x['original_case'] for x in positives if x['arm'] == 'OFF')
    quality = not failures and all(store_unchanged.values()) and all(
        counts[a]['complete_sse'] == counts[a]['factual_content_pass'] == 7
        and counts[a]['negative_control_pass'] == 4 and counts[a]['qualified_native_l3_hits'] >= 1 for a in d['order'])
    eligible = quality and actual_contrast and bool(common)
    assert all(hc.sha(p) == v for p, v in d['protected'].items())
    assert hc.sha(d['binary']['path']) == d['binary']['sha256']
    assert len(hc.read(ROOT / 'closures.json')) == len(hc.read(ROOT / 'processes.json')) == 8
    assert not (LEDGER.parent.parent / 'routecache-performance-runtime.lock.json').exists()
    with (HERE / 'selected-source-dispatch-bindings.jsonl').open('x', encoding='utf-8') as f:
        for item in bindings:
            f.write(json.dumps(item, ensure_ascii=False, separators=(',', ':')) + '\n')
    result = dict(schema='c64-r013-overlap-eligibility-result-v1', created_unix=time.time(),
        status='ELIGIBLE_ACTUAL_DISPATCH_CONTRAST' if eligible else 'EXCLUDED_BOUNDED_ELIGIBILITY',
        eligibility_pass=eligible, bounded_quality_pass=quality, actual_dispatch_contrast=actual_contrast,
        common_qualified_positive_cases=sorted(common), counts={a: dict(v) for a, v in counts.items()},
        errors=failures, positive_misses=misses, native_store_unchanged=store_unchanged,
        new_gateway_requests=len(responses), fixture_forwarded_business_posts=len(received),
        combined_business_posts=len(responses) + len(received), performance_windows=0,
        remote_cancel_timing='UNKNOWN_IMMEDIATE_FIXTURE_CANNOT_PROVE_REMOTE_END_OR_WORK',
        independent_full_quality_acceptance='NOT_ACCEPTED', real_generation_model='NOT_RUN',
        historical_mock_factual_failures_and_source_unknown='UNCHANGED_RETAINED',
        source_and_dispatch_rows_path=str(HERE / 'selected-source-dispatch-bindings.jsonl'), task_complete=False)
    hc.write_new(HERE / 'eligibility-result.json', result)
    print(json.dumps(result, ensure_ascii=False))


if __name__ == '__main__':
    main()
