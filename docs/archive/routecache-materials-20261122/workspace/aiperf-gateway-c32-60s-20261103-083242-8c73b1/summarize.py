"""Summarize one completed AIPerf export without changing the running service."""
import collections
import datetime
import hashlib
import json
import math
from pathlib import Path

ROOT = Path(__file__).resolve().parent


def read_json(path, issues):
    try:
        return json.loads(path.read_text(encoding='utf-8-sig'))
    except (OSError, ValueError) as exc:
        issues.append(f'{path.relative_to(ROOT)}: {exc}')
        return {}


def read_jsonl(path, issues):
    rows = []
    try:
        with path.open(encoding='utf-8-sig') as source:
            for line_number, line in enumerate(source, 1):
                if not line.strip():
                    continue
                try:
                    rows.append(json.loads(line))
                except ValueError as exc:
                    issues.append(f'{path.relative_to(ROOT)}:{line_number}: {exc}')
    except OSError as exc:
        issues.append(f'{path.relative_to(ROOT)}: {exc}')
    return rows


def number(value):
    return value if isinstance(value, (int, float)) and math.isfinite(value) else None


def analyze_intervals(intervals, limit):
    changes = collections.defaultdict(list)
    for request_id, start, end in intervals:
        changes[start].append((1, request_id))
        changes[end].append((-1, request_id))
    active, spans = set(), []
    previous = None
    peak = 0
    for timestamp in sorted(changes):
        if previous is not None and timestamp > previous and len(active) > limit:
            spans.append({'start_ns': previous, 'end_ns': timestamp,
                          'duration_ns': timestamp - previous, 'overlap': len(active),
                          'request_ids': sorted(active)})
        for delta, request_id in sorted(changes[timestamp]):
            if delta < 0:
                active.discard(request_id)
            else:
                active.add(request_id)
        peak = max(peak, len(active))
        previous = timestamp
    return {'interval_count': len(intervals), 'peak': peak, 'limit': limit,
            'above_limit_segment_count': len(spans),
            'above_limit_total_ns': sum(span['duration_ns'] for span in spans),
            'above_limit_longest_ns': max((span['duration_ns'] for span in spans), default=0),
            'above_limit_segments': spans}


def main():
    issues = []
    summary = read_json(ROOT / 'artifacts/profile_export_aiperf.json', issues)
    context = read_json(ROOT / 'execution-context.json', issues)
    records = read_jsonl(ROOT / 'artifacts/profile_export.jsonl', issues)
    raw = read_jsonl(ROOT / 'artifacts/profile_export_raw.jsonl', issues)
    cache_initial_path, cache_final_path = ROOT / 'cache-initial.json', ROOT / 'cache-final.json'
    cache_initial = read_json(cache_initial_path, issues) if cache_initial_path.exists() else {}
    cache_final = read_json(cache_final_path, issues) if cache_final_path.exists() else {}
    counter_paths = [(name,) for name in (
        'lookups', 'hits', 'misses', 'bypassed', 'stores', 'store_errors', 'singleflight_merged',
        'l1_admissions', 'l1_rejected', 'l1_invalidations', 'stale_store_rejected')]
    for section in ('layer_hits', 'outcomes'):
        counter_paths.extend((section, name) for name in cache_initial.get(section, {}))
    for section in ('l1', 'l2'):
        counter_paths.extend((section, name) for name in ('Hits', 'Misses', 'Evictions', 'Expired', 'Errors'))
    cache_deltas = {}
    for keys in counter_paths:
        before, after = cache_initial, cache_final
        for key in keys:
            before = before.get(key) if isinstance(before, dict) else None
            after = after.get(key) if isinstance(after, dict) else None
        if number(before) is not None and number(after) is not None:
            cache_deltas['.'.join(keys)] = after - before

    def metric(name, statistic='avg'):
        return number(summary.get(name, {}).get(statistic))

    def identifier(row):
        return row.get('metadata', {}).get('x_request_id')

    record_ids = [identifier(row) for row in records if identifier(row)]
    raw_ids = [identifier(row) for row in raw if identifier(row)]
    raw_statuses = collections.Counter()
    raw_outcomes = collections.Counter()
    errors = collections.Counter()
    cache_statuses = collections.Counter()
    cache_layers = collections.Counter()
    cache_pairs = collections.Counter()
    header_rows = cache_header_rows = missing_done = 0
    unique_prompts = set()
    for row in raw:
        status = row.get('status')
        raw_statuses[str(status) if status is not None else 'missing'] += 1
        cancelled = bool(row.get('metadata', {}).get('was_cancelled'))
        error = row.get('error')
        if cancelled:
            raw_outcomes['cancelled'] += 1
        elif error or (isinstance(status, int) and not 200 <= status < 300):
            raw_outcomes['failed'] += 1
        elif isinstance(status, int) and 200 <= status < 300:
            raw_outcomes['http_success'] += 1
        else:
            raw_outcomes['unclassified'] += 1
        if error:
            errors[json.dumps(error, ensure_ascii=False, sort_keys=True)] += 1
        headers = {str(k).lower(): str(v) for k, v in (row.get('response_headers') or {}).items()}
        header_rows += bool(headers)
        status_header, layer_header = headers.get('x-cache-status'), headers.get('x-cache-layer')
        cache_header_rows += bool(status_header or layer_header)
        cache_statuses[status_header or 'not_exported'] += 1
        cache_layers[layer_header or 'not_exported'] += 1
        cache_pairs[f'{status_header or "not_exported"}/{layer_header or "not_exported"}'] += 1
        payload = row.get('payload') or {}
        prompt_payload = payload.get('messages', payload.get('prompt'))
        if prompt_payload is not None:
            unique_prompts.add(json.dumps(prompt_payload, ensure_ascii=False, sort_keys=True))
        if payload.get('stream') and not any(packet.get('value') == '[DONE]'
                for response in row.get('responses', []) for packet in response.get('packets', [])):
            missing_done += 1

    # Use both exports so failed requests absent from the metric file still count.
    metadata_by_id = {}
    for row in records + raw:
        request_id = identifier(row)
        if request_id:
            old = metadata_by_id.setdefault(request_id, {})
            old.update({k: v for k, v in row.get('metadata', {}).items() if v is not None})
    events, credits = [], []
    invalid_intervals = missing_end = 0
    for metadata in metadata_by_id.values():
        start, end = number(metadata.get('request_start_ns')), number(metadata.get('request_end_ns'))
        credit = number(metadata.get('credit_issued_ns'))
        if credit is not None:
            credits.append(credit)
        if start is None or start <= 0 or end is None or end <= start:
            invalid_intervals += 1
            missing_end += end is None or end <= 0
            continue
        events.extend(((start, 1), (end, -1)))
    running = peak = 0
    for _, delta in sorted(events, key=lambda event: (event[0], event[1])):
        running += delta
        peak = max(peak, running)

    limit = context.get('configured_concurrency', 32)
    wall_intervals, perf_intervals = [], []
    for row in raw:
        metadata = row.get('metadata', {})
        request_id = identifier(row)
        start, end = number(metadata.get('request_start_ns')), number(metadata.get('request_end_ns'))
        if request_id and start is not None and end is not None and end > start:
            wall_intervals.append((request_id, start, end))
        perf_start = number(row.get('start_perf_ns'))
        response_times = [number(response.get('perf_ns')) for response in row.get('responses', [])]
        response_times = [timestamp for timestamp in response_times if timestamp is not None]
        if request_id and perf_start is not None and response_times and max(response_times) > perf_start:
            perf_intervals.append((request_id, perf_start, max(response_times)))
    overlap = {
        'schema': 'aiperf_exported_interval_overlap_v1',
        'wall_clock_exported_metadata_intervals': analyze_intervals(wall_intervals, limit),
        'raw_monotonic_response_intervals': analyze_intervals(perf_intervals, limit),
        'source_findings': [
            'Metric metadata request_start_ns is RequestRecord.controller_timestamp_ns; local non-Kubernetes mode retains raw time.time_ns timestamp.',
            'request_end_ns is reconstructed from that per-request wall anchor plus last_response_perf_ns minus start_perf_ns.',
            'Worker returns credit in the request task finally block after processing the request.',
            'Installed RequestRecord.timestamp_ns documentation explicitly says DO NOT USE FOR LATENCY CALCULATIONS.',
        ],
        'source_locations': ['aiperf/common/models/record_models.py:1084',
                             'aiperf/records/record_processor_service.py:445',
                             'aiperf/workers/worker.py:1474'],
        'interpretation': 'These are overlaps of exported client timing intervals, not observed simultaneous sockets or server-side requests. Wall-anchor mapping and monotonic intervals can differ; root cause is not proven. Preserve the original failed wall-interval bound check.',
    }
    (ROOT / 'overlap-verification.json').write_text(json.dumps(overlap, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    verification_path = ROOT / 'verification.json'
    verification = read_json(verification_path, issues) if verification_path.exists() else {}

    duration = None
    try:
        duration = (datetime.datetime.fromisoformat(summary['end_time']) -
                    datetime.datetime.fromisoformat(summary['start_time'])).total_seconds()
        if duration <= 0:
            issues.append('Nonpositive throughput wall duration')
            duration = None
    except (KeyError, TypeError, ValueError) as exc:
        issues.append(f'Throughput wall duration unavailable: {exc}')
    reported_count = metric('request_count')
    unique_raw = len(set(raw_ids))
    unaccounted = max(0, reported_count - unique_raw) if reported_count is not None else None
    result = {
        'schema': 'aiperf_gateway_mock_short_test_result_v1',
        'tool': 'NVIDIA AIPerf ' + str(summary.get('aiperf_version', 'unknown')),
        'target': 'existing Docker review gateway with synthetic Go Mock backends; L1/L2, L3 disabled',
        'model': context.get('model'), 'target_url': context.get('target_url'),
        'configured_concurrency': context.get('configured_concurrency'),
        'configured_issuance_seconds': context.get('configured_issuance_seconds'),
        'request_count_cap': context.get('request_count_cap'),
        'input_pool_entries': context.get('input_pool_entries'),
        'generated_conversation_count': context.get('generated_conversation_count'),
        'dataset_policy': context.get('dataset_policy'),
        'aiperf_exit_code': context.get('aiperf_exit_code'), 'runner_failure': context.get('failure'),
        'gateway_ready_after_run': context.get('gateway_ready_after_run'),
        'owned_children_still_alive': context.get('owned_children_still_alive'),
        'gpu_telemetry': 'Optional GPU telemetry skipped: synthetic Go Mock backend, no GPU model loaded.',
        'aiperf_is_complete': summary.get('is_complete'),
        'aiperf_was_cancelled': summary.get('was_cancelled'),
        'aiperf_error_summary': summary.get('error_summary'),
        'aiperf_request_count': reported_count,
        'aiperf_completed_request_count': metric('completed_request_count'),
        'aiperf_request_error_rate_percent': metric('request_error_rate'),
        'raw_record_count': len(raw), 'metric_record_count': len(records),
        'raw_unique_request_ids': unique_raw,
        'raw_missing_request_ids': len(raw) - len(raw_ids),
        'metric_missing_request_ids': len(records) - len(record_ids),
        'raw_duplicate_request_ids': len(raw_ids) - unique_raw,
        'metric_duplicate_request_ids': len(record_ids) - len(set(record_ids)),
        'raw_without_metric_records': len(set(raw_ids) - set(record_ids)),
        'metric_without_raw_records': len(set(record_ids) - set(raw_ids)),
        'raw_http_statuses': dict(raw_statuses),
        'raw_outcomes': {name: raw_outcomes[name] for name in ('http_success', 'failed', 'cancelled', 'unclassified')},
        'raw_errors': [{'error': json.loads(error), 'count': count} for error, count in errors.items()],
        'metric_cancelled_records': sum(bool(row.get('metadata', {}).get('was_cancelled')) for row in records),
        'raw_stream_records_without_done': missing_done,
        'unaccounted_reported_requests': unaccounted,
        'reported_minus_unique_raw_requests': reported_count - unique_raw if reported_count is not None else None,
        'reconstructed_http_peak_known_complete_intervals': peak if events else None,
        'peak_field_caveat': 'Legacy field name: this is exported timing-interval overlap, not measured simultaneous HTTP sockets.',
        'exported_interval_overlap_peak': peak if events else None,
        'exported_interval_concurrency_bound_passed': bool(events) and peak <= limit,
        'monotonic_raw_interval_overlap_peak': overlap['raw_monotonic_response_intervals']['peak'],
        'exported_interval_above_limit_total_ns': overlap['wall_clock_exported_metadata_intervals']['above_limit_total_ns'],
        'independent_verification': verification,
        'reconstructed_interval_count': len(events) // 2,
        'invalid_or_missing_request_intervals': invalid_intervals,
        'request_metadata_without_end_timestamp': missing_end,
        'interval_caveat': 'Peak uses recorded start/end intervals; missing intervals make it a lower bound, not proof of full HTTP concurrency.',
        'credit_span_seconds': (max(credits) - min(credits)) / 1e9 if credits else None,
        'aiperf_duration_including_drain_seconds': metric('benchmark_duration'),
        'throughput_wall_seconds_including_drain': duration,
        'request_throughput_per_second_including_drain': metric('request_throughput'),
        'observed_http_successes_per_second_including_drain': raw_outcomes['http_success'] / duration if duration else None,
        'output_work_units_per_second_including_drain': metric('output_token_throughput'),
        'ttft_ms_mean': metric('time_to_first_token'), 'ttft_ms_p99': metric('time_to_first_token', 'p99'),
        'ttft_sample_count': metric('time_to_first_token', 'count'),
        'request_latency_ms_p99': metric('request_latency', 'p99'),
        'mock_derived_interval_ms_per_work_unit_mean': metric('inter_token_latency'),
        'mock_derived_interval_ms_per_work_unit_p99': metric('inter_token_latency', 'p99'),
        'real_model_tpot_ms_per_token': None,
        'raw_records_with_response_headers': header_rows,
        'raw_records_with_cache_headers': cache_header_rows,
        'cache_status_counts': dict(cache_statuses), 'cache_layer_counts': dict(cache_layers),
        'cache_status_layer_counts': dict(cache_pairs),
        'cache_snapshot_initial_present': bool(cache_initial),
        'cache_snapshot_final_present': bool(cache_final),
        'cache_counter_deltas': cache_deltas,
        'cache_counters_decreased': [name for name, delta in cache_deltas.items() if delta < 0],
        'cache_snapshot_l3_enabled_initial': cache_initial.get('semantic_l3', {}).get('enabled'),
        'cache_snapshot_l3_enabled_final': cache_final.get('semantic_l3', {}).get('enabled'),
        'cache_counter_delta_caveat': 'Aggregate observation between snapshots, potentially including other clients; not per-request cache proof.',
        'observed_unique_raw_prompt_payloads': len(unique_prompts),
        'percentile_method': 'AIPerf exported linear interpolation; not historical nearest rank',
        'evidence_issues': issues,
        'runtime_evidence': 'runtime.json',
        'limitations': [
            'Existing services and cache contents were not restarted or cleared; other clients may affect this run.',
            'Random pool reuse determines the observed cache mix; no formal REPEAT/NEW ratio or D/O comparison.',
            'Synthetic Mock work units and SSE batching do not establish real model token throughput or TPOT.',
            'Missing exported cache headers are unknown; never inferred from latency.',
            'AIPerf duration or request-count cap may end issuance; configured 60 seconds is not proof of observed duration.',
        ],
    }
    accounting_ok = (not issues and not result['raw_duplicate_request_ids'] and
                     not result['metric_duplicate_request_ids'] and not result['metric_missing_request_ids'] and
                     not result['raw_missing_request_ids'] and not result['metric_without_raw_records'] and
                     not result['raw_without_metric_records'] and
                     unaccounted == 0 and result['reported_minus_unique_raw_requests'] == 0)
    result['export_accounting_consistent'] = accounting_ok
    result['all_observed_requests_successful'] = bool(raw) and raw_outcomes['http_success'] == len(raw)
    result['run_completed_without_reported_errors'] = (
        accounting_ok and result['all_observed_requests_successful'] and
        context.get('aiperf_exit_code') == 0 and not context.get('failure') and
        summary.get('is_complete') is True and not summary.get('was_cancelled') and
        not summary.get('error_summary') and not missing_done and not invalid_intervals and
        not result['metric_cancelled_records'] and context.get('gateway_ready_after_run') is True and
        context.get('owned_children_still_alive') == [])
    result['all_validation_passed'] = (result['run_completed_without_reported_errors'] and
                                       result['exported_interval_concurrency_bound_passed'] and
                                       verification.get('all_passed') is True)
    (ROOT / 'result.json').write_text(json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')

    def fmt(value):
        return f'{value:.3f}' if number(value) is not None else '未取得'

    report = f'''# AIPerf 网关 Mock 短测结果

通过现有 Docker 评审网关 `{context.get('target_url', '未取得')}` 调用模型标签 `{context.get('model', '未取得')}`。后端为 Go Mock；L1/L2 演示，L3 关闭。镜像与容器证据见 `runtime.json`。

| 指标 | 结果 |
|---|---:|
| 配置并发 / 导出时间区间重叠峰值 | {context.get('configured_concurrency')} / {result['exported_interval_overlap_peak']} |
| 配置发压窗口 / 请求数上限 | {context.get('configured_issuance_seconds')} 秒 / {context.get('request_count_cap')} |
| 实际 credit 首尾跨度 | {fmt(result['credit_span_seconds'])} 秒 |
| 含排空时长 / 吞吐统计墙钟 | {fmt(result['aiperf_duration_including_drain_seconds'])} / {fmt(duration)} 秒 |
| 原始记录 HTTP 成功 / 失败 / 取消 / 未分类 | {raw_outcomes['http_success']} / {raw_outcomes['failed']} / {raw_outcomes['cancelled']} / {raw_outcomes['unclassified']} |
| 工具报告请求 / 原始唯一请求 / 未对账 | {reported_count} / {unique_raw} / {unaccounted} |
| TTFT 平均 / P99 | {fmt(result['ttft_ms_mean'])} / {fmt(result['ttft_ms_p99'])} ms |
| 请求总时延 P99 | {fmt(result['request_latency_ms_p99'])} ms |
| AIPerf 请求吞吐（含排空） | {fmt(result['request_throughput_per_second_including_drain'])} 请求/秒 |
| 原始 HTTP 成功数 / 统计墙钟 | {fmt(result['observed_http_successes_per_second_including_drain'])} 请求/秒 |
| 输出吞吐（Mock 工作单位） | {fmt(result['output_work_units_per_second_including_drain'])} 工作单位/秒 |
| AIPerf 退出码 / 完成 / 取消 | {context.get('aiperf_exit_code')} / {summary.get('is_complete')} / {summary.get('was_cancelled')} |

HTTP 状态：`{dict(raw_statuses)}`。工具错误汇总：`{summary.get('error_summary')}`。运行器错误：`{context.get('failure')}`。导出对账一致：`{accounting_ok}`；工具完成且无请求错误：`{result['run_completed_without_reported_errors']}`；全部验证通过：`{result['all_validation_passed']}`。

并发上界检查未通过：`verification.json` 保留 `concurrency_bounded=false`、`all_passed=false`。导出墙钟时间区间重叠峰值 {peak} 超过配置 {limit}；超出区间 {overlap['wall_clock_exported_metadata_intervals']['above_limit_segment_count']} 段，总计 {overlap['wall_clock_exported_metadata_intervals']['above_limit_total_ns'] / 1e6:.6f} ms，最长 {overlap['wall_clock_exported_metadata_intervals']['above_limit_longest_ns'] / 1e6:.6f} ms。同一原始导出的 monotonic/perf_counter 起止区间峰值为 {overlap['raw_monotonic_response_intervals']['peak']}。这里衡量的是客户端导出时间区间重叠，不能声称实测同时存在 {peak} 个 HTTP socket。源码显示结束墙钟时间由每请求墙钟锚点加 monotonic 时间差构造；差异原因未证实，不能据此撤销原失败检查。明细见 `overlap-verification.json`。

缓存响应头覆盖 {cache_header_rows}/{len(raw)}；X-Cache-Status：`{dict(cache_statuses)}`；X-Cache-Layer：`{dict(cache_layers)}`。未导出的头记为未知，不能据时延推断命中层。原始观察到的提示词载荷种类数 {len(unique_prompts)}；输入池配置 {context.get('input_pool_entries')} 条，实际随机复用比例以原始请求为准。

缓存前后快照累计计数差：`{cache_deltas}`。这是快照区间的网关整体观测，可能包含其他客户端请求，不能替代逐请求命中证明；发现计数减少的字段：`{result['cache_counters_decreased']}`。L3 enabled 前后值：`{result['cache_snapshot_l3_enabled_initial']}` / `{result['cache_snapshot_l3_enabled_final']}`。

吞吐分母为工具 `end_time-start_time`（含排空）；配置窗口可能被请求数上限提前结束，应结合 credit 跨度与完整配置阅读。P99 沿用 AIPerf 线性插值。缺失或无效时序区间 {invalid_intervals} 条；缺结束时间戳 {missing_end} 条；SSE 流无导出 `[DONE]` {missing_done} 条。完整区间重建峰值在记录不全时仅为下界，缺失时间戳不直接等于服务端仍在处理。

本轮未重启服务、未清空缓存；既有缓存和其他调用可能影响结果。这里只报告实测缓存混合负载，不符合正式 REPEAT/NEW 比例认证，不包含 D/O 对照或 50/30 性能目标结论。Mock usage 为模拟工作单位，SSE 分块与客户端推导生成间隔均不能作为真实模型 TPOT。

运行后网关就绪：`{context.get('gateway_ready_after_run')}`；仍存活的本轮子进程：`{context.get('owned_children_still_alive')}`。可选 GPU 遥测跳过，本轮后端没有加载 GPU 模型。

证据问题：`{issues}`。完整明细见 `result.json`、`execution-context.json`、`artifacts/profile_export_aiperf.json` 与两个逐请求 JSONL。`SHA256SUMS` 覆盖本轮根目录文件与 artifacts，排除环境缓存。

工具口径参考：[AIPerf 0.13.0 时间窗口压测](https://docs.nvidia.com/aiperf/v0.13.0/tutorials/load-patterns-scheduling/time-based-benchmarking)、[命令行参数](https://docs.nvidia.com/aiperf/v0.13.0/reference/command-line-options)。
'''
    (ROOT / 'REPORT.md').write_text(report, encoding='utf-8')
    # Only this run's root files and AIPerf exports, never external venv/cache trees.
    paths = [path for path in ROOT.iterdir() if path.is_file() and path.name != 'SHA256SUMS']
    artifact_dir = ROOT / 'artifacts'
    if artifact_dir.exists():
        paths.extend(path for path in artifact_dir.rglob('*') if path.is_file())
    checksums = []
    for path in sorted(paths):
        digest = hashlib.sha256()
        with path.open('rb') as source:
            for block in iter(lambda: source.read(1024 * 1024), b''):
                digest.update(block)
        checksums.append(f'{digest.hexdigest()}  {path.relative_to(ROOT).as_posix()}')
    (ROOT / 'SHA256SUMS').write_text('\n'.join(checksums) + '\n', encoding='utf-8')
    print(json.dumps({'result': 'result.json', 'report': 'REPORT.md',
                      'completed_without_reported_errors': result['run_completed_without_reported_errors'],
                      'evidence_issues': issues}, ensure_ascii=True))


if __name__ == '__main__':
    main()
