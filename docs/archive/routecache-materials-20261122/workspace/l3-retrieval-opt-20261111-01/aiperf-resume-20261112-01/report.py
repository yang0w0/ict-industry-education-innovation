"""Summarize the closed comparison and verify all owned process receipts."""
from collections import Counter
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent


def read(path):
    return json.loads(path.read_text(encoding='utf-8-sig'))


def fmt(value):
    return 'UNKNOWN（无样本）' if value is None else f'{value:.3f}'


summary = read(ROOT / 'summary.json')
execution = read(ROOT / 'execution.json')
closures = {str(p.relative_to(ROOT)): read(p)
            for face in ('baseline', 'gateway') for p in (ROOT / face).rglob('*closed.json')}
assert len(closures) == 12, closures.keys()
assert all(item['forced'] is False for item in closures.values())
assert all(item['exit_code'] == 0 for item in closures.values()), closures
assert execution['state'] == 'PASS' and summary['all_checks_pass'] is True
assert execution['source_unchanged'] and execution['prior_files_unchanged'] and execution['bank_unchanged']
assert execution['cleanup_no_forced_dependencies'] and execution['sleep_inhibition_released']
focus = dict(all_checks_pass=True, process_closures=closures, arms={})
lines = [
    'RouteCache 4 Mock 中断续跑结果（2026-11-12）',
    '结论：完成当前源码下的基线/网关各60秒AIPerf短测，重点核对L3命中。',
    f"网关正确L3命中仍为{summary['arms']['gateway']['groups']['REPEAT']['correct_l3_hits']}/{summary['arms']['gateway']['groups']['REPEAT']['dispatched']}；L3命中问题尚未解决。",
    '64并发；4 Mock两快两慢；NEW/REPEAT交替50/50；每条回源128个Mock输出工作单位。',
    '基线：同一当前源码二进制，缓存关闭、round_robin；网关：原V7路由及只读L3参数。',
    '正例来自已公开的独立V7数据；没有筛选命中样本、重新调参或改库。',
    '复核器组件仍未接入L3。本轮不验证新复核器的真实语义准确率或收益。',
    '两臂按闭环吞吐消费不同长度的同一冻结输入前缀；每臂分别核对50/50。',
    '',
]
for face, title in (('baseline', '基线'), ('gateway', '网关')):
    arm = summary['arms'][face]
    groups = arm['groups']
    all_rows = groups['ALL']
    repeat = groups['REPEAT']
    before = read(ROOT / face / 'cache-before.json').get('semantic_l3', {})
    after = read(ROOT / face / 'cache-after.json').get('semantic_l3', {})
    def delta(key):
        current, previous = after.get(key), before.get(key)
        if isinstance(current, dict):
            return {k: (v if key == 'stage' and '_p95_' in k else v - (previous or {}).get(k, 0)) for k, v in current.items()
                    if isinstance(v, (int, float)) and not isinstance(v, bool)}
        return current - previous if isinstance(current, (int, float)) and isinstance(previous, (int, float)) else None
    counters = {k: delta(k) for k in ('lookups', 'hits', 'failures', 'timeouts', 'rejections', 'skips', 'stage')}
    records = read(ROOT / face / 'requests-audited.json')
    families = {}
    # Family identity comes from the frozen labels, not inferred from text.
    with (ROOT / 'labels.jsonl').open(encoding='utf-8') as stream:
        labels = {row['session_id']: row for row in map(json.loads, stream)}
    family_counts = Counter(labels[row['session_id']]['family'] for row in records if row['cohort'] == 'REPEAT')
    for family, count in family_counts.items():
        families[family] = dict(dispatched=count, correct_hits=sum(row['correct_l3_hit'] for row in records
                             if row['cohort'] == 'REPEAT' and labels[row['session_id']]['family'] == family))
    focus['arms'][face] = dict(total=all_rows['dispatched'], repeat=repeat['dispatched'],
         correct_l3_hits=repeat['correct_l3_hits'], positive_correct_l3_hit_rate=arm['positive_correct_l3_hit_rate'],
         all_request_correct_l3_hit_rate=all_rows['correct_l3_hits'] / all_rows['dispatched'],
         errors=all_rows['errors'], wrong_reuse=all_rows['wrong_reuse'], counters=counters, families=families,
         successful_l3_hit_ms=groups['L3_correct_positive']['l3_ms'], repeat_l3_ms=repeat['l3_ms'])
    rate = arm['positive_correct_l3_hit_rate'] * 100
    lines.extend([
        title + '：',
        f"  请求{all_rows['dispatched']}，REPEAT {repeat['dispatched']}，NEW {groups['NEW']['dispatched']}。",
        f"  正例正确L3命中率：{repeat['correct_l3_hits']}/{repeat['dispatched']} = {rate:.3f}%；整体正确L3命中 {all_rows['correct_l3_hits']}/{all_rows['dispatched']}。",
        f"  错误{all_rows['errors']}；误复用{all_rows['wrong_reuse']}；应用请求/输出区间峰值并发{arm['http_concurrency']['peak']}。",
        f"  吞吐 {fmt(arm['native']['request_throughput']['avg'])} 请求/秒。",
    ])
    for metric, title_metric in (('content_ttft_ms', '首正文TTFT'), ('native_ttft_ms', 'AIPerf TTFT'), ('e2e_ms', 'E2E')):
        m = all_rows[metric]
        lines.append(f"  {title_metric} avg/P50/P95/P99：" + ' / '.join(fmt(m[k]) for k in ('avg', 'p50', 'p95', 'p99')) + ' ms。')
    lines.append('  REPEAT L3查询 avg/P50/P95/P99：' + ' / '.join(fmt(repeat['l3_ms'][k]) for k in ('avg', 'p50', 'p95', 'p99')) + ' ms。')
    lines.append('  成功L3 HIT延时：' + ('UNKNOWN（无成功命中样本）' if groups['L3_correct_positive']['l3_ms']['n'] == 0 else str(groups['L3_correct_positive']['l3_ms'])))
    lines.append('  L3计数增量（stage的*_p95_*为结束快照）：' + json.dumps(counters, ensure_ascii=False))
    lines.append('')
lines.extend([
    '性能变化（网关相对基线）：',
    '  吞吐变化 ' + fmt(summary['comparison']['request_throughput']['change_percent']) + '%。',
    '  首正文TTFT均值降低 ' + fmt(summary['comparison']['content_ttft_ms']['avg']['reduction_percent']) + '%。',
    '  首正文TTFT P50降低 ' + fmt(summary['comparison']['content_ttft_ms']['p50']['reduction_percent']) + '%（负数表示退化）；P95降低 ' + fmt(summary['comparison']['content_ttft_ms']['p95']['reduction_percent']) + '%。',
    '  E2E均值降低 ' + fmt(summary['comparison']['e2e_ms']['avg']['reduction_percent']) + '%。',
    '  E2E P50降低 ' + fmt(summary['comparison']['e2e_ms']['p50']['reduction_percent']) + '%（负数表示退化）；P95降低 ' + fmt(summary['comparison']['e2e_ms']['p95']['reduction_percent']) + '%。',
    '  本轮全部为MISS，整体网关收益不能归因为L3命中或复核器。',
    '',
    '核验：两臂原始请求、响应、Mock completion、并发区间及缓存计数检查均通过；只读零写入、无L1/L2提升。',
    '源码所列790文件前后SHA一致；所列8个旧封存输入/入口文件SHA一致；33,000条向量的ID/载荷/float32指纹前后一致。',
    '两臂AIPerf/网关/8个Mock共12份关闭收据均退出0、无强杀；3个依赖均回收、无强杀；临时睡眠抑制已释放。',
    '边界：聚合拒绝计数不能逐请求归因；本轮NEW是独立整数任务，不是完整安全反例集。',
    '这是一轮Mock短测；不证明真实LLM/PPU性能、任意问法泛化、零误命中保证或正式B24验收通过。',
    '单轮顺序运行不能确定性能变化的长期稳定性；未重复运行或给出置信区间。',
    '缓存回放、Mock输出工作单位和真实生成token不同，混合token吞吐不能作为模型加速证据。',
    '原始证据：summary.json、各臂analysis.json/requests-audited.json、AIPerf raw导出、telemetry与Mock日志。',
    '后续实施提示词见NEXT-STEP.txt；该提示词不构成本轮继续修改生产代码的授权。',
])
with (ROOT / 'l3-focus.json').open('x', encoding='utf-8') as stream:
    json.dump(focus, stream, ensure_ascii=False, indent=2)
with (ROOT / 'REPORT.txt').open('x', encoding='utf-8') as stream:
    stream.write('\n'.join(lines) + '\n')
print(json.dumps(dict(all_checks_pass=True, arms=focus['arms']), ensure_ascii=False))
