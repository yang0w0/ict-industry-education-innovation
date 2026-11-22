"""Read-only, separately scoped adjudication of the frozen cache-origin audit.

Preserves the original FAIL. No benchmark, source, harness or linked raw file is
modified. Policy follows public M11/M0 contracts, not implementation inspection.
"""
import argparse
import collections
import hashlib
import html
import json
import math
import os
import re
import statistics
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent
SOURCE = ROOT.parent / 'routecache-stage-delivery-20261106/ch15-main'
FAILURE_KEYS = ['payload_mismatch', 'output_units_mismatch', 'new_reused', 'multiple_origin_stages',
                'origin_stage_missing', 'raw_native_ttft_mismatch', 'mock_echo_mismatch']

def read(path):
    return json.loads(Path(path).read_text('utf-8-sig'))

def sha(path):
    with Path(path).open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()

def finite(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)

def stats(values):
    values = sorted(float(x) for x in values if finite(x) and x >= 0)
    if not values:
        return dict(n=0, mean=None, p95=None, p99=None, min=None, max=None)
    return dict(n=len(values), mean=statistics.fmean(values), min=values[0], max=values[-1],
                p95=values[math.ceil(len(values) * .95) - 1], p99=values[math.ceil(len(values) * .99) - 1])

def structured(path):
    with Path(path).open(encoding='utf-8', errors='replace') as stream:
        for line in stream:
            at = line.find('{')
            if at < 0:
                continue
            try:
                record = json.loads(line[at:])
            except ValueError:
                continue
            if isinstance(record, dict):
                yield record

def policy(config, access):
    l3 = config['cache']['l3']
    if l3.get('overlap_upstream', False):
        return 'ALLOWED_EXPLICIT_OVERLAP'
    if l3.get('execution_core', 'legacy') == 'staged':
        verdict = access.get('request_execution_stage1_verdict')
        if verdict in ['escalate', 'definite_miss']:
            return 'ALLOWED_STAGED_EARLY_DISPATCH_' + verdict.upper()
        if verdict in ['candidates', 'lookup_complete']:
            return 'FAIL_CONTRADICTS_WAIT_BEFORE_DISPATCH_CONTRACT'
        return 'UNKNOWN_STAGE1_DISPATCH_PROVENANCE'
    return 'FAIL_SERIAL_NONOVERLAP_CACHE_WITH_ORIGIN'

def client_replay_records(path, hit_sessions):
    result = collections.defaultdict(list)
    # Avoid re-parsing every streaming packet of non-HIT requests; their input,
    # output and native-wire checks remain in the immutable primary audit.
    session_pattern = re.compile(r'(?<!\\)"conversation_id"\s*:\s*"([^"\\]+)"')
    with Path(path).open(encoding='utf-8') as stream:
        for line in stream:
            match = session_pattern.search(line)
            if not match or match.group(1) not in hit_sessions:
                continue
            raw = json.loads(line)
            if raw.get('metadata', {}).get('benchmark_phase') != 'profiling':
                continue
            sid = raw['metadata']['conversation_id']
            content = done = finish = 0
            for response in raw.get('responses', []):
                for packet in response.get('packets', []):
                    value = packet.get('value')
                    if value == '[DONE]':
                        done += 1
                        continue
                    if not isinstance(value, str):
                        continue
                    try:
                        obj = json.loads(value)
                    except ValueError:
                        continue
                    for choice in obj.get('choices', []):
                        text = (choice.get('delta') or {}).get('content')
                        content += isinstance(text, str) and bool(text)
                        finish += choice.get('finish_reason') is not None
            result[sid].append(dict(http_status=raw.get('status'), content_events=content,
                                    done_events=done, finish_events=finish, error=raw.get('error')))
    return result

def mock_costs(events):
    return dict(observed_terminal_records=len(events),
                statuses=dict(collections.Counter(e.get('status', 'UNKNOWN') for e in events)),
                output_work_units_sum=sum(e['output_work_units'] for e in events if finite(e.get('output_work_units'))),
                first_content_observed=sum(finite(e.get('first_content_elapsed_ms')) and e['first_content_elapsed_ms'] >= 0 for e in events),
                queue_wall_ms=stats(e.get('queue_wall_ms') for e in events),
                prefill_wall_ms=stats(e.get('prefill_wall_ms') for e in events),
                generation_done_elapsed_ms=stats(e.get('generation_done_elapsed_ms') for e in events),
                raw_decode_wall_ms=stats(e.get('decode_wall_ms') for e in events),
                raw_decode_warning='cancelled records have decode_start_elapsed_ms=0 and first_content=-1; raw decode_wall_ms can include queue/prefill and is not valid pure decode time',
                pure_decode_compute_cost='UNKNOWN', remote_compute_release='UNKNOWN',
                no_terminal_record='absence is not proof that the adapter was never called')

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--bench-root', type=Path, default=ROOT / 'bench-combined')
    parser.add_argument('--self-test', action='store_true')
    args = parser.parse_args()
    if args.self_test:
        cfg = {'cache': {'l3': {'execution_core': 'staged', 'overlap_upstream': False}}}
        assert policy(cfg, {'request_execution_stage1_verdict': 'escalate'}).startswith('ALLOWED')
        assert policy(cfg, {'request_execution_stage1_verdict': 'candidates'}).startswith('FAIL')
        assert policy(cfg, {}).startswith('UNKNOWN')
        cfg['cache']['l3']['execution_core'] = 'legacy'
        assert policy(cfg, {}).startswith('FAIL')
        cfg['cache']['l3']['overlap_upstream'] = True
        assert policy(cfg, {}).startswith('ALLOWED')
        print('SELF_TEST_PASS strict public-contract branches')
        return
    begin = time.perf_counter()
    bench = args.bench_root.resolve()
    manifest, summary = read(bench / 'manifest.json'), read(bench / 'summary.json')
    view, original_verify = read(bench / 'analysis-view.json'), read(bench / 'verification.json')
    verify_pin = sha(bench / 'verification.json')
    api_path, config_path = SOURCE / 'docs/interfaces/api.md', SOURCE / 'docs/interfaces/config.md'
    api = api_path.read_text('utf-8')
    assert 'escalate' in api and '成功上游响应头先返回' in api
    checks, group_results, adjudicated, all_hit_origins = [], [], [], []
    def check(name, passed, detail=None):
        checks.append(dict(name=name, passed=bool(passed), detail=detail))
    check('original_FAIL_retained', original_verify['status'] == 'FAIL_BENCHMARK_EVIDENCE_COMPLETENESS')
    check('only_original_all_audits_pass_failed', [x['check'] for x in original_verify['checks'] if not x['passed']] == ['all_audits_pass'])
    check('18_complete', len(summary['arms']) == len(manifest['arms']) == 18 and summary['all_complete'])
    check('manifest_original_view_byte_identity', sha(ROOT / 'bench/manifest.json') == sha(bench / 'manifest.json') == view['original_manifest_sha256'])
    for name, digest in manifest['harness_sha256'].items():
        check('frozen_harness:' + name, sha(bench / name) == sha(ROOT / 'bench' / name) == digest)
    for path, digest in manifest['artifacts'].items():
        check('artifact:' + path, sha(path) == digest)
    for path_key, digest_key in [('inputs_path', 'inputs_sha256'), ('labels_path', 'labels_sha256'), ('primes_path', 'prime_sha256')]:
        check(digest_key, sha(manifest[path_key]) == manifest[digest_key])
    check('source_snapshot', sha(manifest['source_snapshot_path']) == manifest['source_snapshot_sha256'])
    recovery = read(ROOT / 'recovery-protocol.json')
    for collection_name, collection in [('retained_failed', recovery['failed_startup']['original_failed_files_sha256']),
                                        ('retained_completed', recovery['original_completed_files_sha256'])]:
        mismatches = [p for p, digest in collection.items() if sha(p) != digest]
        check(collection_name, not mismatches, mismatches)
    totals = collections.Counter()
    identity = []
    primary = {a['name']: a for a in summary['arms']}
    for arm in manifest['arms']:
        name = arm['name']; folder = bench / 'runs' / name
        source = Path(view['group_sources'][name])
        mismatches, samefile_count, compared = [], 0, 0
        # Compare every original runtime file. Derived analysis outputs are not
        # raw evidence and may exist only in the offline view.
        for original in sorted(source.rglob('*')):
            if not original.is_file() or original.name in ['analysis.json', 'requests-audited.json']:
                continue
            counterpart = folder / original.relative_to(source)
            compared += 1
            if not counterpart.is_file() or sha(original) != sha(counterpart):
                mismatches.append(str(original.relative_to(source)))
            elif os.path.samefile(original, counterpart):
                samefile_count += 1
        identity.append(dict(arm=name, original=str(source), view=str(folder), files_compared=compared,
                             samefile_count=samefile_count, mismatches=mismatches))
        check(name + ':all_original_runtime_bytes_equal_view', not mismatches, compared)
        cfg = read(bench / 'configs' / (name + '.json'))
        check(name + ':config_pin', sha(bench / 'configs' / (name + '.json')) == manifest['config_sha256'][name] == sha(ROOT / 'bench/configs' / (name + '.json')))
        rows = read(folder / 'requests-audited.json')
        current = primary[name]
        check(name + ':other_primary_failure_constraints_zero', all(current['audit'].get(k, 0) == 0 for k in FAILURE_KEYS), {k: current['audit'].get(k, 0) for k in FAILURE_KEYS})
        check(name + ':business_success_and_wire_peak', current['errors'] == 0 and current['audit']['peak_client_inflight'] == arm['concurrency'])
        check(name + ':NEW_reuse_independent', not any(r['cached'] and r['cohort'] == 'NEW' for r in rows))
        business_ids = {r['request_id'] for r in rows}
        hits = [r for r in rows if r['cached']]
        access = collections.defaultdict(list)
        for event in structured(folder / 'gateway.log'):
            if event.get('request_id') in business_ids and event.get('path') == '/v1/chat/completions' and 'status' in event:
                access[event['request_id']].append(event)
        mock = collections.defaultdict(list)
        for path in folder.glob('mock-*.log'):
            for event in structured(path):
                if event.get('event') == 'mock_request_stages' and event.get('request_id') in business_ids:
                    mock[event['request_id']].append(event)
        check(name + ':no_duplicate_Mock_receipt', all(len(v) <= 1 for v in mock.values()))
        observed_do = [e['semantic_overlap_do_calls'] for values in access.values() for e in values if 'semantic_overlap_do_calls' in e]
        check(name + ':no_duplicate_Do_where_observed', all(finite(v) and 0 <= v <= 1 for v in observed_do))
        replay = client_replay_records(folder / 'aiperf/profile_export_raw.jsonl', {r['session_id'] for r in hits})
        check(name + ':one_complete_client_replay_per_HIT', all(len(replay[r['session_id']]) == 1 and
              replay[r['session_id']][0]['http_status'] == 200 and replay[r['session_id']][0]['content_events'] == 1 and
              replay[r['session_id']][0]['done_events'] == replay[r['session_id']][0]['finish_events'] == 1 and
              not replay[r['session_id']][0]['error'] for r in hits))
        observed_hit_access = [access[r['request_id']] for r in hits if access.get(r['request_id'])]
        check(name + ':one_terminal_cache_selection_where_logged', all(len(entries) == 1 and entries[0].get('request_execution_selected_outcome') == 'cache' for entries in observed_hit_access))
        group_cases = []
        for row in hits:
            events = mock.get(row['request_id'], [])
            if not events:
                continue
            entry = access[row['request_id']][0] if len(access.get(row['request_id'], [])) == 1 else {}
            result = policy(cfg, entry)
            assertions = dict(single_mock_terminal=len(events) == 1,
                              one_client_replay=len(replay[row['session_id']]) == 1,
                              policy_allows=result.startswith('ALLOWED'))
            if not cfg['cache']['l3'].get('overlap_upstream', False):
                clocks = [entry.get(k) for k in ['semantic_overlap_do_start_elapsed_ns', 'semantic_overlap_lookup_done_elapsed_ns',
                          'semantic_overlap_cancel_requested_elapsed_ns', 'semantic_overlap_do_return_elapsed_ns',
                          'semantic_overlap_work_released_elapsed_ns', 'request_execution_cleanup_done_elapsed_ns']]
                assertions.update(
                    repeat_L3_hit=row['cohort'] == 'REPEAT' and row['cache_layer'] == 'L3' and row['cache_status'] == 'HIT',
                    unique_do=entry.get('semantic_overlap_do_calls') == 1,
                    cache_selected=entry.get('request_execution_selected_outcome') == 'cache',
                    real_callback=entry.get('request_execution_pre_adapter_callback_entered') is True,
                    lookup_joined=entry.get('request_execution_lookup_joined') is True,
                    lookup_not_abandoned=entry.get('request_execution_lookup_abandoned') is False,
                    cancellation_order=all(finite(v) for v in clocks) and clocks == sorted(clocks),
                    mock_cancelled_before_visible_content=all(e.get('status') == 'cancelled_or_incomplete' and e.get('output_work_units') == 0 and e.get('first_content_elapsed_ms') == -1 for e in events))
            case = dict(arm=name, request_id=row['request_id'], session_id=row['session_id'],
                        explicit_overlap=cfg['cache']['l3'].get('overlap_upstream', False), execution_core=cfg['cache']['l3'].get('execution_core', 'legacy'),
                        stage1_verdict=entry.get('request_execution_stage1_verdict'), policy=result, assertions=assertions,
                        status='PASS_OBSERVED_PATH' if all(assertions.values()) else ('UNKNOWN' if result.startswith('UNKNOWN') else 'FAIL'),
                        replay=replay[row['session_id']],
                        access={k: v for k, v in entry.items() if k.startswith(('request_execution_', 'semantic_overlap_')) or k in ['cache_status', 'cache_outcome', 'semantic_reason', 'duration_ms']},
                        mock_terminals=events, remote_compute_release='UNKNOWN', internal_transition_count='UNKNOWN: final winner scalar is not a transition trace')
            group_cases.append(case); all_hit_origins.append(case)
            if not case['explicit_overlap']:
                adjudicated.append(case)
        check(name + ':all_observed_HIT_origin_paths_conform', all(c['status'] == 'PASS_OBSERVED_PATH' for c in group_cases))
        check(name + ':old_disputed_count_exactly_explained', current['audit'].get('unexpected_origin_for_cache', 0) == sum(not c['explicit_overlap'] for c in group_cases))
        hit_mock = [event for row in hits for event in mock.get(row['request_id'], [])]
        group_results.append(dict(arm=name, requests=len(rows), hits=len(hits),
                                  explicit_overlap=cfg['cache']['l3'].get('overlap_upstream', False),
                                  cache_winner_scalars_observed=len(observed_hit_access),
                                  HIT_Do_calls_observed=dict(collections.Counter(str(entries[0].get('semantic_overlap_do_calls')) for entries in observed_hit_access)),
                                  HIT_internal_Do_count_unobserved=len(hits) - len(observed_hit_access),
                                  all_Do_counters_observed=len(observed_do),
                                  matched_HIT_Mock_requests=sum(bool(mock.get(r['request_id'])) for r in hits),
                                  disputed_count=current['audit'].get('unexpected_origin_for_cache', 0),
                                  actual_HIT_origin_costs=mock_costs(hit_mock)))
        totals.update(requests=len(rows), hits=len(hits), hit_mock_requests=sum(bool(mock.get(r['request_id'])) for r in hits),
                      logged_hit_winners=len(observed_hit_access), unlogged_hit_winners=len(hits) - len(observed_hit_access))
    check('exact_seven_disputed_paths', len(adjudicated) == 7)
    check('all_seven_are_documented_escalate', all(c['stage1_verdict'] == 'escalate' and c['status'] == 'PASS_OBSERVED_PATH' for c in adjudicated))
    check('original_verify_bytes_unchanged', sha(bench / 'verification.json') == verify_pin)
    events = [event for case in all_hit_origins for event in case['mock_terminals']]
    passed = all(c['passed'] for c in checks)
    result = dict(schema='separate-execution-policy-adjudication-v1',
                  status='PASS_SCOPED_OBSERVED_EXECUTION_POLICY' if passed else 'FAIL_OR_UNKNOWN_EXECUTION_POLICY',
                  original_verify_status=original_verify['status'], original_verify_sha256=verify_pin,
                  original_verify_not_rewritten=True,
                  audit_error='frozen analyzer treated every overlap=false core as serial, omitting documented staged early dispatch on escalate/definite_miss',
                  contract=dict(api_path=str(api_path), api_sha256=sha(api_path), api_lines='103,113; explicit overlap 5 and1273',
                                config_path=str(config_path), config_sha256=sha(config_path), config_lines='93,263'),
                  manifest_sha256=sha(bench / 'manifest.json'), analysis_view_sha256=sha(bench / 'analysis-view.json'),
                  script_sha256=sha(Path(__file__)), checks=checks, original_view_identity=identity,
                  totals=dict(totals), groups=group_results, seven_disputed_requests=adjudicated,
                  all_HIT_with_observed_origin=all_hit_origins, all_HIT_origin_costs=mock_costs(events),
                  boundaries=dict(behavior='one terminal cache winner where logged and one client replay for every HIT; internal state transition count remains UNKNOWN',
                                  Do='no duplicate Do where counters exist; logging-disabled isolated groups cannot prove exact callback counts, but no duplicate Mock receipt is observed',
                                  side_effects='all real Mock receipt/queue/prefill recorded; zero output units does not mean zero remote work',
                                  raw_decode='cancelled pre-first-content Mock decode_wall_ms is not pure decode time',
                                  performance_acceptance='NOT_DECIDED', real_model_performance='NOT_TESTED', semantic_answer_correctness='NOT_PROVEN_BY_MOCK', remote_release='UNKNOWN'),
                  elapsed_seconds=time.perf_counter() - begin)
    (ROOT / 'audit_execution_policy.json').write_text(json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    def esc(value):
        return html.escape(str(value))
    def table(headers, rows):
        return '<table><tr>' + ''.join('<th>' + esc(h) + '</th>' for h in headers) + '</tr>' + ''.join('<tr>' + ''.join('<td>' + esc(v) + '</td>' for v in row) + '</tr>' for row in rows) + '</table>'
    page = ['<!doctype html><html lang="zh-CN"><meta charset="utf-8"><title>执行策略独立审计</title><style>body{font:15px system-ui;margin:28px;line-height:1.6}table{border-collapse:collapse;margin:16px 0}td,th{border:1px solid #bbb;padding:7px}th{background:#eaf0f6}</style>',
            '<h1>执行策略独立审计：保留原始 FAIL</h1><p>' + esc(result['status']) + '</p>',
            '<p>原冻结 verification.json 仍为 FAIL，未修改源码、harness、manifest、receipt 或 raw。独立审计仅裁决旧规则是否适用，不把完整性结论包装为性能或语义正确性验收。</p>',
            '<p>公开契约 api.md:103 规定 staged 的 escalate/definite_miss 可提前派发；:113 规定合法 HIT 在成功上游响应头之前可选为最终结果并取消生成。因此 overlap=false 不等于 staged 完全串行。</p>',
            table(['7条原争议请求', 'request_id', 'Stage1', 'Do_calls', '最终winner', 'Mock终端', '判定'], [
                [c['arm'], c['request_id'], c['stage1_verdict'], c['access'].get('semantic_overlap_do_calls'), c['access'].get('request_execution_selected_outcome'), c['mock_terminals'][0].get('status'), c['status']] for c in adjudicated]),
            '<h2>全部命中与实际回源</h2>',
            table(['组', 'HIT N', '可见最终cache winner N', 'HIT Do分布', '有实际Mock终端记录的HIT N', '旧争议N'], [
                [g['arm'], g['hits'], g['cache_winner_scalars_observed'], json.dumps(g['HIT_Do_calls_observed']), g['matched_HIT_Mock_requests'], g['disputed_count']] for g in group_results]),
            '<p>全部 ' + esc(totals['hits']) + ' 个 HIT 均独立核验只有一次完整客户端回放。' + esc(totals['logged_hit_winners']) +
            ' 个有日志的 HIT 最终 winner 为 cache，记录中无重复 Do；日志关闭的隔离组内部 callback/状态转换次数保持 UNKNOWN。没有重复 Mock 终端记录。</p>',
            '<p>' + esc(totals['hit_mock_requests']) + ' 个 HIT 确有 Mock 回源记录，全部成本保留；零输出工作单位不代表零后台工作。队列和 prefill 有实际耗时，取消记录中 decode_start=0/first_content=-1 的 decode_wall 字段混入前置时间，不能当纯解码成本。远端算力释放仍 UNKNOWN。</p>',
            '<p>原始文件与离线副本按各组映射逐文件 SHA 比较；其他原始审计失败约束均须为零，原始 verification 的其他 checks 均保留。所有断言、31条实际回源HIT、7条争议路径及真实成本见 audit_execution_policy.json。</p></html>']
    (ROOT / 'audit_execution_policy.html').write_text('\n'.join(page), encoding='utf-8')
    print(json.dumps(dict(status=result['status'], totals=dict(totals), disputed=len(adjudicated), failed_checks=[c for c in checks if not c['passed']], seconds=result['elapsed_seconds']), ensure_ascii=False))
    if not passed:
        raise SystemExit(1)

if __name__ == '__main__':
    main()
