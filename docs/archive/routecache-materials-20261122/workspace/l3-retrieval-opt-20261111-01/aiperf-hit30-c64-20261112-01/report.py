"""Independently audit the frozen single candidate against the >=30% goal.

Reads closed raw/native exports and frozen labels; writes derived files only.
Complete typed proofs may HIT without calling the scripted E/D/U judge.
"""
from collections import Counter
import datetime as dt
import hashlib
import json
import math
from pathlib import Path

ROOT = Path(__file__).resolve().parent
OUT = ROOT.parent
DELIVERY = OUT.parent / 'l3-hit30-20261112-01'
SOURCE = OUT.parent / 'routecache-final-engineering-20261106'
FOLDER = ROOT / 'on/gateway'
OLD_RUN = OUT / 'aiperf-enforce-c64-20261112-01'
BINARY = DELIVERY / 'checks-01/gateway.exe'
ARM_NAME = 'candidate_enforce'


def read(path):
    return json.loads(path.read_text(encoding='utf-8-sig'))


def rows(path):
    with path.open(encoding='utf-8-sig') as stream:
        return [json.loads(line) for line in stream if line.strip()]


def sha(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def finite(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)


def statistics(values):
    values = sorted(value for value in values if finite(value))
    if not values:
        return dict(n=0, avg=None, p50=None, p95=None, p99=None, max=None)
    return dict(n=len(values), avg=sum(values) / len(values), max=values[-1],
        **{f'p{p}': values[max(0, math.ceil(len(values) * p / 100) - 1)] for p in (50, 95, 99)})


def numeric_delta(after, before):
    result = {}
    for key, value in after.items():
        if isinstance(value, dict):
            result[key] = numeric_delta(value, before.get(key, {}))
        elif finite(value):
            result[key] = value - before.get(key, 0)
    return result


def decode_raw(record):
    content = []
    done = finished = False
    invalid = 0
    first_content = last_receive = None
    for response in record.get('responses') or []:
        stamp = response.get('perf_ns')
        if type(stamp) is int:
            last_receive = stamp
        for packet in response.get('packets') or []:
            value = packet.get('value')
            if value == '[DONE]':
                done = True
                continue
            try:
                body = json.loads(value)
            except (ValueError, TypeError):
                invalid += 1
                continue
            if not isinstance(body, dict) or not isinstance(body.get('choices', []), list):
                invalid += 1
                continue
            for choice in body.get('choices') or []:
                if not isinstance(choice, dict):
                    invalid += 1
                    continue
                finished |= choice.get('finish_reason') is not None
                text = (choice.get('delta') or {}).get('content')
                if isinstance(text, str):
                    content.append(text)
                    if text and first_content is None and type(stamp) is int:
                        first_content = stamp
    start = record.get('start_perf_ns')
    ttft = (first_content - start) / 1e6 if type(start) is int and first_content is not None else None
    return dict(answer=''.join(content), done=done, finished=finished, invalid_packets=invalid,
                content_ttft_ms=ttft, start_perf_ns=start, end_perf_ns=last_receive)


def profiling(record):
    return (record.get('metadata') or {}).get('benchmark_phase', 'profiling') == 'profiling'


def measure_peak(records):
    events = Counter()
    invalid = 0
    for record in records:
        start, end = record['start_perf_ns'], record['end_perf_ns']
        if type(start) is not int or type(end) is not int or end < start:
            invalid += 1
            continue
        events[start] += 1
        events[end] -= 1
    active = peak = 0
    for stamp in sorted(events):
        active += events[stamp]
        peak = max(peak, active)
    return dict(peak=peak if events else None, terminal_active=active, invalid_intervals=invalid,
                basis='same-host monotonic application dispatch-to-final-output intervals; not packet/EOF activity')


def fmt(value):
    return 'UNKNOWN' if value is None else f'{value:.3f}'


def distribution(value):
    if value['n'] == 0:
        return 'UNKNOWN（无有效样本）'
    return ' / '.join(fmt(value[key]) for key in ('avg', 'p50', 'p95', 'p99', 'max')) + f" ms（n={value['n']}）"


def main():
    if any((ROOT / name).exists() for name in ('REPORT.txt', 'focus.json')):
        raise FileExistsError('retain existing derived reports; use a new report attempt')
    protocol, summary, execution = (read(ROOT / name) for name in ('PROTOCOL.json', 'summary.json', 'execution.json'))
    qualified = read(DELIVERY / 'QUALIFIED.json')
    manifest = read(ROOT / 'on/manifest.json')
    checks = {}
    def check(name, condition):
        checks[name] = bool(condition)

    check('execution_complete', execution.get('state') == 'PASS' and execution.get('all_checks_pass') is True)
    check('runner_arm_checks', summary.get('all_checks_pass') is True)
    check('qualified_source_and_binary', qualified.get('all_checks_pass') is True)
    check('single_candidate_C64_60s', protocol.get('order') == [ARM_NAME] and protocol.get('concurrency') == 64 and protocol.get('dispatch_seconds') == 60 and protocol.get('grace_seconds') == 120)
    check('goal_threshold_frozen_30_percent', protocol['acceptance']['minimum_positive_correct_l3_hit_rate'] == 0.30 and protocol['acceptance']['require_zero_wrong_reuse'] and protocol['acceptance']['require_zero_main_http_errors'])
    check('runner_protocol_digest', sha(ROOT / 'run.py') == protocol['runner_sha256'])
    check('judge_protocol_digest', sha(ROOT / 'mock_judge.py') == protocol['mock_judge_sha256'])
    check('binary_unchanged', sha(BINARY) == protocol['binary_sha256'] == qualified['binary_sha256'] == manifest['gateway_sha256'] and execution.get('binary_unchanged') is True)
    before_source, after_source = read(ROOT / 'source-before.json'), read(ROOT / 'source-after.json')
    check('source_inventory_protocol_digest', sha(ROOT / 'source-before.json') == protocol['source_inventory_sha256'])
    check('source_before_after_qualified_equal', before_source == after_source == qualified['source_sha256'] and execution.get('source_unchanged') is True)
    check('current_source_matches_qualified', all(sha(SOURCE / name) == digest for name, digest in after_source.items()))
    preserved_before, preserved_after = read(ROOT / 'preserved-before.json'), read(ROOT / 'preserved-after.json')
    check('listed_old_files_preserved', preserved_before == preserved_after and execution.get('prior_files_unchanged') is True)
    check('current_preserved_files_match', all(sha(Path(name)) == digest for name, digest in preserved_after.items()))
    bank_before, bank_after = read(ROOT / 'bank-before.json'), read(ROOT / 'bank-after.json')
    check('sealed_33000_bank_unchanged', bank_before == bank_after == read(OUT / 'final-v7-bank-before.json') and bank_before.get('points') == 33000 and execution.get('bank_unchanged') is True)
    check('manifest_frozen', sha(ROOT / 'on/manifest.json') == protocol['frozen_manifests']['on'])
    for name, key in (('inputs.jsonl', 'inputs_sha256'), ('labels.jsonl', 'labels_sha256')):
        check(name + '_matches_manifest_and_original_bytes', sha(ROOT / 'on' / name) == manifest[key] == sha(OLD_RUN / 'on' / name))
    check('original_positive_pool_unchanged', sha(OUT / 'final-v7-positive-queries.jsonl') == manifest['positive_queries_sha256'])
    profile = read(OUT / 'epoch-v7/selected-profile.json')
    check('original_frozen_parameters_not_tuned', all(manifest['options'].get(key) == value for key, value in profile['options'].items() if key != 'execution_core'))
    current_cfg = read(ROOT / 'on/planned-configs.json')['gateway']
    old_cfg = read(OLD_RUN / 'on/planned-configs.json')['gateway']
    check('same_measurement_config_as_previous_enforce', current_cfg == old_cfg)
    check('readonly_enforce_legacy', current_cfg['cache']['read_only'] is True and current_cfg['cache']['l3']['reuse_shadow']['enabled'] is True and current_cfg['cache']['l3']['reuse_shadow']['mode'] == 'enforce' and current_cfg['cache']['l3']['execution_core'] == 'legacy')

    native_rows = [row for row in rows(FOLDER / 'aiperf/profile_export.jsonl') if profiling(row)]
    raw_rows = [row for row in rows(FOLDER / 'aiperf/profile_export_raw.jsonl') if profiling(row)]
    native = {row['metadata']['x_request_id']: row for row in native_rows}
    labels = {row['session_id']: row for row in rows(ROOT / 'on/labels.jsonl')}
    audited = {row['session_id']: row for row in read(FOLDER / 'requests-audited.json')}
    export = read(FOLDER / 'aiperf/profile_export_aiperf.json')
    check('complete_AIPerf_export', export.get('is_complete') is True and export.get('aiperf_version') == '0.13.0')
    check('unique_native_ids', len(native) == len(native_rows))
    check('native_raw_count_equal', len(native_rows) == len(raw_rows))
    records = []
    identities = set()
    for raw in raw_rows:
        metadata = raw.get('metadata') or {}
        identity, request_id = metadata.get('conversation_id'), metadata.get('x_request_id')
        if identity in identities or identity not in labels or request_id not in native:
            raise ValueError('duplicate/unmapped raw identity or missing native record')
        identities.add(identity)
        label, row = labels[identity], native[request_id]
        decoded = decode_raw(raw)
        trace = row.get('trace_data') or {}
        headers = {str(key).lower(): str(value) for key, value in (trace.get('response_headers') or {}).items()}
        status, layer = headers.get('x-cache-status'), headers.get('x-cache-layer')
        hit, reused = status == 'HIT', status in ('HIT', 'MERGED')
        success = raw.get('status') == 200 and decoded['done'] and decoded['finished'] and decoded['invalid_packets'] == 0 and not metadata.get('was_cancelled') and not raw.get('error') and not row.get('error')
        repeat = label['cohort'] == 'REPEAT'
        correct = success and hit and layer == 'L3' and repeat and decoded['answer'] == label['expected_answer']
        wrong = reused and (not repeat or decoded['answer'] != label['expected_answer'])
        prompt = ''.join(message.get('content', '') for message in (raw.get('payload') or {}).get('messages', []) if message.get('role') == 'user')
        check('raw_prompt_frozen_' + identity, hashlib.sha256(prompt.encode()).hexdigest() == label['prompt_sha256'])
        prior = audited.get(identity)
        check('independent_raw_agrees_with_runner_' + identity, prior is not None and prior['success'] == success and prior['correct_l3_hit'] == correct and prior['wrong_reuse'] == wrong and prior['answer'] == decoded['answer'] and prior['gold_answer'] == label['expected_answer'])
        try:
            l3_ms = float(headers['x-semantic-query-ms'])
        except (KeyError, TypeError, ValueError):
            l3_ms = None
        if l3_ms is not None and (not math.isfinite(l3_ms) or l3_ms < 0):
            l3_ms = None
        metrics = row.get('metrics') or {}
        records.append(dict(identity=identity, sequence=label['sequence'], family=label.get('family'), repeat=repeat,
            success=bool(success), correct_l3_hit=bool(correct), wrong_reuse=bool(wrong),
            new_reuse=bool(reused and not repeat), cache_status=status, cache_layer=layer,
            l3_ms=l3_ms, native_ttft_ms=(metrics.get('time_to_first_token') or {}).get('value'),
            e2e_ms=(metrics.get('request_latency') or {}).get('value'), **decoded))
    total = len(records)
    repeat_rows = [row for row in records if row['repeat']]
    hit_rows = [row for row in records if row['correct_l3_hit']]
    success_rows = [row for row in records if row['success']]
    repeat_count, correct = len(repeat_rows), len(hit_rows)
    errors = sum(not row['success'] for row in records)
    wrong = sum(row['wrong_reuse'] for row in records)
    new_reuse = sum(row['new_reuse'] for row in records)
    actual_l3_hits = sum(row['cache_status'] == 'HIT' and row['cache_layer'] == 'L3' for row in records)
    unexpected_reuse = sum(row['cache_status'] == 'MERGED' or (row['cache_status'] == 'HIT' and row['cache_layer'] != 'L3') for row in records)
    required = (3 * repeat_count + 9) // 10
    rate_reached = repeat_count > 0 and correct >= required
    arm = summary['arms'][ARM_NAME]
    before_cache, after_cache = read(FOLDER / 'cache-before.json'), read(FOLDER / 'cache-after.json')
    before_sem, after_sem = before_cache['semantic_l3'], after_cache['semantic_l3']
    semantic_hit_delta = after_sem['hits'] - before_sem['hits']
    outcome_hit_delta = after_cache['outcomes']['semantic_hit_l3'] - before_cache['outcomes']['semantic_hit_l3']
    peak = measure_peak(records)
    check('all_dispatched_prefix_preserved', sorted(row['sequence'] for row in records) == list(range(total)))
    check('strict_5050_dispatched_prefix', abs(repeat_count - (total - repeat_count)) <= 1)
    check('all_main_requests_successful', total > 0 and errors == 0)
    check('zero_GT_wrong_reuse', wrong == 0)
    check('zero_NEW_reuse', new_reuse == 0)
    check('only_L3_semantic_reuse', unexpected_reuse == 0)
    check('independent_correct_hits_account', correct == actual_l3_hits == semantic_hit_delta == outcome_hit_delta == arm['groups']['REPEAT']['correct_l3_hits'])
    check('independent_denominators_account', total == arm['groups']['ALL']['dispatched'] and repeat_count == arm['groups']['REPEAT']['dispatched'])
    check('runner_target_fields_match_integer_goal', summary['required_correct_repeat_hits'] == required and summary['goal_target_reached'] == rate_reached and execution['goal_target_reached'] == rate_reached)
    check('AIPerf_native_counts_match', export['request_count']['avg'] == total and export['completed_request_count']['avg'] == len(success_rows))
    check('actual_application_peak_at_most64', peak['invalid_intervals'] == 0 and peak['terminal_active'] == 0 and peak['peak'] is not None and peak['peak'] <= 64)
    check('original_arm_integrity_checks', arm['all_checks_pass'] is True and all(arm['checks'].values()))
    check('no_semantic_or_exact_stores', after_sem['stores'] - before_sem['stores'] == 0 and after_cache['stores'] - before_cache['stores'] == 0 and after_cache.get('l1_admissions', 0) - before_cache.get('l1_admissions', 0) == 0)

    before_judge, after_judge = read(ROOT / (ARM_NAME + '-judge-before.json')), read(ROOT / (ARM_NAME + '-judge-after.json'))
    judge_delta = numeric_delta(after_judge, before_judge)
    reuse_delta = numeric_delta(after_sem['reuse_shadow'], before_sem.get('reuse_shadow', {}))
    first, last = before_judge['received'], after_judge['received']
    judge_log = rows(ROOT / 'judge/requests.jsonl')
    interval = [row for row in judge_log if first < row['sequence'] <= last]
    judge_closed = read(ROOT / 'judge/closed.json')
    check('judge_actual_calls_within_reserved', 0 <= judge_delta['received'] <= reuse_delta['calls_reserved'] <= current_cfg['cache']['l3']['reuse_shadow']['max_calls'])
    check('judge_closed_auditable', judge_closed.get('all_checks_pass') is True and judge_closed.get('state') == 'CLOSED' and judge_closed.get('handler_failed') is False and sha(ROOT / 'judge/requests.jsonl') == judge_closed['request_log_sha256'])
    check('judge_sequence_accounting', len(judge_log) == judge_closed['counters']['received'] == judge_closed['counters']['completed'] and sorted(row['sequence'] for row in judge_log) == list(range(1, len(judge_log) + 1)))
    check('judge_arm_window_accounting', len(interval) == judge_delta['received'] and sorted(row['sequence'] for row in interval) == list(range(first + 1, last + 1)))
    generated = Counter(row['decision'] for row in interval if row['valid'])
    sent = Counter(row['decision'] for row in interval if row['valid'] and row['sent_success'])
    check('judge_EDU_deltas_account', all(generated.get(key, 0) == judge_delta['decision_counts'].get(key, 0) and sent.get(key, 0) == judge_delta['sent_decision_counts'].get(key, 0) for key in ('equivalent', 'different', 'unknown')))
    check('judge_no_audit_or_protocol_errors', judge_closed['counters']['audit_errors'] == 0 and judge_closed['counters']['invalid'] == 0)
    check('judge_and_reuse_drained', before_judge['inflight'] == 0 and after_judge['inflight'] == 0 and judge_closed['counters']['inflight'] == 0 and after_sem['reuse_shadow']['active'] == 0)
    # No HIT <= E check: complete deterministic proofs do not call the judge.

    closures = {str(path.relative_to(ROOT)): read(path) for path in FOLDER.rglob('*closed.json')}
    check('exactly_six_arm_closures', len(closures) == 6)
    check('arm_processes_exit0_no_force', all(item.get('exit_code') == 0 and item.get('forced') is False for item in closures.values()))
    deps = execution.get('owned_dependencies_closed', [])
    check('four_dependencies_closed', len(deps) == 4 and {item['role'] for item in deps} == {'qdrant', 'embedding', 'reranker', 'judge'})
    check('no_forced_dependencies_or_cleanup_errors', execution.get('cleanup_no_forced_dependencies') is True and not execution.get('cleanup_errors') and all(item.get('forced') is False for item in deps))
    check('dependency_close_receipts_match', all(read(ROOT / (item['role'] + '-closed.json')) == {key: value for key, value in item.items() if key != 'role'} for item in deps))
    check('sleep_inhibition_released', execution.get('sleep_inhibition_acquired') is True and execution.get('sleep_inhibition_released') is True)

    families = {}
    for row in repeat_rows:
        item = families.setdefault(row['family'], dict(dispatched=0, correct_l3_hits=0, errors=0, wrong_reuse=0))
        item['dispatched'] += 1
        item['correct_l3_hits'] += row['correct_l3_hit']
        item['errors'] += not row['success']
        item['wrong_reuse'] += row['wrong_reuse']
    for item in families.values():
        item['positive_correct_l3_hit_rate'] = item['correct_l3_hits'] / item['dispatched']
    latencies = {key: statistics(row[key] for row in success_rows) for key in ('native_ttft_ms', 'content_ttft_ms', 'e2e_ms', 'l3_ms')}
    hit_latencies = {key: statistics(row[key] for row in hit_rows) for key in ('native_ttft_ms', 'content_ttft_ms', 'e2e_ms', 'l3_ms')}
    auxiliary_errors = dict(semantic_failures=after_sem['failures'] - before_sem['failures'],
        semantic_timeouts=after_sem['timeouts'] - before_sem['timeouts'], reuse_errors=reuse_delta.get('errors', 0),
        reuse_canceled=reuse_delta.get('canceled', 0), judge_invalid=judge_delta.get('invalid', 0),
        judge_write_errors=judge_delta.get('write_errors', 0), judge_audit_errors=judge_delta.get('audit_errors', 0))
    bounded_snapshots = dict(query_p95_ms=after_sem.get('query_p95_ms'), reuse_latency_samples=after_sem['reuse_shadow'].get('latency_samples'),
        reuse_latency_p95_ms=after_sem['reuse_shadow'].get('latency_p95_ms'), stage=after_sem.get('stage'),
        scope='End-of-arm bounded diagnostic samples; percentiles are snapshots, not deltas or the full-run latency population.')
    evidence_pass = all(checks.values())
    passed = evidence_pass and rate_reached and errors == 0 and wrong == 0 and new_reuse == 0
    state = 'PASS_FROZEN_MOCK_GOAL_30_PERCENT' if passed else ('NOT_REACHED_30_PERCENT' if evidence_pass and not rate_reached else 'FAIL_MAIN_GT_OR_EVIDENCE')
    failures = [name for name, value in checks.items() if not value]
    result = dict(generated_utc=dt.datetime.now(dt.timezone.utc).isoformat(), state=state,
        all_checks_pass=passed, evidence_checks_pass=evidence_pass, goal_target_reached=passed,
        rate_target_reached=rate_reached, required_correct_repeat_hits=required,
        goal=dict(minimum_rate_numerator=3, minimum_rate_denominator=10, denominator='all dispatched REPEAT requests, including errors/cancellations'),
        dispatched=total, repeat=repeat_count, new=total - repeat_count, correct_l3_hits=correct,
        positive_correct_l3_hit_rate=correct / repeat_count if repeat_count else None,
        all_request_correct_l3_hit_rate=correct / total if total else None,
        main_http_errors=errors, wrong_reuse=wrong, new_reuse=new_reuse,
        L3_hit_accounting=dict(raw=actual_l3_hits, semantic_hits_delta=semantic_hit_delta, outcomes_semantic_hit_l3_delta=outcome_hit_delta),
        request_throughput_rps=export['request_throughput']['avg'], native_benchmark_duration=export.get('benchmark_duration'),
        latency_ms=latencies, successful_hit_latency_ms=hit_latencies, repeat_l3_ms=statistics(row['l3_ms'] for row in repeat_rows),
        families=families, actual_concurrency=peak, reuse_counter_deltas=reuse_delta,
        actual_judge_counter_deltas=judge_delta, judge_sequence_window=dict(first=first + 1 if last > first else None, last=last if last > first else None),
        auxiliary_errors=auxiliary_errors, bounded_runtime_snapshots=bounded_snapshots,
        origin_only_mock_tpot_ms=arm['groups']['origin_only']['mock_decode_wall_per_work_unit_ms'],
        arm_closures=closures, dependency_closures=deps, checks=checks, failures=failures,
        boundaries=['One current candidate arm; previous baseline/shadow were not rerun and are not a fresh matched comparison.',
            'The original 2000-positive exposed V7 pool, input/label bytes, bank, thresholds and scripted E/D/U policy were retained.',
            'Complete typed proofs can HIT through the original path without a judge call; actual HIT count may exceed Mock Equivalent opinions.',
            'Scripted Mock opinions do not measure a real semantic judging model or arbitrary-language accuracy.',
            'Zero wrong reuse is finite-sample evidence, not a universal zero-error guarantee; this run is not a fresh independent holdout.',
            'Main HTTP errors and auxiliary model/dependency errors are separate; auxiliary failure-open errors are preserved rather than hidden.',
            'ALL/HIT exported latency distributions cover successful profiling requests dispatched in the 60s window, including their grace-period completion.',
            'Runtime diagnostic P95 snapshots use bounded retained windows and must not be substituted for full-run exported P95.',
            'Mock output work units and cached replay usage do not establish real LLM/PPU token generation speed or formal B24 acceptance.'])
    lines = ['RouteCache 正例正确L3命中率≥30%验收（2026-11-12）', '结论：' + state,
        f"全部实际REPEAT分母={repeat_count}；至少需要ceil(3×{repeat_count}/10)={required}个正确HIT；实际{correct}个，命中率{fmt(100 * correct / repeat_count) if repeat_count else 'UNKNOWN'}%。",
        f"总请求{total}，NEW {total - repeat_count}；整体正确L3命中率{fmt(100 * correct / total) if total else 'UNKNOWN'}%。主HTTP错误{errors}，GT错复用{wrong}，NEW复用{new_reuse}。",
        '本轮仅on/gateway候选臂：C64、发压60秒、grace120秒、4 Mock；未重复基线或Shadow。',
        f"L3对账：raw={actual_l3_hits}，semantic_l3.hits Δ={semantic_hit_delta}，outcomes.semantic_hit_l3 Δ={outcome_hit_delta}；不把顶层精确hits/misses用作L3计数。",
        f"AIPerf原生吞吐：{fmt(result['request_throughput_rps'])}请求/秒（原生计量窗口见focus.json；不以完成数除60抬高吞吐）。", '',
        '完整导出窗口延时 avg/P50/P95/P99/max：']
    for key, label in (('content_ttft_ms', 'ALL首正文TTFT'), ('native_ttft_ms', 'ALL原生TTFT'), ('e2e_ms', 'ALL E2E'), ('l3_ms', 'ALL L3查询')):
        lines.append('  ' + label + '：' + distribution(latencies[key]))
    for key, label in (('l3_ms', '正确HIT L3查询'), ('content_ttft_ms', '正确HIT首正文TTFT'), ('e2e_ms', '正确HIT E2E')):
        lines.append('  ' + label + '：' + distribution(hit_latencies[key]))
    lines.extend(['', '每族实际正例命中率：'])
    for family, item in sorted(families.items()):
        lines.append(f"  {family}: {item['correct_l3_hits']}/{item['dispatched']} = {fmt(100 * item['positive_correct_l3_hit_rate'])}%；错误{item['errors']}，误复用{item['wrong_reuse']}。")
    lines.extend(['', '辅助链路与圈定窗口：',
        '  辅助错误（独立于主HTTP错误）：' + json.dumps(auxiliary_errors, ensure_ascii=False),
        '  实际判定服务各计数增量：' + json.dumps(judge_delta, ensure_ascii=False),
        '  复核器标量增量：' + json.dumps(reuse_delta, ensure_ascii=False),
        '  完整typed proof无需Mock判定，HIT允许多于Equivalent数；实际calls只需不超过reserved与冻结预算。',
        '  结束时有界诊断窗口快照：' + json.dumps(bounded_snapshots, ensure_ascii=False),
        '  上述P95是对应有界保留样本窗口，不能相加作计数增量，也不能冒充完整运行期P95。', '',
        '证据与回收：', f"  证据检查={evidence_pass}，完整Goal条件={passed}；实际应用请求区间并发峰值={peak['peak']}。",
        '  6个客户端/网关/Mock关闭收据须退出0且无强杀；4个依赖须关闭且无强杀，原退出码保留。',
        '  源码/资格/二进制、33000条ID-payload-float32库指纹、原输入/labels/GT与原阈值均核对冻结文件。'])
    if failures:
        lines.append('失败检查：' + ', '.join(failures))
    if not rate_reached:
        lines.append('未达到30%目标；本轮不得宣称Goal完成。')
    lines.extend(['', '边界：'] + ['  ' + item for item in result['boundaries']])
    with (ROOT / 'focus.json').open('x', encoding='utf-8') as stream:
        json.dump(result, stream, ensure_ascii=False, indent=2, allow_nan=False)
    with (ROOT / 'REPORT.txt').open('x', encoding='utf-8') as stream:
        stream.write('\n'.join(lines) + '\n')
    print(json.dumps({key: result[key] for key in ('state', 'all_checks_pass', 'goal_target_reached', 'repeat',
        'required_correct_repeat_hits', 'correct_l3_hits', 'positive_correct_l3_hit_rate', 'main_http_errors', 'wrong_reuse', 'new_reuse', 'failures')}, ensure_ascii=False))
    if not passed:
        raise SystemExit(1)


if __name__ == '__main__':
    main()
