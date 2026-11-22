"""Audit the closed three-arm run; write only this run's derived report.

The judge emits scripted E/D/U opinions. Independent frozen answer labels, not
those opinions or top-level exact-cache counters, determine a correct L3 HIT.
"""
from collections import Counter
import copy
import datetime as dt
import hashlib
import json
import math
from pathlib import Path

ROOT = Path(__file__).resolve().parent
OUT = ROOT.parent
SOURCE = OUT.parent / 'routecache-final-engineering-20261106'
BINARY = OUT.parent / 'l3-reuse-enforce-20261112-01/checks-01/gateway.exe'
ARMS = (('baseline', 'off/baseline', '基线'),
        ('gateway_off', 'off/gateway', 'Shadow'),
        ('gateway_on', 'on/gateway', 'Enforce'))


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


def stats(values):
    values = sorted(v for v in values if finite(v))
    if not values:
        return dict(n=0, avg=None, p50=None, p95=None, p99=None, max=None)
    return dict(n=len(values), avg=sum(values) / len(values), max=values[-1],
                **{f'p{p}': values[max(0, math.ceil(len(values) * p / 100) - 1)] for p in (50, 95, 99)})


def delta(after, before):
    result = {}
    for key, value in after.items():
        if isinstance(value, dict):
            result[key] = delta(value, before.get(key, {}))
        elif finite(value):
            result[key] = value - before.get(key, 0)
    return result


def fmt(value):
    return 'UNKNOWN' if value is None else f'{value:.3f}'


def distribution(value):
    if not value or value.get('n', 0) == 0:
        return 'UNKNOWN（无有效样本）'
    return ' / '.join(fmt(value.get(key)) for key in ('avg', 'p50', 'p95', 'p99', 'max')) + f" ms（n={value['n']}）"


def comparison(before, after):
    value = {}
    for metric in ('content_ttft_ms', 'native_ttft_ms', 'e2e_ms'):
        value[metric] = {}
        for percentile in ('avg', 'p50', 'p95', 'p99', 'max'):
            a, b = before['latencies'][metric].get(percentile), after['latencies'][metric].get(percentile)
            value[metric][percentile] = dict(before=a, after=b,
                reduction_percent=(1 - b / a) * 100 if finite(a) and a and finite(b) else None)
    a, b = before['request_throughput_rps'], after['request_throughput_rps']
    value['request_throughput'] = dict(before=a, after=b,
        change_percent=(b / a - 1) * 100 if finite(a) and a and finite(b) else None)
    return value


def main():
    if any((ROOT / name).exists() for name in ('REPORT.txt', 'focus.json')):
        raise FileExistsError('retain derived report attempts; report output already exists')
    protocol, summary, execution = (read(ROOT / name) for name in ('PROTOCOL.json', 'summary.json', 'execution.json'))
    checks = {}
    def check(name, condition):
        checks[name] = bool(condition)

    check('complete_execution', execution.get('state') == 'PASS' and execution.get('all_checks_pass') is True)
    check('runner_evidence_checks', summary.get('all_checks_pass') is True)
    check('frozen_C64_60s_120s', protocol.get('concurrency') == 64 and protocol.get('dispatch_seconds') == 60 and protocol.get('grace_seconds') == 120)
    check('declared_order', protocol.get('order') == [item[0] for item in ARMS])
    check('legacy_core_declared', protocol.get('all_gateway_cores') == 'legacy')
    check('only_mode_difference_declared', protocol.get('off_on_only_difference') == 'cache.l3.reuse_shadow.mode')
    check('runner_matches_frozen_protocol', sha(ROOT / 'run.py') == protocol.get('runner_sha256'))
    check('judge_matches_frozen_protocol', sha(ROOT / 'mock_judge.py') == protocol.get('mock_judge_sha256'))
    check('binary_matches_protocol', sha(BINARY) == protocol.get('binary_sha256') and execution.get('binary_unchanged') is True)
    before_source, after_source = read(ROOT / 'source-before.json'), read(ROOT / 'source-after.json')
    check('source_inventory_frozen', sha(ROOT / 'source-before.json') == protocol.get('source_inventory_sha256'))
    check('source_before_after_equal', before_source == after_source and execution.get('source_unchanged') is True)
    check('current_source_matches_declared_inventory', all(sha(SOURCE / name) == digest for name, digest in after_source.items()))
    preserved_before, preserved_after = read(ROOT / 'preserved-before.json'), read(ROOT / 'preserved-after.json')
    check('listed_preserved_inputs_unchanged', preserved_before == preserved_after and execution.get('prior_files_unchanged') is True)
    check('current_preserved_inputs_match', all(sha(Path(name)) == digest for name, digest in preserved_after.items()))
    before_bank, after_bank = read(ROOT / 'bank-before.json'), read(ROOT / 'bank-after.json')
    check('bank_33000_fingerprint_unchanged', before_bank == after_bank and before_bank.get('points') == 33000 and execution.get('bank_unchanged') is True)
    check('bank_matches_sealed_V7', before_bank == read(OUT / 'final-v7-bank-before.json'))
    check('sleep_inhibition_released', execution.get('sleep_inhibition_acquired') is True and execution.get('sleep_inhibition_released') is True)

    manifests = {name: read(ROOT / name / 'manifest.json') for name in ('off', 'on')}
    for name, manifest in manifests.items():
        check(name + '_manifest_frozen', sha(ROOT / name / 'manifest.json') == protocol['frozen_manifests'][name])
        check(name + '_inputs_frozen', sha(ROOT / name / 'inputs.jsonl') == manifest['inputs_sha256'])
        check(name + '_labels_frozen', sha(ROOT / name / 'labels.jsonl') == manifest['labels_sha256'])
        check(name + '_positive_pool_frozen', sha(OUT / 'final-v7-positive-queries.jsonl') == manifest['positive_queries_sha256'])
        check(name + '_binary_frozen', manifest['gateway_sha256'] == protocol['binary_sha256'])
    check('same_frozen_input_and_label_bytes', all(manifests['off'][key] == manifests['on'][key] for key in ('inputs_sha256', 'labels_sha256', 'positive_queries_sha256')))
    configs = {name: read(ROOT / name / 'planned-configs.json') for name in ('off', 'on')}
    shadow_cfg, enforce_cfg = configs['off']['gateway'], configs['on']['gateway']
    changed = copy.deepcopy(shadow_cfg)
    changed['cache']['l3']['reuse_shadow']['mode'] = 'enforce'
    check('actual_gateway_configs_only_mode_differs', changed == enforce_cfg)
    check('both_verifiers_enabled', all(cfg['cache']['l3']['reuse_shadow']['enabled'] is True for cfg in (shadow_cfg, enforce_cfg)))
    check('declared_modes_match_actual_configs', shadow_cfg['cache']['l3']['reuse_shadow']['mode'] == 'shadow' and enforce_cfg['cache']['l3']['reuse_shadow']['mode'] == 'enforce')
    frozen_profile = read(OUT / 'epoch-v7/selected-profile.json')
    check('score_and_margin_not_tuned', all(manifest['options']['score.threshold'] == frozen_profile['options']['score.threshold'] and manifest['options']['score.margin'] == frozen_profile['options']['score.margin'] for manifest in manifests.values()))

    closure_receipts = {}
    for _, folder_name, _ in ARMS:
        paths = list((ROOT / folder_name).rglob('*closed.json'))
        check(folder_name + '_six_close_receipts', len(paths) == 6)
        for path in paths:
            receipt = read(path)
            closure_receipts[str(path.relative_to(ROOT))] = receipt
            check(str(path.relative_to(ROOT)) + '_exit0_no_force', receipt.get('exit_code') == 0 and receipt.get('forced') is False)
    check('exactly_18_arm_closures', len(closure_receipts) == 18)
    dep_receipts = execution.get('owned_dependencies_closed', [])
    check('four_dependencies_closed', len(dep_receipts) == 4 and {item.get('role') for item in dep_receipts} == {'qdrant', 'embedding', 'reranker', 'judge'})
    check('dependencies_not_forced', execution.get('cleanup_no_forced_dependencies') is True and not execution.get('cleanup_errors') and all(item.get('forced') is False for item in dep_receipts))
    for item in dep_receipts:
        check(item['role'] + '_closure_matches_execution', read(ROOT / (item['role'] + '-closed.json')) == {k: v for k, v in item.items() if k != 'role'})
    judge_closed = read(ROOT / 'judge/closed.json')
    judge_log = rows(ROOT / 'judge/requests.jsonl')
    check('judge_closed_cleanly', judge_closed.get('state') == 'CLOSED' and judge_closed.get('all_checks_pass') is True and judge_closed.get('handler_failed') is False)
    check('judge_request_log_digest', sha(ROOT / 'judge/requests.jsonl') == judge_closed.get('request_log_sha256'))
    check('judge_global_log_accounted', len(judge_log) == judge_closed['counters']['received'] == judge_closed['counters']['completed'] and judge_closed['counters']['inflight'] == 0)
    check('judge_global_unique_sequences', sorted(row['sequence'] for row in judge_log) == list(range(1, len(judge_log) + 1)))
    check('judge_audit_errors_zero', judge_closed['counters']['audit_errors'] == 0 and judge_closed['counters']['invalid'] == 0)

    arms = {}
    model_intervals = []
    for name, folder_name, title in ARMS:
        folder = ROOT / folder_name
        root_name = folder_name.split('/')[0]
        arm = summary['arms'][name]
        record_list = read(folder / 'requests-audited.json')
        labels = {row['session_id']: row for row in rows(ROOT / root_name / 'labels.jsonl')}
        repeat = correct = wrong = errors = unexpected_reuse = l3_hits = 0
        hit_rows = []
        families = {}
        seen = set()
        for record in record_list:
            identity = record['session_id']
            if identity in seen or identity not in labels:
                raise ValueError('unmapped or duplicated dispatched identity in ' + name)
            seen.add(identity)
            label = labels[identity]
            is_repeat = label['cohort'] == 'REPEAT'
            repeat += is_repeat
            hit = record['cache_status'] == 'HIT'
            l3 = hit and record['cache_layer'] == 'L3'
            reused = hit or record['cache_status'] == 'MERGED'
            is_correct = bool(record['success'] and l3 and is_repeat and record['answer'] == label['expected_answer'])
            is_wrong = bool(reused and (not is_repeat or record['answer'] != label['expected_answer']))
            correct += is_correct
            wrong += is_wrong
            l3_hits += l3
            unexpected_reuse += reused and not l3
            errors += not record['success']
            check(name + '_raw_label_audit_' + identity,
                  record['cohort'] == label['cohort'] and record['gold_answer'] == label['expected_answer'] and
                  record['correct_l3_hit'] == is_correct and record['wrong_reuse'] == is_wrong and record['prompt_sha_matches'])
            if is_correct:
                hit_rows.append(record)
            if is_repeat:
                family = families.setdefault(label['family'], dict(dispatched=0, correct_l3_hits=0))
                family['dispatched'] += 1
                family['correct_l3_hits'] += is_correct
        total = len(record_list)
        cache_before, cache_after = read(folder / 'cache-before.json'), read(folder / 'cache-after.json')
        sem_before, sem_after = cache_before.get('semantic_l3', {}), cache_after.get('semantic_l3', {})
        outcomes_before, outcomes_after = cache_before.get('outcomes', {}), cache_after.get('outcomes', {})
        semantic_hits_delta = sem_after.get('hits', 0) - sem_before.get('hits', 0)
        outcome_hits_delta = outcomes_after.get('semantic_hit_l3', 0) - outcomes_before.get('semantic_hit_l3', 0)
        check(name + '_correct_hit_GT_and_no_errors', wrong == 0 and errors == 0 and unexpected_reuse == 0)
        check(name + '_L3_hit_accounting', l3_hits == correct == semantic_hits_delta == outcome_hits_delta)
        check(name + '_analysis_matches_independent_counts', arm['groups']['ALL']['dispatched'] == total and arm['groups']['REPEAT']['dispatched'] == repeat and arm['groups']['ALL']['correct_l3_hits'] == correct and arm['groups']['ALL']['wrong_reuse'] == wrong and arm['groups']['ALL']['errors'] == errors)
        check(name + '_strict_5050_prefix', abs(repeat - (total - repeat)) <= 1)
        check(name + '_analysis_checks_pass', arm['all_checks_pass'] is True and all(arm['checks'].values()))
        check(name + '_actual_peak_at_most64', arm['http_concurrency']['peak'] is not None and arm['http_concurrency']['peak'] <= 64)
        if name != 'baseline':
            check(name + '_readonly_no_stores', sem_after.get('stores', 0) - sem_before.get('stores', 0) == 0 and cache_after.get('stores', 0) - cache_before.get('stores', 0) == 0)
        judge_before, judge_after = read(ROOT / (name + '-judge-before.json')), read(ROOT / (name + '-judge-after.json'))
        model_delta = delta(judge_after, judge_before)
        low, high = judge_before['received'], judge_after['received']
        interval = [row for row in judge_log if low < row['sequence'] <= high]
        model_intervals.extend(row['sequence'] for row in interval)
        check(name + '_judge_interval_records', len(interval) == high - low and sorted(row['sequence'] for row in interval) == list(range(low + 1, high + 1)))
        check(name + '_judge_drained', judge_before['inflight'] == 0 and judge_after['inflight'] == 0 and model_delta['received'] == model_delta['completed'])
        generated = Counter(row['decision'] for row in interval if row['valid'])
        sent = Counter(row['decision'] for row in interval if row['valid'] and row['sent_success'])
        check(name + '_judge_decision_delta_matches_log', all(generated.get(k, 0) == model_delta['decision_counts'].get(k, 0) and sent.get(k, 0) == model_delta['sent_decision_counts'].get(k, 0) for k in ('equivalent', 'different', 'unknown')))
        reuse_delta = delta(sem_after.get('reuse_shadow', {}), sem_before.get('reuse_shadow', {}))
        if name == 'baseline':
            check(name + '_no_model_requests', model_delta['received'] == 0)
            check(name + '_no_L3_hits', correct == 0)
        else:
            check(name + '_model_requests_within_reserved_budget', 0 <= model_delta['received'] <= reuse_delta.get('calls_reserved', 0) <= 50000)
            check(name + '_reuse_drained', sem_after['reuse_shadow']['active'] == 0)
            check(name + '_equivalent_not_above_sent_E', reuse_delta.get('equivalent', 0) <= model_delta['sent_decision_counts'].get('equivalent', 0))
            if name == 'gateway_off':
                check(name + '_shadow_never_replays', correct == 0 and sem_after['reuse_shadow'].get('mode') == 'shadow')
            else:
                check(name + '_enforce_hit_not_above_E', correct <= reuse_delta.get('equivalent', 0) and sem_after['reuse_shadow'].get('mode') == 'enforce')
        latencies = {key: arm['groups']['ALL'][key] for key in ('native_ttft_ms', 'content_ttft_ms', 'e2e_ms', 'l3_ms')}
        arms[name] = dict(title=title, dispatched=total, repeat=repeat, new=total - repeat,
            correct_l3_hits=correct, positive_correct_l3_hit_rate=correct / repeat if repeat else None,
            all_request_correct_l3_hit_rate=correct / total if total else None, errors=errors, wrong_reuse=wrong,
            observed_l3_hits=l3_hits, semantic_l3_hits_delta=semantic_hits_delta, outcomes_semantic_hit_l3_delta=outcome_hits_delta,
            request_throughput_rps=arm['native']['request_throughput']['avg'], peak_application_concurrency=arm['http_concurrency']['peak'],
            latencies=latencies, repeat_l3_ms=arm['groups']['REPEAT']['l3_ms'], successful_hit_l3_ms=stats(row['l3_ms'] for row in hit_rows),
            successful_hit_e2e_ms=stats(row['e2e_ms'] for row in hit_rows), successful_hit_content_ttft_ms=stats(row['content_ttft_ms'] for row in hit_rows),
            origin_only_mock_tpot_ms=arm['groups']['origin_only']['mock_decode_wall_per_work_unit_ms'],
            l3_counter_deltas={key: delta(sem_after.get(key, {}), sem_before.get(key, {})) if isinstance(sem_after.get(key), dict) else sem_after.get(key, 0) - sem_before.get(key, 0) for key in ('lookups', 'hits', 'failures', 'timeouts', 'rejections', 'skips')},
            stage_after_snapshot=sem_after.get('stage'), reuse_counter_deltas=reuse_delta, actual_judge_counter_deltas=model_delta,
            actual_judge_sequence_interval=dict(first=low + 1 if high > low else None, last=high if high > low else None), families=families)
    check('judge_arm_intervals_cover_all_requests', sorted(model_intervals) == list(range(1, len(judge_log) + 1)))
    check('judge_final_snapshot_matches_last_arm', judge_closed['counters']['received'] == read(ROOT / 'gateway_on-judge-after.json')['received'])
    evidence_pass = all(checks.values())
    demonstrated = arms['gateway_on']['correct_l3_hits'] > 0 and arms['gateway_on']['wrong_reuse'] == 0 and arms['gateway_on']['errors'] == 0
    passed = evidence_pass and demonstrated
    failure_names = [name for name, passed_check in checks.items() if not passed_check]
    result = dict(generated_utc=dt.datetime.now(dt.timezone.utc).isoformat(),
        state='PASS_LIMITED_MOCK_REPAIR_DEMONSTRATED' if passed else ('INCOMPLETE_ZERO_CORRECT_L3_HIT' if evidence_pass and not demonstrated else 'FAIL_EVIDENCE_OR_SAFETY'),
        all_checks_pass=passed, evidence_checks_pass=evidence_pass, repair_demonstrated_on_this_workload=demonstrated,
        checks=checks, failures=failure_names, arms=arms,
        comparisons={name: comparison(arms[before], arms[after]) for name, before, after in (
            ('shadow_vs_baseline', 'baseline', 'gateway_off'), ('enforce_vs_baseline', 'baseline', 'gateway_on'), ('enforce_vs_shadow', 'gateway_off', 'gateway_on'))},
        arm_closures=closure_receipts, dependency_closures=dep_receipts,
        boundaries=['Scripted E/D/U judge opinions do not establish semantic model accuracy or arbitrary-language safety.',
                    'Zero observed wrong reuse is limited-sample evidence, not a zero-error guarantee.',
                    'Single sequential legacy-core run consumes different-length balanced prefixes and shares dependency warm state.',
                    'Frozen V7 positives are exposed regression material; no fresh independent model-quality holdout was generated.',
                    'Origin Mock answers are not LLM correctness samples; only actual reused answers are checked against frozen GT.',
                    'Token throughput mixes cached seed usage and Mock work units and does not prove real LLM/PPU generation speed.',
                    'Formal B24 acceptance and real judging-model accuracy remain NOT_RUN.'])
    lines = ['RouteCache 三臂真实 L3 返回压测报告（2026-11-12）',
             '判定：' + result['state'],
             '基线 / Shadow / Enforce：64并发、各发压60秒、120秒grace，4 Mock两快两慢，NEW/REPEAT交替50/50。',
             'off/gateway为Shadow，on/gateway为Enforce，两者复核器均开启，实际配置唯一差异是mode；不以off目录名表示复核器关闭。',
             '判定服务持续按实际请求到达顺序循环E/D/U，延时20/35/50ms，不读GT决定意见；各臂模型数量均取before→after差值。',
             '正确L3 HIT必须HTTP/SSE完整成功、HIT/L3、REPEAT且答案逐字匹配冻结GT。主semantic_l3.hits与outcomes.semantic_hit_l3一并对账，不使用顶层精确缓存hits/misses作L3分母。', '']
    if not demonstrated:
        lines.append('Enforce正确L3命中仍为0：本工作负载下L3不命中问题未解决，不可报告修复PASS。')
    if failure_names:
        lines.append('失败检查：' + ', '.join(failure_names))
    for name, _, title in ARMS:
        arm = arms[name]
        lines.extend(['', title + '：',
            f"  请求{arm['dispatched']}，REPEAT {arm['repeat']}，NEW {arm['new']}；正确L3 {arm['correct_l3_hits']}/{arm['repeat']} = {fmt(100 * arm['positive_correct_l3_hit_rate'])}%；整体正确L3命中率 {fmt(100 * arm['all_request_correct_l3_hit_rate'])}%。",
            f"  错误{arm['errors']}；误复用{arm['wrong_reuse']}；实际应用区间并发峰值{arm['peak_application_concurrency']}；原生吞吐{fmt(arm['request_throughput_rps'])}请求/秒。",
            '  首正文TTFT avg/P50/P95/P99/max：' + distribution(arm['latencies']['content_ttft_ms']),
            '  AIPerf TTFT avg/P50/P95/P99/max：' + distribution(arm['latencies']['native_ttft_ms']),
            '  E2E avg/P50/P95/P99/max：' + distribution(arm['latencies']['e2e_ms']),
            '  REPEAT L3查询 avg/P50/P95/P99/max：' + distribution(arm['repeat_l3_ms']),
            '  正确HIT L3查询 avg/P50/P95/P99/max：' + distribution(arm['successful_hit_l3_ms']),
            '  正确HIT E2E avg/P50/P95/P99/max：' + distribution(arm['successful_hit_e2e_ms']),
            f"  HIT对账：raw={arm['observed_l3_hits']}，semantic_l3.hits Δ={arm['semantic_l3_hits_delta']}，outcomes.semantic_hit_l3 Δ={arm['outcomes_semantic_hit_l3_delta']}。",
            '  复核器标量增量：' + json.dumps(arm['reuse_counter_deltas'], ensure_ascii=False),
            '  判定服务实际增量：' + json.dumps(arm['actual_judge_counter_deltas'], ensure_ascii=False),
            '  L3拒绝/预算增量：' + json.dumps(arm['l3_counter_deltas'], ensure_ascii=False)])
    lines.extend(['', '性能变化（降低百分比为负表示退化）：'])
    for name, title in (('shadow_vs_baseline', 'Shadow相对基线'), ('enforce_vs_baseline', 'Enforce相对基线'), ('enforce_vs_shadow', 'Enforce相对Shadow')):
        comp = result['comparisons'][name]
        lines.append('  ' + title + '吞吐变化 ' + fmt(comp['request_throughput']['change_percent']) + '%。')
        for metric, label in (('content_ttft_ms', '首正文TTFT'), ('e2e_ms', 'E2E')):
            lines.append('  ' + title + label + ' avg/P50/P95/P99降低：' + ' / '.join(fmt(comp[metric][p]['reduction_percent']) for p in ('avg', 'p50', 'p95', 'p99')) + ' %。')
    lines.extend(['', '完整性与回收：',
        f"  证据检查通过={evidence_pass}，实际L3修复演示通过={demonstrated}；18份压测客户端/网关/Mock关闭收据均须退出0、无强杀。",
        '  4依赖均须有关闭收据、无强杀；Qdrant/BGE控制台中断退出码不强行要求0，原退出码保留于focus.json。',
        '  所列源码、原池/阈值、二进制和33000向量的ID/payload/float32指纹须前后一致。stage中的分位字段是结束快照，不能当计数增量相加。',
        '  未额外启动依赖、改生产源码、改库、改GT或覆盖原始测量。', '', '解释边界：'])
    lines.extend('  ' + boundary for boundary in result['boundaries'])
    lines.append('  混合token吞吐、缓存回放及回源Mock TPOT均不代表真实模型生成加速；origin_only_mock_tpot_ms单列于focus.json。')
    with (ROOT / 'focus.json').open('x', encoding='utf-8') as stream:
        json.dump(result, stream, ensure_ascii=False, indent=2, allow_nan=False)
    with (ROOT / 'REPORT.txt').open('x', encoding='utf-8') as stream:
        stream.write('\n'.join(lines) + '\n')
    print(json.dumps(dict(state=result['state'], evidence_checks_pass=evidence_pass,
        repair_demonstrated=demonstrated, failures=failure_names, arms={name: {k: arm[k] for k in
        ('dispatched', 'repeat', 'correct_l3_hits', 'positive_correct_l3_hit_rate', 'errors', 'wrong_reuse')} for name, arm in arms.items()}), ensure_ascii=False))
    if not passed:
        raise SystemExit(1)


if __name__ == '__main__':
    main()
