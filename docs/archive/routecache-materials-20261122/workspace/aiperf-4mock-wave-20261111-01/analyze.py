"""Recompute the two exploratory arms from preserved AIPerf raw records."""
from collections import Counter
import datetime as dt
import hashlib
import json
import math
from pathlib import Path
import re
import statistics
import sys

OUT = Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else Path(__file__).resolve().parent
FACES = ('baseline', 'gateway')
QUANTILES = ('avg', 'p50', 'p95', 'p99', 'std')


def load(path):
    return json.loads(path.read_text(encoding='utf-8'))


def records(path):
    with path.open(encoding='utf-8') as handle:
        for line in handle:
            if line.strip():
                yield json.loads(line)


def stats(values):
    values = sorted(x for x in values if x is not None and math.isfinite(x))
    if not values:
        return {'count': 0, **{k: None for k in (*QUANTILES, 'min', 'max')}}
    return {'count': len(values), 'avg': statistics.mean(values),
            'std': statistics.pstdev(values), 'min': values[0], 'max': values[-1],
            **{f'p{q}': values[max(0, math.ceil(len(values) * q / 100) - 1)]
               for q in (50, 95, 99)}}


def body_packets(raw):
    for response in raw.get('responses', []):
        for packet in response.get('packets', []):
            value = packet.get('value')
            if value == '[DONE]':
                yield response.get('perf_ns'), '[DONE]'
            elif isinstance(value, str):
                try:
                    body = json.loads(value)
                except json.JSONDecodeError:
                    continue
                yield response.get('perf_ns'), body


def parse_raw(raw):
    meta = raw.get('metadata', {})
    start = raw.get('start_perf_ns')
    first = last = units = None
    node = None
    done = False
    finish = False
    events = 0
    for stamp, body in body_packets(raw):
        if body == '[DONE]':
            done = True
            continue
        match = re.search(r'chatcmpl-mock-(mock-[1-4])-', body.get('id', ''))
        if match:
            node = match.group(1)
        usage = body.get('usage')
        if isinstance(usage, dict) and usage.get('completion_tokens') is not None:
            units = usage['completion_tokens']
        for choice in body.get('choices') or []:
            if choice.get('finish_reason') is not None:
                finish = True
            content = (choice.get('delta') or {}).get('content')
            if isinstance(content, str) and content:
                if first is None:
                    first = stamp
                last = stamp
                events += 1
                if node is None:
                    match = re.search(r'\[mock:(mock-[1-4])\]', content)
                    if match:
                        node = match.group(1)
    ttft = (first - start) / 1e6 if first is not None and start is not None else None
    tpot = (last - first) / 1e6 / (units - 1) if events >= 2 and units and units > 1 else None
    return {'id': meta.get('x_request_id'), 'status': raw.get('status'),
            'start_wall_ns': meta.get('request_start_ns'), 'end_wall_ns': meta.get('request_end_ns'),
            'start_perf_ns': start, 'node': node, 'units': units, 'content_events': events,
            'content_ttft_ms': ttft, 'content_tpot_ms': tpot,
            'done': done, 'finish': finish, 'cancelled': bool(meta.get('was_cancelled')),
            'error': raw.get('error'), 'benchmark_phase': meta.get('benchmark_phase'),
            'success': raw.get('status') == 200 and done and finish and units is not None}


def delta(base, gateway):
    if base is None or gateway is None or base == 0:
        return None
    return (gateway - base) / base * 100


def nfmt(value):
    return 'N/A' if value is None else f'{value:,.3f}'


def dformat(value, higher=False):
    if value is None:
        return 'N/A'
    meaning = '基本持平' if abs(value) < .5 else ('改善' if (value > 0) == higher else '退化')
    return f'{value:+.2f}%（{meaning}）'


def analyze_face(face):
    folder = OUT / face
    artifact = folder / 'aiperf'
    export = load(artifact / 'profile_export_aiperf.json')
    receipt = load(folder / 'receipt.json')
    aggregated = artifact / 'profile_export_raw.jsonl'
    raw_sources = [aggregated] if aggregated.exists() and aggregated.stat().st_size else sorted(
        (artifact / 'raw_records').glob('raw_records_record_processor_*.jsonl'))
    if not raw_sources:
        raise RuntimeError(f'{face}: no nonempty aggregate or original raw shards')
    parsed = [parse_raw(raw) for source in raw_sources for raw in records(source)]
    native_rows = list(records(artifact / 'profile_export.jsonl'))
    native = {row.get('metadata', {}).get('x_request_id'): row for row in native_rows}
    success = [row for row in parsed if row['success']]
    mismatches = {'native_ttft_ms': [], 'native_itl_ms': []}
    itl_formula_differences = []
    for row in success:
        metrics = native.get(row['id'], {}).get('metrics', {})
        for key, native_key, rebuilt_key in [
            ('native_ttft_ms', 'time_to_first_token', 'content_ttft_ms'),
            ('native_itl_ms', 'inter_token_latency', 'content_tpot_ms'),
        ]:
            nv = (metrics.get(native_key) or {}).get('value')
            rebuilt = row[rebuilt_key]
            if isinstance(nv, (int, float)) and rebuilt is not None:
                mismatches[key].append(abs(nv - rebuilt))
        latency = (metrics.get('request_latency') or {}).get('value')
        ttft_native = (metrics.get('time_to_first_token') or {}).get('value')
        osl = (metrics.get('output_sequence_length') or {}).get('value')
        itl_native = (metrics.get('inter_token_latency') or {}).get('value')
        if all(isinstance(x, (int, float)) for x in (latency, ttft_native, osl, itl_native)) and osl > 1:
            itl_formula_differences.append(abs(itl_native - (latency - ttft_native) / (osl - 1)))
    first_start = min(row['start_wall_ns'] for row in parsed if row['start_wall_ns'])
    last_start = max(row['start_wall_ns'] for row in parsed if row['start_wall_ns'])
    last_end = max(row['end_wall_ns'] for row in parsed if row['end_wall_ns'])
    first_perf = min(row['start_perf_ns'] for row in parsed if row['start_perf_ns'])
    anchor_wall_offset = (dt.datetime.fromisoformat(receipt['first_load_observed_at']).timestamp()
                          - first_start / 1e9)
    anchor_monotonic = receipt['wave_anchor_monotonic_ns']
    final = receipt.get('final_status', [])
    initial = receipt.get('initial_status', [])
    observed_distribution = Counter(row['node'] or 'unknown' for row in success)
    expected_distribution = {}
    for index, status in enumerate(final):
        key = f'mock-{index + 1}'
        previous = initial[index] if index < len(initial) else {}
        expected_distribution[key] = status.get('completed', 0) - previous.get('completed', 0)
    stages = []
    for stage in receipt.get('waves', []):
        timings = [anchor_wall_offset + (change['monotonic_ns'] - anchor_monotonic) / 1e9
                   for change in stage['changes']]
        returned = [anchor_wall_offset + (change['returned_monotonic_ns'] - anchor_monotonic) / 1e9
                    for change in stage['changes']]
        actual_valid = []
        for change in stage['changes']:
            actual = change['actual']
            actual_valid.append(actual.get('base_latency_ms') == change['requested_base_ms']
                                and actual.get('tpot_ms') == change['requested_tpot_ms'])
        stages.append({'phase': stage['phase'], 'planned_s': stage['phase'] * 10,
                       'request_start_offsets_s': timings, 'response_offsets_s': returned,
                       'max_late_ms': (max(timings) - stage['phase'] * 10) * 1000,
                       'spread_ms': (max(timings) - min(timings)) * 1000,
                       'actual_config_matches': all(actual_valid)})
    buckets = []
    for index in range(14):
        left, right = index * 5, (index + 1) * 5
        admitted = [row for row in success if left <= (row['start_wall_ns'] - first_start) / 1e9 < right]
        completed = [row for row in success if left <= (row['end_wall_ns'] - first_start) / 1e9 < right]
        buckets.append({'window_s': [left, right], 'started_successful': len(admitted),
                        'completed': len(completed), 'completion_rps': len(completed) / 5,
                        'completed_output_units_per_s': sum(row['units'] for row in completed) / 5,
                        'start_cohort_content_ttft_ms': stats([row['content_ttft_ms'] for row in admitted]),
                        'start_cohort_content_tpot_ms': stats([row['content_tpot_ms'] for row in admitted]),
                        'start_cohort_latency_ms': stats([(row['end_wall_ns'] - row['start_wall_ns']) / 1e6 for row in admitted]),
                        'node_distribution': dict(Counter(row['node'] for row in admitted))})
    request_count = (export.get('request_count') or {}).get('avg')
    completed_count = (export.get('completed_request_count') or {}).get('avg')
    checks = {
        'export_complete': export.get('is_complete') is True,
        'raw_request_count_matches_export': len(parsed) == request_count,
        'native_completed_count_matches_success': completed_count == len(success),
        'native_record_count_matches_raw': len(native_rows) == len(parsed),
        'unique_request_ids': len({row['id'] for row in parsed}) == len(parsed),
        'all_successful_complete_64_units': len(success) == len(parsed) and all(row['units'] == 64 for row in success),
        'all_raw_records_profiling': all(row['benchmark_phase'] == 'profiling' for row in parsed),
        'backend_distribution_matches_raw': expected_distribution == dict(observed_distribution),
        'backend_no_final_inflight': len(final) == 4 and all(status.get('inflight') == 0 for status in final),
        'five_wave_updates': len(stages) == 5,
        'wave_updates_actual_config_matches': len(stages) == 5 and all(stage['actual_config_matches'] for stage in stages),
        'dispatch_window_at_least_59_seconds': (last_start - first_start) / 1e9 >= 59,
        'native_ttft_rebuild_matches': len(mismatches['native_ttft_ms']) == len(success)
                                      and max(mismatches['native_ttft_ms'], default=math.inf) < 1e-5,
        'native_itl_fallback_formula_matches': len(itl_formula_differences) == len(success)
                                              and max(itl_formula_differences, default=math.inf) < 1e-5,
    }
    console = (folder / 'console.log').read_text(encoding='utf-8', errors='replace')
    gateway_log = (folder / f'{face}.log').read_text(encoding='utf-8', errors='replace')
    relevant_metrics = ['request_throughput', 'output_token_throughput', 'request_latency',
                        'time_to_first_token', 'inter_token_latency', 'time_per_output_token',
                        'time_to_first_output_token', 'inter_chunk_latency', 'time_to_second_token',
                        'request_count', 'completed_request_count', 'request_error_count',
                        'request_error_rate', 'benchmark_duration', 'total_osl',
                        'output_sequence_length', 'request_cancellation_rate']
    return {'face': face, 'aiperf_version': export.get('aiperf_version'),
            'raw_sources': [str(path.relative_to(artifact)) for path in raw_sources],
            'native_raw_aggregate_bytes': aggregated.stat().st_size if aggregated.exists() else None,
            'raw_shard_fallback_used': raw_sources != [aggregated],
            'native': {key: export.get(key) for key in relevant_metrics},
            'raw': {'count': len(parsed), 'success': len(success), 'failed': len(parsed) - len(success),
                    'cancelled': sum(row['cancelled'] for row in parsed),
                    'http_status_counts': dict(Counter(str(row['status']) for row in parsed)),
                    'usage_units_distribution': dict(Counter(str(row['units']) for row in parsed)),
                    'content_event_count_distribution': dict(Counter(str(row['content_events']) for row in parsed)),
                    'total_output_units': sum(row['units'] for row in success),
                    'content_ttft_ms': stats([row['content_ttft_ms'] for row in success]),
                    'content_tpot_ms': stats([row['content_tpot_ms'] for row in success]),
                    'latency_ms': stats([(row['end_wall_ns'] - row['start_wall_ns']) / 1e6 for row in success]),
                    'native_rebuild_absolute_difference_ms': {key: stats(values) for key, values in mismatches.items()},
                    'native_itl_fallback_formula_absolute_difference_ms': stats(itl_formula_differences),
                    'dispatch_span_s': (last_start - first_start) / 1e9,
                    'first_start_to_last_end_s': (last_end - first_start) / 1e9,
                    'last_start_to_last_end_s': (last_end - last_start) / 1e9,
                    'node_distribution': dict(observed_distribution)},
            'backend_completed_deltas': expected_distribution, 'wave_updates': stages,
            'wave_alignment_basis': 'runner wall-clock anchor vs raw request wall-clock, plus runner-only monotonic deltas; no cross-runtime monotonic/perf subtraction',
            'time_bucket_width_s': 5, 'time_buckets': buckets, 'checks': checks, 'all_checks_pass': all(checks.values()),
            'process': {'aiperf_exit_code': receipt.get('aiperf_exit_code'),
                        'client_shutdown_forced_after_export': receipt.get('client_shutdown_forced_after_export', False),
                        'receipt_error': receipt.get('error'),
                        'has_executor_300s_warning': '300 seconds' in console or '300.0 seconds' in console,
                        'has_unicode_console_error': 'UnicodeEncodeError' in console,
                        'has_unicode_decode_error': 'UnicodeDecodeError' in console,
                        'optional_telemetry_heartbeat_warning_lines': [line.strip() for line in console.splitlines()
                            if ('gpu_telemetry' in line or 'server_metrics' in line)
                            and ('heartbeat' in line or 'dropped' in line)],
                        'metrics_scrape_failures': gateway_log.count('metrics_scrape_failed'),
                        'cleanup': receipt.get('cleanup')},
            'files_sha256': {str(path.relative_to(artifact)): hashlib.sha256(path.read_bytes()).hexdigest()
                             for path in [artifact / 'profile_export_aiperf.json', aggregated,
                                          artifact / 'profile_export.jsonl', *raw_sources] if path.exists()}}


def report(summary):
    baseline, gateway = (summary['faces'][face] for face in FACES)
    lines = ['# 四 Mock 波动场景 AIPerf 压测报告', '',
             '2026-11-11；基线轮询代理 → 动态路由网关，各一臂；128 并发、60 秒派发、30 秒排空宽限、4 workers、2 record processors。', '',
             '同一输入池、随机种子、4 个后端及 6 段快慢交换轨迹；每请求固定 64 个 Mock 输出工作单位。网关缓存、前缀亲和、Mock 前缀缓存关闭。每臂独立重启后端与代理，无请求预热。', '',
             '实机核查：Intel Core i7-14700HX（20 核/28 逻辑处理器），Windows 11 10.0.26200，物理内存 41,713,528 KiB；被测 gateway 版本 0.4.0-p5。二进制及输入/配置身份由 manifest 中 SHA256 绑定。', '',
             '本轮仅为一次 D→G 探索，包含冷启动和轨迹切换过渡；不声明统计显著性或真实模型性能，也不替代冻结的正式验收。', '',
             '## 完整性与时间', '',
             '| 面 | 原始请求/成功/失败/取消 | 派发跨度 s | 首发至末完成 s | 最后派发后排空 s | 完整性核对 | AIPerf 退出码 |',
             '|---|---:|---:|---:|---:|---|---:|']
    for data in (baseline, gateway):
        raw = data['raw']
        lines.append(f'| {data["face"]} | {raw["count"]}/{raw["success"]}/{raw["failed"]}/{raw["cancelled"]} | {nfmt(raw["dispatch_span_s"])} | {nfmt(raw["first_start_to_last_end_s"])} | {nfmt(raw["last_start_to_last_end_s"])} | {"PASS" if data["all_checks_pass"] else "FAIL/需核对"} | {data["process"]["aiperf_exit_code"]} |')
    lines += ['', '完整性核对覆盖：原始记录与官方计数一致、请求 ID 唯一、完整 SSE/DONE、全部输出为 64 单位、节点完成计数一致、后端无在途、五次波动切换且生效参数一致、派发跨度至少 59 秒。', '',
              'RPS 与输出吞吐照录 AIPerf 官方总窗口统计，窗口含在途完成；60 秒是设置的新增派发窗口。逐窗完成 RPS 另列，不混用分母。', '',
              '## 核心指标变化', '', '| 指标 | 基线 | 网关 | 网关相对基线 |', '|---|---:|---:|---|']
    for label, key, stat, higher in [
        ('请求吞吐 requests/s', 'request_throughput', 'avg', True),
        ('输出吞吐 Mock 工作单位/s', 'output_token_throughput', 'avg', True),
        ('TTFT 平均 ms', 'time_to_first_token', 'avg', False),
        ('TTFT P50 ms', 'time_to_first_token', 'p50', False),
        ('TTFT P95 ms', 'time_to_first_token', 'p95', False),
        ('TTFT P99 ms', 'time_to_first_token', 'p99', False),
        ('原生 ITL 平均 ms/工作单位', 'inter_token_latency', 'avg', False),
        ('原生 ITL P50 ms/工作单位', 'inter_token_latency', 'p50', False),
        ('原生 ITL P95 ms/工作单位', 'inter_token_latency', 'p95', False),
        ('原生 ITL P99 ms/工作单位', 'inter_token_latency', 'p99', False),
        ('总延迟平均 ms', 'request_latency', 'avg', False),
        ('总延迟 P50 ms', 'request_latency', 'p50', False),
        ('总延迟 P95 ms', 'request_latency', 'p95', False),
        ('总延迟 P99 ms', 'request_latency', 'p99', False),
    ]:
        bv = (baseline['native'].get(key) or {}).get(stat)
        gv = (gateway['native'].get(key) or {}).get(stat)
        lines.append(f'| {label} | {nfmt(bv)} | {nfmt(gv)} | {dformat(delta(bv, gv), higher)} |')
    lines += ['', '## 分布明细与口径核查', '',
              '官方字段 `inter_token_latency` 原名保留。本版导出没有单独的 `time_per_output_token`；独立接收窗口估算 TPOT 使用首末非空正文接收窗口 ÷ (`usage.completion_tokens`−1)。Role-only/空正文不计首字。本轮每条请求的 64 个工作单位合并为 8 个正文 SSE 事件，首正文已聚合多个工作单位；接收窗口与分母假设不能解释为真实后台逐 decode step 耗时。Mock 工作单位不是 tokenizer token。', '',
              '官方分位数照录 AIPerf；独立重建分位数采用最近秩（nearest-rank），标准差为总体标准差。', '',
              '| 面/指标 | 平均 | P50 | P95 | P99 | 标准差 |', '|---|---:|---:|---:|---:|---:|']
    for data in (baseline, gateway):
        for label, value in [('原生 TTFT ms', data['native']['time_to_first_token']),
                             ('原生 ITL ms/工作单位', data['native']['inter_token_latency']),
                             ('原生 E2E ms', data['native']['request_latency']),
                             ('重建正文 TTFT ms', data['raw']['content_ttft_ms']),
                             ('接收窗口估算 TPOT ms/工作单位', data['raw']['content_tpot_ms'])]:
            lines.append(f'| {data["face"]} / {label} | ' + ' | '.join(nfmt((value or {}).get(k)) for k in QUANTILES) + ' |')
    for data in (baseline, gateway):
        diffs = data['raw']['native_rebuild_absolute_difference_ms']
        lines += ['', f'{data["face"]}：原生 TTFT 与正文 TTFT 逐请求最大绝对差 {nfmt(diffs["native_ttft_ms"]["max"])} ms；原生 ITL 与接收窗口估算 TPOT 最大绝对差 {nfmt(diffs["native_itl_ms"]["max"])} ms。', '']
    lines += ['RPS 和总输出吞吐是全窗口标量；官方没有对应 P50/P95/P99/std，不能补造。时间变化见下一表。', '',
              '## 每 5 秒波动', '',
              '窗口相对该臂第一条请求开始；完成 RPS 按完成时间分桶；尾延迟按在该窗口开始的成功请求分组，包含其后排空完成。60–70 秒行为收尾区间。', '',
              '| 面 | 时间窗 s | 开始数 | 完成数 | 完成 RPS | 正文 TTFT P99 ms | 接收窗口估算 TPOT P99 ms/单位 | 总延迟 P99 ms |',
              '|---|---:|---:|---:|---:|---:|---:|---:|']
    for data in (baseline, gateway):
        for bucket in data['time_buckets']:
            left, right = bucket['window_s']
            lines.append(f'| {data["face"]} | {left}–{right} | {bucket["started_successful"]} | {bucket["completed"]} | {nfmt(bucket["completion_rps"])} | {nfmt(bucket["start_cohort_content_ttft_ms"]["p99"])} | {nfmt(bucket["start_cohort_content_tpot_ms"]["p99"])} | {nfmt(bucket["start_cohort_latency_ms"]["p99"])} |')
    lines += ['', '## 节点分布与轨迹对齐', '', '| 面 | mock-1 | mock-2 | mock-3 | mock-4 |', '|---|---:|---:|---:|---:|']
    for data in (baseline, gateway):
        total = data['raw']['success']
        cells = [f'{data["raw"]["node_distribution"].get(f"mock-{i}", 0)}（{data["raw"]["node_distribution"].get(f"mock-{i}", 0) / total * 100:.1f}%）' for i in range(1, 5)]
        lines.append(f'| {data["face"]} | ' + ' | '.join(cells) + ' |')
    lines += ['', '每个 10 秒阶段的四节点参数（base latency ms / configured TPOT ms）：', '']
    for index, phase in enumerate(summary['manifest']['waves_base_ms_tpot_ms']):
        lines.append(f'- {index * 10}–{(index + 1) * 10}s：' + '；'.join(f'mock-{i + 1}={pair[0]}/{pair[1]}' for i, pair in enumerate(phase)))
    lines += ['', '| 面 | 切换阶段 | 最晚发起相对计划偏差 ms | 四节点发起跨度 ms | 返回配置一致 |', '|---|---:|---:|---:|---|']
    for data in (baseline, gateway):
        for stage in data['wave_updates']:
            lines.append(f'| {data["face"]} | {stage["phase"]} | {nfmt(stage["max_late_ms"])} | {nfmt(stage["spread_ms"])} | {stage["actual_config_matches"]} |')
    lines += ['', '波动从首次观察到后端负载起锚定，轮询/HTTP 调用引入小量偏移；表中以 runner 的墙钟锚点对齐原始请求墙钟，再加 runner 内部单调时钟增量，避免跨运行时直接混减 monotonic 与 performance 时钟。相同 seed 不保证并发到达、排队或完成时序配对。', '',
              'Mock 在请求进入时读取 prefill 参数，在每个 decode step 读取 TPOT 参数；切换边界上已有在途请求可能混合新旧阶段曲线。这是本轮在线波动模型的实际行为，不能把每个请求整体硬归为单一快/慢服务曲线。', '',
              '## 工具收尾及证据', '']
    for data in (baseline, gateway):
        p = data['process']
        lines.append(f'- {data["face"]}：AIPerf exit={p["aiperf_exit_code"]}；完整导出后强制客户端收尾={p["client_shutdown_forced_after_export"]}；executor 300s 警告={p["has_executor_300s_warning"]}；指标抓取失败日志={p["metrics_scrape_failures"]}。')
        if data['raw_shard_fallback_used']:
            lines.append(f'  原生 `profile_export_raw.jsonl` 为 {data["native_raw_aggregate_bytes"]} 字节，原生聚合失败；分析直接以 UTF-8 读取 {len(data["raw_sources"])} 份保留的 raw_records 原始分片，联合核对唯一请求 ID、官方计数及后端完成数。没有覆盖空原生文件；分片路径与 SHA256 均在 summary.json。')
        if p['has_unicode_console_error']:
            lines.append('  控制台出现 UnicodeEncodeError：Windows GBK 输出无法编码字符，发生于计量和指标导出完成后的汇报/收尾；同时原始汇总曾遇 GBK 解码 UTF-8 的失败。原生工具收尾/聚合异常如实保留，测量数据完整性由原始分片另行核对。')
        if p['optional_telemetry_heartbeat_warning_lines']:
            lines.append(f'  可选 GPU/server-metrics 遥测出现 missed-heartbeat/dropped 告警（{len(p["optional_telemetry_heartbeat_warning_lines"])} 行）；不据此给出 GPU 利用率或 GPU 性能提升结论。请求原始记录、后端状态及本轮独立 telemetry.jsonl 另行核对。')
        failed = [key for key, value in data['checks'].items() if not value]
        if failed:
            lines.append('  核对未通过：' + '、'.join(failed))
    lines += ['', '进程异常退出/强制收尾与已完成计量分别披露；只有原始记录、输出、官方导出与后端计数联合一致才通过完整性核对。服务在测量完成后回收。', '',
              '目录 `aiperf-4mock-wave-20261111-01` 的首次尝试在约 10 秒切换时因 JSON POST 连接重置中止，其原始失败证据保留，不计入本报告。当前有效重跑目录为本报告所在目录；波动修改已改用查询参数空 body POST，并核对实际回值。', '',
              '证据：`manifest.json`、各臂 `receipt.json`、`telemetry.jsonl`、服务日志、`aiperf/profile_export_aiperf.json`、`profile_export.jsonl`、`profile_export_raw.jsonl`。SHA256 与完整结构化数值见 `summary.json`。', '',
              '下一轮可复制提示词（本段不自动授权新的发压）：', '',
              '> 先修复本机 AIPerf 的 UTF-8 原始聚合和控制台输出，保留本轮失败及有效证据；沿用冻结的 4 Mock、128 并发、固定 64 输出工作单位、波动轨迹、缓存和前缀关闭参数，在独立新目录准备每臂更长、多轮 ABBA 对照方案。实际发压前核对新时长和轮次授权。报告 RPS、输出吞吐、TTFT、接收窗口估算 TPOT/原生 ITL、总延迟均值/P50/P95/P99、波动和失败率，保留 P50 退化，不据 Mock 数据外推真实模型。', '']
    return '\n'.join(lines)


def main():
    summary = {'generated_at': dt.datetime.now().isoformat(), 'manifest': load(OUT / 'manifest.json'),
               'faces': {face: analyze_face(face) for face in FACES}}
    summary['all_checks_pass'] = all(value['all_checks_pass'] for value in summary['faces'].values())
    (OUT / 'summary.json').write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding='utf-8')
    (OUT / 'REPORT.md').write_text(report(summary), encoding='utf-8')
    print(json.dumps({'all_checks_pass': summary['all_checks_pass'],
                      **{face: {'checks': data['checks'], 'raw': {key: data['raw'][key] for key in ('count', 'success', 'failed', 'cancelled', 'dispatch_span_s')},
                                'rps': data['native']['request_throughput'],
                                'ttft': data['native']['time_to_first_token'],
                                'itl': data['native']['inter_token_latency'],
                                'latency': data['native']['request_latency']}
                         for face, data in summary['faces'].items()}}, ensure_ascii=False))


if __name__ == '__main__':
    main()
