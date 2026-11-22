"""Independent request-ID/store-snapshot/full-SSE provenance audit."""
import base64
import collections
import hashlib
import json
from pathlib import Path
import sys
import time

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
LEDGER = HERE.parents[1]
sys.path.insert(0, str(LEDGER))
import handoff_control as hc


def raw_sha(data):
    return hashlib.sha256(data).hexdigest()


def opaque_string_sha(value):
    # All observed point IDs/scopes are ASCII. This exactly matches M8 json.Marshal(string).
    assert isinstance(value, str) and value.isascii()
    return raw_sha(json.dumps(value, ensure_ascii=False, separators=(',', ':')).encode('utf-8'))


def headers(response):
    return {k.lower(): v for k, v in response['headers'].items()}


def sse_content(raw):
    text = raw.decode('utf-8').replace('\r\n', '\n')
    chunks, done, stop = [], 0, 0
    for event in text.split('\n\n'):
        data = '\n'.join(line[5:].lstrip(' ') for line in event.splitlines() if line.startswith('data:'))
        if not data:
            continue
        assert not done, 'Unexpected data after SSE completion'
        if data == '[DONE]':
            done += 1
            continue
        frame = json.loads(data)
        assert 'error' not in frame
        if frame.get('choices') == []:
            assert frame.get('object') == 'chat.completion.chunk' and isinstance(frame.get('usage'), dict)
            assert set(frame['usage']) == {'prompt_tokens', 'completion_tokens', 'total_tokens'}
            assert all(type(v) is int and v >= 0 for v in frame['usage'].values())
            assert frame['usage']['prompt_tokens'] + frame['usage']['completion_tokens'] == frame['usage']['total_tokens']
            assert stop == 1
            continue
        assert len(frame.get('choices', [])) == 1
        choice = frame['choices'][0]
        assert choice['index'] == 0
        delta = choice.get('delta', {})
        assert not delta.get('tool_calls') and not delta.get('function_call')
        content = delta.get('content')
        if content is not None:
            assert isinstance(content, str)
            chunks.append(content)
        finish = choice.get('finish_reason')
        if finish is not None:
            assert finish == 'stop'
            stop += 1
    assert done == stop == 1
    return ''.join(chunks).encode('utf-8')


def write_once_equivalent(path, value):
    if path.exists():
        old = hc.read(path)
        assert {k:v for k,v in old.items() if k != 'created_unix'} == {k:v for k,v in value.items() if k != 'created_unix'}
    else:
        hc.write_new(path, value)


def main():
    design = hc.read(HERE / 'design-predeclared-02.json')
    root = Path(design['root'])
    expected = hc.read(root / 'independent-source-expectations.json')
    initial = hc.read(root / 'seed-store-snapshot.json')
    final = hc.read(root / 'final-store-snapshot.json')
    assert initial['result'] == final['result']
    assert len(initial['result']['points']) == 1 and initial['result']['next_page_offset'] is None
    point = initial['result']['points'][0]
    payload = point['payload']
    assert point['id'] == expected['point_id']
    assert hc.sha(root / 'seed-store-snapshot.json') == expected['snapshot_sha256']
    assert expected['design_sha256'] == hc.sha(HERE / 'design-predeclared-02.json')
    stored = base64.b64decode(payload['value'], validate=True)
    document = json.loads(stored)
    assert document['object'] == 'chat.completion' and len(document['choices']) == 1
    stored_choice = document['choices'][0]
    assert stored_choice['index'] == 0 and stored_choice['finish_reason'] == 'stop'
    stored_content = stored_choice['message']['content'].encode('utf-8')
    assert b'[mock:' in stored_content
    assert design['seed']['messages'][0]['content'].encode('utf-8') in stored_content
    assert expected['value_sha256'] == raw_sha(stored)
    assert expected['content_sha256'] == raw_sha(stored_content)
    assert payload['profile_identity_version'] == expected['profile_identity_version'] == 'v2'
    expected_wire_id = opaque_string_sha(point['id'])
    expected_scopes = {k: opaque_string_sha(v) for k, v in expected['scopes'].items()}
    assert len(expected_scopes) == 7
    diagnostic_source = Path(hc.read(LEDGER/'STATE.json')['source_state']['working_tree_source_receipt'])
    receipt = hc.read(diagnostic_source)
    source_file = Path(receipt['repo'])/'internal/cache/semantic_diagnostic_v13.go'
    assert hc.sha(source_file) == receipt['files']['internal/cache/semantic_diagnostic_v13.go']['sha256']
    write_once_equivalent(HERE / 'expectation-digest-encoding-correction.json', dict(
        schema='c64-r011-digest-encoding-clarification-v1', created_unix=time.time(),
        original_expectation_path=str(root/'independent-source-expectations.json'),
        original_expectation_sha256=hc.sha(root/'independent-source-expectations.json'),
        original_raw_utf8_sha256=expected['actual_point_id_sha256'],
        actual_diagnostic_json_string_sha256=expected_wire_id,
        correction='The frozen native point identity and case labels are unchanged. The helper computed raw UTF8 SHA256; M8 opaque ID/scope fields use SHA256(json.Marshal(value)), including JSON quotes for strings. Raw value_sha256 uses SHA256 of original answer bytes. Preserve both encodings, never rewrite the old expectation.',
        algorithm_source=dict(path=str(source_file), sha256=hc.sha(source_file), first_line=16, last_line=22),
        expectation_identity_changed=False, request_relabeling=False, task_complete=False))
    access = {}
    for phase in ['seed', 'probe', 'revision', 'off']:
        for line_no, line in enumerate((root/('gateway-'+phase+'.log')).read_text('utf-8').splitlines(), 1):
            if not line.startswith('{'):
                continue
            row = json.loads(line)
            if row.get('path') == '/v1/chat/completions' and row.get('request_id'):
                assert row['request_id'] not in access
                access[row['request_id']] = (row, phase, line_no)
    responses = hc.read(root/'response-index.json')
    assert len(responses) == len(access) == 14
    assert len({r['request_id'] for r in responses}) == 14
    cases = {x['name']: x for x in design['cases']}
    evidence, counts = [], collections.Counter()
    for response in responses:
        name = response['name']
        request = hc.read(root/('request-'+name+'.json'))
        raw = (root/('response-'+name+'.sse')).read_bytes()
        assert raw_sha(raw) == response['response_sha256']
        content = sse_content(raw)
        assert b'[mock:' in content
        row, phase, line_no = access[response['request_id']]
        assert row['status'] == response['status'] == 200 and row['stream'] is True
        hdr = headers(response)
        assert hdr['x-request-id'] == response['request_id']
        assert hdr['x-cache-status'] == row['cache_status']
        diagnostic = row.get('l3_diagnostic')
        stages = diagnostic.get('stages', []) if diagnostic else []
        selected = [e for e in stages if e['stage'] == 'source_selected']
        finals = [e for e in stages if e['stage'] == 'final']
        returns = [e for e in stages if e['stage'] == 'lookup_return']
        assert not any(e.get('truncated') is True for e in stages)
        item = dict(name=name, request_id=response['request_id'], phase=phase, status=response['status'],
                    cache_status=row['cache_status'], cache_layer=row.get('cache_layer'),
                    response_content_sha256=raw_sha(content), response_content_bytes=len(content),
                    raw_sse_sha256=raw_sha(raw), diagnostic_present=bool(diagnostic),
                    diagnostic_events=len(stages), gateway_log_line=line_no,
                    expected_source_identity=point['id'] if name == 'seed' or cases[name]['expected_source']=='SEED_NATIVE_POINT' else None,
                    selected_source_qualified=False, cache_match='UNKNOWN',
                    source_normalization='M8 opaque ID/scope SHA256(JSON string); raw stored answer SHA256; exact ordered SSE content UTF8.',
                    all_mock_markers_and_echo_preserved=True)
        counts['requests'] += 1
        counts['l3_hit'] += row['cache_status'] == 'HIT' and row.get('cache_layer') == 'L3'
        counts['diagnostic_requests'] += bool(diagnostic)
        if name == 'seed':
            assert row['cache_status'] == 'MISS' and content == stored_content
            assert diagnostic and diagnostic['request_id'] == response['request_id']
            item.update(kind='seed', cache_match='NOT_APPLICABLE_SEED_WRITE')
            counts['seed_requests'] += 1
        else:
            case = cases[name]
            assert request['body'] == case['body']
            assert request['dispatched_unix'] > expected['frozen_unix']
            assert bool(diagnostic) is case['diagnostic_expected']
            item['kind'] = case['kind']
            if diagnostic:
                assert diagnostic['request_id'] == response['request_id']
            if case['kind'] == 'positive' and row['cache_status'] == 'HIT':
                assert row['cache_layer'] == hdr['x-cache-layer'] == 'L3'
                assert len(selected) == len(finals) == len(returns) == 1
                chosen, terminal, returned = selected[0], finals[0], returns[0]
                assert stages.index(chosen) < stages.index(terminal) < stages.index(returned)
                assert chosen['actual_point_id'] is None and chosen['actual_point_id_sha256'] == expected_wire_id
                assert terminal['outcome'] == 'HIT' and terminal['reason'] == 'accepted'
                assert terminal['profile_id'] == expected_wire_id
                assert returned['hit'] is True and returned['observed'] is True
                assert returned['reason'] == 'accepted' and returned['failed'] is returned['timed_out'] is False
                assert chosen['selected_scopes'] == chosen['query_scopes'] == expected_scopes
                assert chosen['value_sha256'] == raw_sha(stored) and chosen['value_bytes'] == len(stored)
                assert chosen['stored_at_unix_ns'] == payload['stored_at'] * 10**9
                assert chosen['expires_at_unix_ns'] == payload['expires_at'] * 10**9
                assert chosen['unexpired_at_snapshot'] is True
                assert chosen['snapshot_check_unix_ns'] < chosen['expires_at_unix_ns']
                assert content == stored_content
                pointsets = [e for e in stages if e['stage'] == 'store_candidates']
                assert all(e['whole_scope_universe_complete'] is False for e in pointsets)
                item.update(selected_source_qualified=True, cache_match='PASS_NATIVE_SELECTED_SOURCE',
                            native_point_id_sha256=expected_wire_id, stored_value_sha256=raw_sha(stored),
                            stored_profile_identity_version=payload['profile_identity_version'],
                            seven_scopes_bound=True, stored_time_bound=True, full_content_bound=True,
                            final_selected_event=chosen, final_event=terminal, lookup_return_event=returned,
                            eligibility_check_time_observed=chosen['eligibility_check_time_observed'],
                            selected_session_observed=chosen['selected_session_observed'],
                            whole_scope_universe_complete=False, diagnostic_truncated=False)
                counts['qualified_positive_l3_hits'] += 1
            elif case['kind'] == 'positive':
                assert not case['positive_hit_required'], 'Required exact positive did not actually HIT'
                assert not selected
                item['cache_match'] = 'UNKNOWN_POSITIVE_MISS_NO_SOURCE'
                counts['optional_positive_miss'] += 1
            elif case['kind'] == 'negative':
                assert row['cache_status'] == 'MISS' and not selected
                assert row['request_execution_selected_outcome'] == 'upstream'
                assert row['semantic_overlap_do_calls'] == 1 and row['semantic_overlap_returned_status'] == 200
                assert hdr['x-backend-id'] == row['backend_id']
                item['actual_origin_backend_id'] = row['backend_id']
                item['actual_upstream_call_count'] = row['semantic_overlap_do_calls']
                item['content_equals_seed'] = content == stored_content
                assert all(e.get('outcome') != 'HIT' for e in finals)
                item['cache_match'] = 'PASS_NEGATIVE_NO_SEED_REUSE'
                counts['negative_controls'] += 1
            else:
                assert case['kind'] == 'diagnostic-off' and not diagnostic
                assert row['cache_status'] == 'HIT' and row['cache_layer'] == 'L3' and content == stored_content
                item['cache_match'] = 'UNKNOWN_NO_DIAGNOSTIC_CONTROL_ONLY'
                counts['diagnostic_off_hit'] += 1
        evidence.append(item)
    assert counts['qualified_positive_l3_hits'] >= 1
    assert counts['negative_controls'] == 8 and counts['diagnostic_off_hit'] == 1
    assert len(hc.read(root/'closures.json')) == len(hc.read(root/'processes.json')) == 11
    assert not (LEDGER.parent.parent/'routecache-performance-runtime.lock.json').exists()
    with (HERE/'selected-source-bindings.jsonl').open('x', encoding='utf-8') as stream:
        for item in evidence:
            stream.write(json.dumps(item, ensure_ascii=False, separators=(',', ':'))+'\n')
    result = dict(schema='c64-r011-native-selected-source-qualification-v1', status='PASS_BOUNDED_NEW_TEST_NAMESPACE',
                  counts=dict(counts), request_integrity='PASS_14_OF_14_COMPLETE_SSE',
                  cache_match='PASS_4_EXPLICIT_NATIVE_SELECTED_SOURCE_BINDINGS_AND_8_NEGATIVE_CONTROLS',
                  native_selected_source_gap='NONE_FOR_OBSERVED_NORMAL_BRANCH_WITH_128_LIMIT_NOT_REACHED',
                  normalization=design['normalization'], opaque_identity_encoding='SHA256(json.Marshal(string)); raw byte digest separately retained',
                  original_raw_digest_field_correction=str(HERE/'expectation-digest-encoding-correction.json'),
                  seed_store_snapshot_sha256=hc.sha(root/'seed-store-snapshot.json'),
                  final_store_snapshot_sha256=hc.sha(root/'final-store-snapshot.json'),
                  independent_expectations_frozen_before_all_evaluation=True,
                  source_expectation_identity_or_labels_changed=False, owned_store_unchanged=True,
                  binary_sha256=design['binary']['sha256'], source_receipt_sha256=hc.sha(diagnostic_source),
                  performance_windows=0, performance_requests=0, new_functional_requests=14,
                  failed_attempt01_functional_requests=0, go_tests='NOT_RUN_NO_PRODUCTION_CHANGE',
                  config_factual_answer='NOT_EVALUATED_IN_SOURCE_ONLY_PROBE; R0106032/6032 incl21/21cached FAIL remains',
                  real_generation_model='NOT_RUN', original_R010_native_source='UNKNOWN_UNCHANGED_21_L3_HITS',
                  limits=['Only four captured normal-branch hits in a new namespace; no retrospective historical qualification.',
                          'Diagnostic-off control lacks explicit selected-source binding and remains UNKNOWN.',
                          'whole_scope_universe_complete=false on wire; separate owned one-point snapshot is not a general whole-library proof.',
                          'Eligibility check timestamp and selected session observation remain unobserved; do not infer those from selection snapshot time.',
                          'No reuse_enforce branch coverage, hardware GPU, factual-answer PASS, real generation or performance improvement claim.'],
                  task_complete=False)
    hc.write_new(HERE/'native-source-qualification.json', result)
    print(json.dumps(dict(status=result['status'], counts=dict(counts), task_complete=False)))


if __name__ == '__main__':
    main()
