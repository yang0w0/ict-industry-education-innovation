"""Report closed three-arm Mock measurements; never edits raw evidence."""
from collections import Counter
import copy
import hashlib
import json
import math
from pathlib import Path

ROOT = Path(__file__).resolve().parent
ARMS = {'baseline': ('off', 'baseline'), 'gateway_off': ('off', 'gateway'),
        'gateway_on': ('on', 'gateway')}
PERCENTILES = ('avg', 'p50', 'p95', 'p99')
DECISIONS = ('equivalent', 'different', 'unknown')


def read(path):
    return json.loads(path.read_text(encoding='utf-8-sig'))


def sha(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def save(name, value):
    with (ROOT / name).open('x', encoding='utf-8') as stream:
        json.dump(value, stream, ensure_ascii=False, indent=2, allow_nan=False)


def finite(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)


def fmt(value):
    return 'UNKNOWN（无样本）' if not finite(value) else f'{value:.3f}'


def ratio(top, bottom):
    return top / bottom if bottom else None


def change(before, after):
    return dict(before=before, after=after,
                difference=after - before if finite(before) and finite(after) else None,
                change_percent=(after / before - 1) * 100 if finite(before) and before and finite(after) else None)


def stats(values):
    values = sorted(value for value in values if finite(value))
    if not values:
        return dict(n=0, avg=None, p50=None, p95=None, p99=None, max=None)
    return dict(n=len(values), avg=sum(values) / len(values), max=values[-1],
                **{f'p{p}': values[max(0, math.ceil(len(values) * p / 100) - 1)] for p in (50, 95, 99)})


def audit_judge(closed):
    total = 0
    decisions = Counter()
    sent = Counter()
    failed_writes = 0
    durations = []
    sequences = set()
    for line in (ROOT / 'judge/requests.jsonl').open(encoding='utf-8'):
        if not line.strip():
            continue
        row = json.loads(line)
        total += 1
        assert set(row) == {'sequence', 'decision', 'delay_ms', 'started_utc', 'started_monotonic_ns',
                            'text_meta', 'valid', 'sent_success', 'invalid_reason', 'finished_utc',
                            'finished_monotonic_ns', 'elapsed_ms'}, 'unexpected judge audit fields'
        assert isinstance(row['sequence'], int) and row['sequence'] > 0 and row['sequence'] not in sequences
        sequences.add(row['sequence'])
        index = (row['sequence'] - 1) % 3
        assert row['decision'] == DECISIONS[index] and row['delay_ms'] == (20, 35, 50)[index]
        assert row['valid'] is True and row['invalid_reason'] is None
        assert set(row['text_meta']) == {'current_question', 'cached_question', 'cached_answer'}
        for item in row['text_meta'].values():
            assert set(item) == {'chars', 'utf8_bytes', 'sha256'}
            assert item['chars'] > 0 and item['utf8_bytes'] >= item['chars']
            assert len(item['sha256']) == 64 and all(c in '0123456789abcdef' for c in item['sha256'])
        assert row['finished_monotonic_ns'] >= row['started_monotonic_ns']
        assert abs(row['elapsed_ms'] - (row['finished_monotonic_ns'] - row['started_monotonic_ns']) / 1e6) < 1e-6
        decisions[row['decision']] += 1
        if row['sent_success']:
            sent[row['decision']] += 1
        else:
            failed_writes += 1
        durations.append(row['elapsed_ms'])
    counters = closed['counters']
    assert sequences == set(range(1, total + 1)), 'judge receive identities are missing or duplicated'
    assert counters['invalid'] == 0 and counters['audit_errors'] == 0
    assert counters['received'] == counters['completed'] == total and counters['inflight'] == 0
    assert failed_writes == counters['write_errors']
    assert {k: decisions[k] for k in DECISIONS} == counters['decision_counts']
    assert {k: sent[k] for k in DECISIONS} == counters['sent_decision_counts']
    assert sha(ROOT / 'judge/requests.jsonl') == closed['request_log_sha256']
    assert (ROOT / 'judge/requests.jsonl').stat().st_size == closed['request_log_bytes']
    return dict(received=total, completed=total, inflight=0, invalid=0, audit_errors=0,
                write_errors=failed_writes, decision_counts={k: decisions[k] for k in DECISIONS},
                sent_decision_counts={k: sent[k] for k in DECISIONS}, handler_elapsed_ms=stats(durations),
                no_plaintext_audit_fields=True)


def main():
    assert not (ROOT / 'REPORT.txt').exists() and not (ROOT / 'focus.json').exists(), 'retain previous reports'
    summary = read(ROOT / 'summary.json')
    execution = read(ROOT / 'execution.json')
    protocol = read(ROOT / 'PROTOCOL.json')
    assert set(summary['arms']) == set(ARMS) and summary['all_checks_pass'] is True
    assert execution['state'] == 'PASS' and execution['all_checks_pass'] is True
    for key in ('source_unchanged', 'prior_files_unchanged', 'binary_unchanged', 'bank_unchanged',
                'cleanup_no_forced_dependencies', 'sleep_inhibition_released'):
        assert execution[key] is True, key
    assert read(ROOT / 'source-before.json') == read(ROOT / 'source-after.json')
    assert read(ROOT / 'preserved-before.json') == read(ROOT / 'preserved-after.json')
    assert read(ROOT / 'bank-before.json') == read(ROOT / 'bank-after.json')
    assert read(ROOT / 'bank-before.json')['points'] == 33000
    assert protocol['all_gateway_cores'] == 'legacy' and protocol['concurrency'] == 64
    assert protocol['dispatch_seconds'] == 60 and protocol['grace_seconds'] == 120
    assert not execution['cleanup_errors']
    deps = execution['owned_dependencies_closed']
    assert len(deps) == 4 and {r['role'] for r in deps} == {'qdrant', 'embedding', 'reranker', 'judge'}
    assert all(row['forced'] is False for row in deps)
    closures = {}
    for name, (root_name, face) in ARMS.items():
        folder = ROOT / root_name / face
        files = list(folder.rglob('*closed.json'))
        assert len(files) == 6, name + ': expected AIPerf, gateway and four Mock closures'
        for path in files:
            record = read(path)
            assert record['forced'] is False and record['exit_code'] == 0, str(path)
            closures[path.relative_to(ROOT).as_posix()] = record
    assert len(closures) == 18
    judge_closed = read(ROOT / 'judge/closed.json')
    assert judge_closed['state'] == 'CLOSED' and judge_closed['all_checks_pass'] is True
    assert judge_closed['handler_failed'] is False
    judge_audit = audit_judge(judge_closed)
    focus = dict(all_checks_pass=True, scope='One sequential synthetic Mock comparison; no real semantic accuracy claim',
                 protocol=protocol, arms={}, comparisons={}, judge_audit=judge_audit,
                 arm_process_closures=closures, dependency_closures=deps,
                 source_files_verified=len(read(ROOT / 'source-before.json')),
                 old_files_verified=len(read(ROOT / 'preserved-before.json')),
                 bank=read(ROOT / 'bank-after.json'))
    cumulative_actual = 0
    previous_after = None
    configs = {}
    for name, (root_name, face) in ARMS.items():
        folder = ROOT / root_name / face
        arm = summary['arms'][name]
        assert arm['all_checks_pass'] is True and all(arm['checks'].values())
        groups = arm['groups']
        totals, repeats = groups['ALL'], groups['REPEAT']
        assert totals['errors'] == 0 and totals['wrong_reuse'] == 0
        assert abs(repeats['dispatched'] - groups['NEW']['dispatched']) <= 1
        assert arm['http_concurrency']['peak'] <= 64
        assert arm['http_concurrency']['invalid_intervals'] == 0
        before_cache = read(folder / 'cache-before.json')
        after_cache = read(folder / 'cache-after.json')
        before_l3 = before_cache.get('semantic_l3', {})
        after_l3 = after_cache.get('semantic_l3', {})
        before_shadow = before_l3.get('reuse_shadow')
        after_shadow = after_l3.get('reuse_shadow')
        before_judge = read(ROOT / (name + '-judge-before.json'))
        after_judge = read(ROOT / (name + '-judge-after.json'))
        for snapshot in (before_judge, after_judge):
            assert snapshot['invalid'] == 0 and snapshot['audit_errors'] == 0
            assert snapshot['received'] == snapshot['completed'] and snapshot['inflight'] == 0
        if previous_after is not None:
            assert before_judge['received'] == previous_after['received']
        else:
            assert before_judge['received'] == 0
        previous_after = after_judge
        actual = after_judge['received'] - before_judge['received']
        assert actual >= 0
        cumulative_actual += actual
        reservations = (after_shadow or {}).get('calls_reserved', 0) - (before_shadow or {}).get('calls_reserved', 0)
        if name == 'gateway_on':
            assert after_shadow is not None and after_shadow['enabled'] is True
            assert actual <= reservations <= 50000 and after_shadow['active'] == 0
        else:
            assert actual == 0 and reservations == 0 and after_shadow is None
        decision_delta = {key: after_judge['decision_counts'][key] - before_judge['decision_counts'][key] for key in DECISIONS}
        sent_delta = {key: after_judge['sent_decision_counts'][key] - before_judge['sent_decision_counts'][key] for key in DECISIONS}
        expected = Counter(DECISIONS[(n - 1) % 3] for n in range(before_judge['received'] + 1, after_judge['received'] + 1))
        assert decision_delta == {key: expected[key] for key in DECISIONS}
        assert sum(decision_delta.values()) == actual
        assert all(0 <= sent_delta[k] <= decision_delta[k] for k in DECISIONS)
        configs[name] = read(folder / 'instance/config.json')
        assert configs[name]['cache']['l3']['execution_core'] == 'legacy'
        manifest = read(ROOT / root_name / 'manifest.json')
        assert sha(ROOT / root_name / 'inputs.jsonl') == manifest['inputs_sha256']
        assert sha(ROOT / root_name / 'labels.jsonl') == manifest['labels_sha256']
        assert manifest['gateway_sha256'] == protocol['binary_sha256']
        rejection_delta = {k: v - before_l3.get('rejections', {}).get(k, 0) for k, v in after_l3.get('rejections', {}).items()}
        focus['arms'][name] = dict(total_requests=totals['dispatched'], repeat_requests=repeats['dispatched'],
            new_requests=groups['NEW']['dispatched'], success=totals['success'], errors=totals['errors'],
            wrong_reuse=totals['wrong_reuse'], correct_l3_hits=repeats['correct_l3_hits'],
            positive_correct_l3_hit_rate=ratio(repeats['correct_l3_hits'], repeats['dispatched']),
            overall_correct_l3_hit_rate=ratio(totals['correct_l3_hits'], totals['dispatched']),
            actual_application_peak=arm['http_concurrency']['peak'], groups=groups,
            rps=arm['native']['request_throughput']['avg'], native=arm['native'],
            cache_paths=totals['paths'], semantic_rejections_delta=rejection_delta,
            semantic_stage_after=after_l3.get('stage'), shadow_before=before_shadow, shadow_after=after_shadow,
            judge_before=before_judge, judge_after=after_judge,
            mock_actual_requests=actual, calls_reserved=reservations, reserved_without_observed_request=reservations - actual,
            mock_decision_counts=decision_delta, mock_sent_decision_counts=sent_delta,
            mock_write_errors=after_judge['write_errors'] - before_judge['write_errors'])
    assert cumulative_actual == judge_audit['received']
    assert previous_after['received'] == judge_closed['counters']['received']
    assert sha(ROOT / 'off/inputs.jsonl') == sha(ROOT / 'on/inputs.jsonl')
    assert sha(ROOT / 'off/labels.jsonl') == sha(ROOT / 'on/labels.jsonl')
    compared = copy.deepcopy(configs['gateway_off'])
    compared['cache']['l3']['reuse_shadow']['enabled'] = True
    assert compared == configs['gateway_on'], 'off/on actual configs differ beyond enabled'
    for label, before_name, after_name in [('on_vs_off', 'gateway_off', 'gateway_on'),
                                         ('off_vs_baseline', 'baseline', 'gateway_off'),
                                         ('on_vs_baseline', 'baseline', 'gateway_on')]:
        before, after = focus['arms'][before_name], focus['arms'][after_name]
        comparison = dict(rps=change(before['rps'], after['rps']))
        for metric in ('native_ttft_ms', 'content_ttft_ms', 'e2e_ms', 'l3_ms'):
            comparison[metric] = {p: change(before['groups']['ALL'][metric][p], after['groups']['ALL'][metric][p]) for p in PERCENTILES}
        focus['comparisons'][label] = comparison
    names = list(ARMS)
    lines = ['RouteCache 4 Mock / C64 三臂影子接入压测（2026-11-12）',
             'baseline：同一当前二进制、缓存关闭、round_robin；gateway_off/on：相同路由与只读L3，仅影子enabled不同。',
             '三臂均固定legacy、各发压60秒、grace120秒；4 Mock两快两慢，回源每请求128个Mock输出工作单位。',
             '判定模型为本机脚本Mock：按实际POST序号循环 Equivalent/Different/Unknown，并分别模拟20/35/50ms。',
             'Mock判定与题意、题号、GT无关；意见数不能当作缓存HIT或真实语义准确率。', '',
             '指标 | baseline | gateway_off | gateway_on',
             '--- | --- | --- | ---']
    def table(label, values):
        lines.append(label + ' | ' + ' | '.join(str(value) for value in values))
    arms = focus['arms']
    for label, key in [('请求总数', 'total_requests'), ('REPEAT', 'repeat_requests'), ('NEW', 'new_requests'),
                       ('请求错误', 'errors'), ('误复用', 'wrong_reuse'), ('实际应用请求/输出区间峰值', 'actual_application_peak')]:
        table(label, [arms[name][key] for name in names])
    table('真实正确L3命中/REPEAT', [f"{arms[n]['correct_l3_hits']}/{arms[n]['repeat_requests']} ({fmt(100 * arms[n]['positive_correct_l3_hit_rate'])}%)" for n in names])
    table('整体正确L3命中率', [fmt(100 * arms[n]['overall_correct_l3_hit_rate']) + '%' for n in names])
    table('AIPerf吞吐 请求/秒', [fmt(arms[n]['rps']) for n in names])
    for metric, title in [('native_ttft_ms', 'AIPerf TTFT'), ('content_ttft_ms', '首正文TTFT'), ('e2e_ms', 'E2E'),
                          ('l3_ms', 'ALL L3查询头')]:
        for p in PERCENTILES:
            table(title + ' ' + p + ' ms', [fmt(arms[n]['groups']['ALL'][metric][p]) for n in names])
    for group, title in [('REPEAT', 'REPEAT L3查询头'), ('L3_correct_positive', '成功L3 HIT查询头')]:
        table(title + '样本数', [arms[n]['groups'][group]['l3_ms']['n'] for n in names])
        for p in PERCENTILES:
            table(title + ' ' + p + ' ms', [fmt(arms[n]['groups'][group]['l3_ms'][p]) for n in names])
    lines += ['', '对照变化（正吞吐变化表示提升；正延时变化表示退化，负数原样保留）：']
    for name, comparison in focus['comparisons'].items():
        lines.append(name + '：吞吐变化 ' + fmt(comparison['rps']['change_percent']) + '%。')
        for metric, title in [('native_ttft_ms', 'AIPerf TTFT'), ('content_ttft_ms', '首正文TTFT'), ('e2e_ms', 'E2E')]:
            lines.append('  ' + title + ' avg/P50/P95/P99差值(ms)：' + ' / '.join(fmt(comparison[metric][p]['difference']) for p in PERCENTILES))
            lines.append('  ' + title + ' avg/P50/P95/P99变化(%)：' + ' / '.join(fmt(comparison[metric][p]['change_percent']) for p in PERCENTILES))
    lines += ['', '影子计数与Mock实际收件对账：']
    for name in names:
        arm = arms[name]
        lines.append(name + '：' + json.dumps(dict(actual_mock_requests=arm['mock_actual_requests'], calls_reserved=arm['calls_reserved'],
            reserved_without_observed_request=arm['reserved_without_observed_request'], mock_decisions=arm['mock_decision_counts'],
            mock_sent_decisions=arm['mock_sent_decision_counts'], mock_write_errors=arm['mock_write_errors']), ensure_ascii=False))
        lines.append('  完整reuse_shadow结束快照：' + json.dumps(arm['shadow_after'], ensure_ascii=False))
        lines.append('  原L3拒绝计数增量：' + json.dumps(arm['semantic_rejections_delta'], ensure_ascii=False))
    lines += ['Judge最终账本：' + json.dumps(judge_audit, ensure_ascii=False),
              '保留名额可能在取消前消耗而未实际出站；server发送成功不证明客户端完成读取、采纳意见或复用缓存。',
              'Judge write_errors=' + str(judge_audit['write_errors']) + '。非零时可涉及客户端取消或传输失败；未逐条证实，不强归因，也不将其隐藏或改写为主请求错误。', '',
              '核验：18份客户端/网关/4Mock臂进程关闭收据均退出0、无强杀；4个依赖均已回收、无强杀。',
              '依赖退出码保留原值：' + json.dumps({row['role']: row['exit_code'] for row in deps}, ensure_ascii=False),
              'Judge invalid/audit_errors=0，received=completed、inflight=0，序号/固定循环/审计SHA均对账。',
              f"源码所列{focus['source_files_verified']}文件、旧输入所列{focus['old_files_verified']}文件前后SHA快照一致；二进制与33,000向量ID/载荷/float32指纹未变。", '',
              '解释边界：',
              '1. 这是单轮顺序运行，依赖共享暖态；on/off差值是本轮观测，不构成稳定额外开销或严格因果分解。',
              '2. 各臂因闭环吞吐而消费不同长度的同一冻结输入前缀；分别保持50/50（奇数尾差至多1）和族别轮转，不能称相同已发请求全集。',
              '3. 本轮固定legacy；不能与此前staged结果直接拼接为同版本重复实验。V7已暴露正例只作回归，不是新独立留出。',
              '4. GT仅检查缓存HIT答案。原生Mock回源内容不是LLM数学正确性样本；主请求零错误/误复用不证明语义模型零错误。',
              '5. L3查询头是响应头x-semantic-query-ms口径；影子任务计时另见reuse_shadow快照，不把两者直接等同或相加。',
              '6. Equivalent/Different/Unknown均是受控脚本意见，不允许实际缓存放行；真实正确L3命中率仍以HIT/L3、成功完整响应及GT精确匹配为准。',
              '7. 成功HIT无样本时延时为UNKNOWN；没有把MISS查询耗时当成功HIT延时。Mock工作单位、缓存回放和真实模型token吞吐不可混同。',
              '8. 聚合拒绝与shadow计数无法逐请求归因；实际收件、发送、客户端意见与最终主请求必须区分。',
              '9. 本轮不证明真实LLM/PPU性能、任意问法泛化、正式B24验收或真实模型准确率。',
              '详细数值与检查见focus.json、summary.json、execution.json；原始AIPerf导出、Mock日志、Judge审计与关闭收据全部保留。']
    save('focus.json', focus)
    with (ROOT / 'REPORT.txt').open('x', encoding='utf-8') as stream:
        stream.write('\n'.join(lines) + '\n')
    print(json.dumps(dict(all_checks_pass=True, report=str(ROOT / 'REPORT.txt'),
          arms={n: dict(requests=arms[n]['total_requests'], repeats=arms[n]['repeat_requests'],
                       correct_l3_hits=arms[n]['correct_l3_hits'], actual_mock_requests=arms[n]['mock_actual_requests']) for n in names}), ensure_ascii=False))


if __name__ == '__main__':
    main()
