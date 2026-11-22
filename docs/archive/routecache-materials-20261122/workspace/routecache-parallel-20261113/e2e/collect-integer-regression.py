"""Freeze the observed native integer failure and its exact development replay cases."""
import argparse
import hashlib
import json
from pathlib import Path
import re
from prepare import ROOT, read, save, sha, copy_verified


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--run', type=Path, required=True)
    parser.add_argument('--version', default='versions/combined-final-memo-03')
    args = parser.parse_args()
    run = args.run.resolve()
    version = (ROOT / args.version).resolve()
    protocol, result, closed = (read(run / n) for n in ('PROTOCOL.json', 'RESULT.json', 'CLOSED.json'))
    observations = read(run / 'observations.json')
    assert isinstance(observations, list) and len(observations) == result['requests'] == 24
    frozen = read(version / 'SOURCE-FROZEN.json')
    assert protocol['binary_sha256'] == frozen['binaries']['gateway.exe'] == sha(version / 'bin/gateway.exe')
    assert protocol['source_zip_sha256'] == frozen['source_zip_sha256']
    assert sha(run / 'gateway/config.json') == sha(run / 'gateway-restart/config.json') == protocol['config_sha256']
    assert read(run / 'gateway/config.json') == protocol['config']
    assert result['passed'] is False and result['new_L3_contract_pass'] is False
    assert result['L3_recall'] == {'hits': 0, 'total': 4}
    assert result['bad_reused'] == 0 and result['correct_exact_hits'] == 8
    assert closed['passed'] and all(not x['forced'] for x in closed['closures'])
    assert all(x['worker_joined'] and x['active_work_after_join'] == x['pending_semantic_tasks'] == 0
               and x['forced_cancel'] is False and x['elapsed_ms'] <= 8000 for x in closed['drains'])
    audit = {x['request_id']: x for x in (json.loads(line) for line in (run / 'oracle-audit.jsonl').read_text('utf-8-sig').splitlines())}
    aliases = {x['case']: x for x in observations if x['case'].endswith('-swapped')}
    assert len(aliases) == 4
    replay = []
    for name, question, answer in protocol['cases']:
        match = re.search(r'长([^、]+)、宽([^，]+)', question)
        assert match
        variant = question[:match.start()] + f'长{match[2]}、宽{match[1]}' + question[match.end():]
        row = aliases[name + '-swapped']
        assert hashlib.sha256(variant.encode()).hexdigest() == audit[row['request_id']]['question_sha256']
        assert row['actual'] == answer and row['status'] == 'MISS'
        before, after = row['semantic_before'], row['semantic_after']
        assert after['rejections']['missing_slot'] - before['rejections']['missing_slot'] == 1
        assert after['stage']['stage2_runs'] == before['stage']['stage2_runs']
        replay.append({'case': row['case'], 'base_question': question, 'question': variant, 'answer': answer,
                       'messages': [{'role': 'user', 'content': variant}], 'stream': True,
                       'required_status': 'HIT', 'required_layer': 'L3', 'baseline_status': row['status'],
                       'request_id': row['request_id'], 'before_index': before['stage1_index'],
                       'observed_rejection_delta': {'missing_slot': 1, 'stage2_runs': 0}})
    base = protocol['cases'][0][1]
    negatives = [
        ('numeric-negative', base.replace('宽9厘米', '宽10厘米'), '140', True, []),
        ('unit-negative', base.replace('以平方厘米为单位', '以平方毫米为单位'), '12600', False, []),
        ('format-negative', base.replace('仅输出一个整数。', '只输出“面积为 N 平方厘米。”'), '面积为 126 平方厘米。', True, []),
        ('context-negative', base, '127', False, [{'role': 'user', 'content': '本轮所有面积结果再加1。'}, {'role': 'assistant', 'content': '已记录。'}]),
    ]
    for name, question, answer, stream, history in negatives:
        row = next(x for x in observations if x['case'] == name)
        assert row['status'] == 'MISS' and row['actual'] == answer and row['stream'] == stream
        assert hashlib.sha256(question.encode()).hexdigest() == audit[row['request_id']]['question_sha256']
    target = version / 'evidence/integer-v10-failure-01'
    assert not target.exists(), 'Preserve the first native failure bundle'
    target.mkdir(parents=True)
    files = [p for p in run.iterdir() if p.is_file() and p.suffix in ('.json', '.jsonl', '.log')]
    for folder in ('gateway', 'gateway-restart'):
        files.extend(p for p in (run / folder).iterdir() if p.is_file())
    for folder in ('bank',):
        files.extend(p for p in (run / folder).glob('*-closed.json'))
        files.extend(p for p in (run / folder).glob('*-started.json'))
    raw_manifest = {}
    for original in files:
        name = original.relative_to(run).as_posix()
        expected = sha(original)
        copy_verified(original, target / 'raw' / name, expected)
        raw_manifest[name] = expected
    scripts = {}
    for name, expected in protocol['scripts_sha256'].items():
        original = run.parents[1] / name
        actual = sha(original) if original.is_file() else None
        scripts[name] = {'expected_sha256': expected, 'live_sha256': actual, 'captured_original_bytes': actual == expected}
        if actual == expected:
            copy_verified(original, target / 'raw-scripts' / name, expected)
    save(target / 'RAW-SHA256.json', raw_manifest)
    save(target / 'SCRIPT-SNAPSHOTS.json', scripts)
    save(target / 'REPLAY-SPEC.json', {
        'scope': 'Independent development fixture, not terminal holdout or performance',
        'baseline_source_zip_sha256': protocol['source_zip_sha256'], 'baseline_binary_sha256': protocol['binary_sha256'],
        'positive_seed_cases': protocol['cases'], 'swapped_L3_cases': replay,
        'negative_cases': [{'case': n, 'messages': h + [{'role': 'user', 'content': q}], 'answer': a,
                            'stream': stream, 'required_status': 'MISS'} for n, q, a, stream, h in negatives],
        'bad_source_rule': 'For each seed first inject integer answer+1 and return it unchanged as MISS without learning; next valid source must still MISS, then JSON/SSE exact hits must be correct',
        'required_outcomes': {'correct_exact_hits': 8, 'swapped_L3_hits': 4, 'swapped_cases': 4,
                              'negative_MISS': 4, 'bad_reused': 0, 'total_requests': 24},
        'pairing_rule': 'Same frozen case/message/stream/GT definitions and protected config thresholds/fences; separate owned namespace and new source/binary qualification. Preserve actual origin received/completed/canceled work; no assumed performance gain.',
        'do_not_execute_raw_scripts': 'Raw scripts import owning-mainline helpers. Reuse only within owner-controlled private fixture or adapt all roots under a new explicit window.'})
    summary = {'status': 'NATIVE_INTEGER_CONTRACT_FAILED', 'binary_sha256': protocol['binary_sha256'],
               'source_zip_sha256': protocol['source_zip_sha256'], 'fixture_config_sha256': protocol['config_sha256'],
               'requests': 24, 'correct_exact_hits': 8, 'bad_reused': 0, 'swapped_L3_hits': 0,
               'swapped_total': 4, 'negative_MISS': 4, 'per_swap_missing_slot_delta': 1,
               'stage2_runs_for_swaps': 0, 'native_close_passed_under_integer_fixture_policy': True,
               'classification': 'Conservative L3 false-negative contract gap; precise root cause pending M8 owner diagnosis',
               'primary_owner_thread': '01a1d1f8-f6c1-7b43-888b-d54d3aba4a66',
               'primary_module': 'M8 semantic retrieval/slot contract', 'E2E_role': 'Preserve evidence and compare frozen regression cases on new qualified candidate',
               'full_Go_vet_public_E2E': 'NOT_RUN', 'raw_script_snapshots_complete': all(x['captured_original_bytes'] for x in scripts.values())}
    save(target / 'BINDING.json', summary)
    save(version / 'NATIVE-INTEGER-GATE.json', summary)
    save(version / 'RUN-ELIGIBILITY.json', {'state': 'KNOWN_INTEGER_HTTP_FAILURE_WAIT_NEW_CANDIDATE',
         'source_zip_sha256': protocol['source_zip_sha256'], 'gateway_sha256': protocol['binary_sha256'],
         'reason': 'Hold final public run-all until repaired candidate is qualified and paired targeted comparison passes'})
    print(json.dumps({k: summary[k] for k in ('status', 'requests', 'correct_exact_hits', 'swapped_L3_hits', 'negative_MISS', 'bad_reused', 'raw_script_snapshots_complete')}))


if __name__ == '__main__':
    main()
