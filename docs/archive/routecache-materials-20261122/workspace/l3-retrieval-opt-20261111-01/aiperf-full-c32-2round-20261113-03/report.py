"""Report two C32 AIPerf pairs, keeping native and Mock TPOT definitions separate."""
from collections import Counter
import datetime as dt
import hashlib
import json
import math
from pathlib import Path

ROOT = Path(__file__).resolve().parent
PATHS = {'baseline_r1': 'r1/baseline', 'gateway_r1': 'r1/gateway',
         'gateway_r2': 'r2/gateway', 'baseline_r2': 'r2/baseline'}


def read(path):
    return json.loads(path.read_text(encoding='utf-8-sig'))


def finite(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)


def statistics(values):
    values = sorted(value for value in values if finite(value))
    if not values:
        return {'n': 0, 'avg': None, 'p50': None, 'p95': None, 'p99': None}
    result = {'n': len(values), 'avg': sum(values) / len(values)}
    for p in (50, 95, 99):
        index = (len(values) - 1) * p / 100
        low, high = math.floor(index), math.ceil(index)
        result['p' + str(p)] = values[low] + (values[high] - values[low]) * (index - low)
    return result


def improvement(before, after, larger=False):
    if not finite(before) or before == 0 or not finite(after):
        return None
    return ((after / before - 1) if larger else (1 - after / before)) * 100


def close_enough(a, b):
    return finite(a) and finite(b) and abs(a - b) <= 1e-6 * max(1, abs(a))


def arm(name):
    folder = ROOT / PATHS[name]
    analysis = read(folder / 'analysis.json')
    exported = read(folder / 'aiperf/profile_export_aiperf.json')
    audited = read(folder / 'requests-audited.json')
    native = []
    for line in (folder / 'aiperf/profile_export.jsonl').open(encoding='utf-8-sig'):
        if not line.strip():
            continue
        row = json.loads(line)
        if (row.get('metadata') or {}).get('benchmark_phase', 'profiling') == 'profiling':
            native.append(row)
    ttft_values = [(row.get('metrics', {}).get('time_to_first_token') or {}).get('value') for row in native]
    itl_values = [(row.get('metrics', {}).get('inter_token_latency') or {}).get('value') for row in native]
    ttft = statistics(ttft_values)
    itl = statistics(itl_values)
    official = exported['time_to_first_token']
    errors = sum(not row['success'] for row in audited)
    reused = [row for row in audited if row['cache_status'] in ('HIT', 'MERGED')]
    correct = [row for row in reused if row['success'] and row['cohort'] == 'REPEAT' and row['answer'] == row['gold_answer']]
    wrong = [row for row in reused if row['cohort'] != 'REPEAT' or row['answer'] != row['gold_answer']]
    successful = [row for row in audited if row['success']]
    origins = [row for row in successful if row['generated_origin']]
    origin_tpot = [row.get('mock_decode_wall_per_work_unit_ms') for row in origins]
    complete_origin_tpot = len(origin_tpot) == sum(finite(value) for value in origin_tpot)
    all_tpot = sum(origin_tpot) / len(successful) if complete_origin_tpot and successful else None
    checks = {
        'arm_analysis_pass': analysis['all_checks_pass'],
        'native_export_complete': exported.get('is_complete') is True,
        'native_count_equals_all_dispatched': len(native) == len(audited) == exported['request_count']['avg'],
        'all_dispatched_successful': errors == 0,
        'no_wrong_reuse': not wrong,
        'native_TTFT_full_sample': ttft['n'] == len(native),
        'native_ITL_full_sample': itl['n'] == len(native),
        'native_TTFT_percentiles_recomputed': all(close_enough(ttft[key], official[key]) for key in ('avg', 'p50', 'p95', 'p99')),
        'native_ITL_mean_recomputed': close_enough(itl['avg'], exported['inter_token_latency']['avg']),
        'every_visible_origin_has_work_unit_TPOT': complete_origin_tpot,
        'actual_application_concurrency_at_most32': analysis['http_concurrency']['peak'] <= 32,
    }
    measurement_integrity_pass = all(checks.values())
    closures = {str(path.relative_to(folder)): read(path) for path in [
        folder / 'aiperf-closed.json', folder / 'instance/closed.json',
        *[folder / f'mock-{number}-closed.json' for number in range(1, 5)]]}
    shutdown_events = []
    for line in (folder / 'instance/gateway.log').open(encoding='utf-8-sig'):
        if 'semantic_shutdown_failed' in line:
            event = json.loads(line[line.find('{'):])
            shutdown_events.append({key: value for key, value in event.items() if key in {
                'msg', 'drain_budget_ms', 'queued_tasks_at_request', 'active_work_at_request',
                'forced_cancel', 'worker_joined', 'error'}})
    checks['all_six_arm_processes_exit0_without_force'] = all(not row['forced'] and row['exit_code'] == 0 for row in closures.values())
    checks['semantic_shutdown_succeeded'] = not shutdown_events
    result = {
        'arm': name, 'folder': PATHS[name], 'requests': len(audited), 'errors': errors,
        'repeat': sum(row['cohort'] == 'REPEAT' for row in audited),
        'new': sum(row['cohort'] == 'NEW' for row in audited),
        'correct_cache_reuses': len(correct),
        'correct_L3_hits': sum(row['cache_status'] == 'HIT' and row['cache_layer'] == 'L3' for row in correct),
        'reuse_layers': dict(Counter(str(row['cache_status']) + '/' + str(row['cache_layer']) for row in reused)),
        'wrong_reuse': len(wrong), 'new_reuse': sum(row['cohort'] == 'NEW' for row in reused),
        'TTFT_ms': {key: official[key] for key in ('avg', 'p50', 'p95', 'p99')},
        'AIPerf_ITL_mean_ms': exported['inter_token_latency']['avg'],
        'all_request_Mock_TPOT_mean_ms_HIT_zero': all_tpot,
        'origin_only_Mock_TPOT_mean_ms': statistics(origin_tpot)['avg'],
        'origin_samples': len(origins), 'rps': exported['request_throughput']['avg'],
        'native_window_seconds': len(native) / exported['request_throughput']['avg'],
        'native_window_basis': 'N/native request_throughput; original observation window, independently checked against export end_time-start_time',
        'benchmark_duration_seconds_separate': exported['benchmark_duration']['avg'],
        'measurement_integrity_pass': measurement_integrity_pass,
        'process_closures': closures, 'shutdown_events': shutdown_events,
        'checks': checks, 'all_checks_pass': all(checks.values()),
    }
    return result, {'ttft': ttft_values, 'itl': itl_values, 'origin_tpot': origin_tpot}


def combine(names, arms, samples):
    selected = [arms[name] for name in names]
    count = sum(row['requests'] for row in selected)
    duration = sum(row['native_window_seconds'] for row in selected)
    origin_tpot = [value for name in names for value in samples[name]['origin_tpot']]
    return {
        'arms': names, 'requests': count, 'errors': sum(row['errors'] for row in selected),
        'repeat': sum(row['repeat'] for row in selected), 'new': sum(row['new'] for row in selected),
        'correct_cache_reuses': sum(row['correct_cache_reuses'] for row in selected),
        'correct_L3_hits': sum(row['correct_L3_hits'] for row in selected),
        'wrong_reuse': sum(row['wrong_reuse'] for row in selected),
        'new_reuse': sum(row['new_reuse'] for row in selected),
        'TTFT_ms': statistics(value for name in names for value in samples[name]['ttft']),
        'AIPerf_ITL_mean_ms': statistics(value for name in names for value in samples[name]['itl'])['avg'],
        'all_request_Mock_TPOT_mean_ms_HIT_zero': sum(origin_tpot) / count if all(finite(value) for value in origin_tpot) and count else None,
        'origin_only_Mock_TPOT_mean_ms': statistics(origin_tpot)['avg'],
        'origin_samples': len(origin_tpot), 'rps': count / duration if duration else None,
        'native_window_seconds': duration,
        'pooling': 'TTFT pooled per-request linear percentiles; TPOT pooled request means; RPS total completed / sum(N/native RPS). The native observation window differs from benchmark_duration.avg. Never average percentile values.',
    }


def comparison(before, after):
    rows = {}
    for p in ('p50', 'p95', 'p99'):
        b, g = before['TTFT_ms'][p], after['TTFT_ms'][p]
        rows['TTFT_' + p + '_ms'] = {'baseline': b, 'gateway': g, 'improvement_pct': improvement(b, g)}
    for key in ('AIPerf_ITL_mean_ms', 'all_request_Mock_TPOT_mean_ms_HIT_zero', 'origin_only_Mock_TPOT_mean_ms', 'rps'):
        b, g = before[key], after[key]
        rows[key] = {'baseline': b, 'gateway': g, 'improvement_pct': improvement(b, g, key == 'rps')}
    return rows


def fmt(value):
    return 'UNKNOWN' if not finite(value) else f'{value:.3f}'


def main():
    for name in ('REPORT.md', 'comparison.json'):
        if (ROOT / name).exists():
            backup = ROOT / 'before-report-review' / name
            assert backup.is_file() and hashlib.sha256(backup.read_bytes()).digest() == hashlib.sha256((ROOT / name).read_bytes()).digest(), 'retain the exact prior derived report before revising'
    execution = read(ROOT / 'execution.json')
    summary = read(ROOT / 'summary.json')
    arms, samples = {}, {}
    for name in PATHS:
        arms[name], samples[name] = arm(name)
    pooled = {role: combine([role + '_r1', role + '_r2'], arms, samples) for role in ('baseline', 'gateway')}
    comparisons = {f'round{r}': comparison(arms[f'baseline_r{r}'], arms[f'gateway_r{r}']) for r in (1, 2)}
    comparisons['pooled'] = comparison(pooled['baseline'], pooled['gateway'])
    measurement_integrity_pass = all(row['measurement_integrity_pass'] for row in arms.values())
    checks = {'runner_reported_execution_pass': execution.get('state') == 'PASS', 'runner_reported_summary_pass': summary['all_checks_pass'],
              'all_four_measurement_integrity_checks_pass': measurement_integrity_pass,
              'all_four_complete_arm_checks_pass': all(row['all_checks_pass'] for row in arms.values())}
    shutdown_failed = any(row['shutdown_events'] or not row['checks']['all_six_arm_processes_exit0_without_force'] for row in arms.values())
    result = {'at_utc': dt.datetime.now(dt.timezone.utc).isoformat(), 'all_checks_pass': all(checks.values()),
              'state': ('PASS' if all(checks.values()) else 'FAILED_MEASUREMENT_INTEGRITY' if not measurement_integrity_pass else 'MEASURED_WITH_SHUTDOWN_ERRORS' if shutdown_failed else 'FAILED_RUNTIME_CHECKS'),
              'measurement_integrity_pass': measurement_integrity_pass,
              'checks': checks, 'arms': arms, 'pooled': pooled, 'comparison': comparisons,
              'boundaries': ['C32/60s x4 locally authorized Mock comparison, not the C32/600s formal protocol.',
                  'Baseline is the same gateway binary with all caches disabled and round_robin routing, not a direct upstream.',
                  'Primary TTFT percentiles and ITL mean are AIPerf native values; native ITL includes cached-replay zero values.',
                  'Mock server TPOT is separately labelled per output work unit; full-request mean counts successful cache replay as zero.',
                  'No statistic establishes real model token generation speed or real semantic judge accuracy.',
                  'Every measured process must exit0 without OS force; any semantic-worker join/drain failure is reported separately from HTTP success. Two short rounds do not establish long-run sustainable throughput.',
                  'Each arm dispatches an original balanced workload prefix; closed-loop throughput produces different prefix lengths.',
                  'Gateway and Mock processes reset per arm, and writable vector stores reset per gateway round; embedding/reranker/judge processes are shared, so evolving dependency warm-state remains a limitation.',
                  'Two rounds are a repeatability check, not a statistical confidence interval.']}
    (ROOT / 'comparison.json').write_text(json.dumps(result, ensure_ascii=False, indent=2, allow_nan=False) + '\n', encoding='utf-8')
    health_text = '**测量完整性和完整运行健康检查均通过。**' if result['all_checks_pass'] else '**存在未通过检查，不能宣称全链路健康。** 详见comparison.json的checks、process_closures与shutdown_events。'
    lines = ['# AIPerf C32 full-gateway comparison — 2026-11-13', '', health_text, '',
        'Order: baseline R1 → gateway R1 → gateway R2 → baseline R2. Each arm dispatches for 60 seconds, concurrency 32, grace 120 seconds.',
        'Baseline: same binary, all caches disabled, round_robin. Gateway: frozen full-profile.json; fresh L1/L2 and separate writable G1/G2 vector-bank copies.',
        '原生主表：TTFT 为 AIPerf 原生分位，平均 TPOT/ITL 为原生 inter_token_latency（含缓存回放零值）；RPS 使用原生计量窗口。正的改善百分比表示更好，负值表示退化。', '']
    labels = {'TTFT_p50_ms': 'TTFT P50 (ms)', 'TTFT_p95_ms': 'TTFT P95 (ms)', 'TTFT_p99_ms': 'TTFT P99 (ms)',
              'AIPerf_ITL_mean_ms': '平均 TPOT/ITL，AIPerf (ms)', 'rps': 'RPS (requests/s)',
              'all_request_Mock_TPOT_mean_ms_HIT_zero': '全请求 Mock TPOT，回放计0 (ms/work unit)',
              'origin_only_Mock_TPOT_mean_ms': '仅可见回源 Mock TPOT (ms/work unit)'}
    for name in ('round1', 'round2', 'pooled'):
        lines += ['## ' + name, '', '| 指标 | 基线 | 网关 | 改善 |', '|---|---:|---:|---:|']
        for key in ('TTFT_p50_ms', 'TTFT_p95_ms', 'TTFT_p99_ms', 'AIPerf_ITL_mean_ms', 'rps',
                    'all_request_Mock_TPOT_mean_ms_HIT_zero', 'origin_only_Mock_TPOT_mean_ms'):
            row = comparisons[name][key]
            lines.append(f"| {labels[key]} | {fmt(row['baseline'])} | {fmt(row['gateway'])} | {fmt(row['improvement_pct'])}% |")
        lines.append('')
    lines += ['## 完整性与命中', '', '| 臂 | 派发 | HTTP错误 | 正确复用 | 正确L3 HIT | 错复用 | NEW复用 |', '|---|---:|---:|---:|---:|---:|---:|']
    for name in ('baseline_r1', 'gateway_r1', 'gateway_r2', 'baseline_r2'):
        row = arms[name]
        lines.append(f"| {name} | {row['requests']} | {row['errors']} | {row['correct_cache_reuses']} | {row['correct_L3_hits']} | {row['wrong_reuse']} | {row['new_reuse']} |")
    lines.append('')
    lines += ['HTTP/GT/原生指标完整性：' + ('PASS' if measurement_integrity_pass else 'FAIL') + '；完整运行健康检查：' + ('PASS' if result['all_checks_pass'] else 'FAIL（语义任务排空/退出异常）'), '',
              '缓存层分布、完整开关、投机请求及取消、各层写入/提升、判定服务计数、库身份和进程回收均保留在各臂原始报告与冻结协议中。',
              '两轮合并 TTFT 使用全部逐请求样本重算线性分位；RPS 为完成总数除以∑(该臂请求数/原生RPS)，与AIPerf observation窗口一致。benchmark_duration字段采用另一时间范围，不能代替RPS窗口。初版派生报告已原样保留在before-report-review；本次仅修正派生报告，未重发压、未修改任何原始指标。', '', '## 边界', '']
    lines += ['- ' + text for text in result['boundaries']]
    (ROOT / 'REPORT.md').write_text('\n'.join(lines) + '\n', encoding='utf-8')
    print(json.dumps({'state': result['state'], 'measurement_integrity_pass': measurement_integrity_pass, 'all_checks_pass': result['all_checks_pass'], 'comparison': comparisons['pooled']}, ensure_ascii=False))
    if not result['all_checks_pass']:
        raise SystemExit(1)


if __name__ == '__main__':
    main()
