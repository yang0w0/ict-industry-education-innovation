import collections
import datetime
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent
summary = json.loads((ROOT / 'artifacts/profile_export_aiperf.json').read_text(encoding='utf-8'))
context = json.loads((ROOT / 'execution-context.json').read_text(encoding='utf-8'))
records = [json.loads(line) for line in (ROOT / 'artifacts/profile_export.jsonl').read_text(encoding='utf-8').splitlines() if line.strip()]
raw = [json.loads(line) for line in (ROOT / 'artifacts/profile_export_raw.jsonl').read_text(encoding='utf-8').splitlines() if line.strip()]
identities = [r['metadata']['x_request_id'] for r in records]
raw_ids = [r['metadata']['x_request_id'] for r in raw]
statuses = collections.Counter(str(r['status']) for r in raw)
events = []
for record in records:
    m = record['metadata']
    events.extend(((m['request_start_ns'], 1), (m['request_end_ns'], -1)))
events.sort(key=lambda event: (event[0], event[1]))
running = peak = 0
for _, delta in events:
    running += delta
    peak = max(peak, running)
assert len(set(identities)) == len(records) == len(raw) == 3799
assert set(identities) == set(raw_ids)
assert dict(statuses) == {'200': 3799}
assert running == 0 and peak == 200
assert summary['is_complete'] and not summary['was_cancelled'] and not summary['error_summary']
assert context['aiperf_exit_code'] == 0 and context['own_mock_stopped']
assert int(summary['request_count']['avg']) == len(records)
assert int(summary['completed_request_count']['avg']) == len(records)
credits = [r['metadata']['credit_issued_ns'] for r in records]
throughput_duration = (datetime.datetime.fromisoformat(summary['end_time']) - datetime.datetime.fromisoformat(summary['start_time'])).total_seconds()
result = {
    'schema': 'aiperf_mock_short_test_result_v1', 'tool': 'NVIDIA AIPerf 0.13.0',
    'target': 'direct project Mock', 'model_label': 'DeepSeek33BV3',
    'mock_build_commit': context['mock_build_commit'],
    'configured_concurrency': 200, 'reconstructed_http_peak': peak,
    'server_sampled_peak': context['sampled_max_running'],
    'configured_issuance_seconds': 60, 'credit_span_seconds': (max(credits)-min(credits))/1e9,
    'aiperf_duration_including_drain_seconds': summary['benchmark_duration']['avg'],
    'throughput_wall_seconds_including_drain': throughput_duration,
    'percentile_method': 'AIPerf linear interpolation; not the old frozen nearest-rank method',
    'successful_requests': len(records), 'raw_http_statuses': dict(statuses),
    'failed_requests': 0, 'cancelled_requests': sum(bool(r['metadata'].get('was_cancelled')) for r in records),
    'unfinished_requests': running, 'aiperf_error_summary': summary['error_summary'],
    'ttft_ms_mean': summary['time_to_first_token']['avg'],
    'ttft_ms_p99': summary['time_to_first_token']['p99'],
    'mock_derived_interval_ms_per_work_unit_mean': summary['inter_token_latency']['avg'],
    'mock_derived_interval_ms_per_work_unit_p99': summary['inter_token_latency']['p99'],
    'request_throughput_per_second_including_drain': summary['request_throughput']['avg'],
    'output_work_units_per_second_including_drain': summary['output_token_throughput']['avg'],
    'request_latency_ms_p99': summary['request_latency']['p99'],
    'real_model_tpot_ms_per_token': None,
    'notes': [
        'Model is a label for synthetic Go Mock, not a loaded DeepSeek model.',
        'Mock defaults preserved: capacity 200, queue threshold 16, base 120ms, decode base 8ms, output 20-80 work units.',
        'AIPerf native field inter_token_latency is relabeled ms/work_unit because server usage is simulated.',
        'Mock batches up to eight work units per SSE content chunk; client-derived interval is not native per-decode-step time.',
        'No warmup; 60-second issuance, then bounded drain. AIPerf throughput includes drain.',
        'AIPerf percentiles retained as reported; no claim of original frozen-protocol qualification or D/O improvement.',
        'Custom short-text random pool; not the original formal 50% REPEAT + 50% NEW workload.',
    ],
}
(ROOT / 'result.json').write_text(json.dumps(result, ensure_ascii=False, indent=2)+'\n', encoding='utf-8')
report = f'''# AIPerf Mock 短测结果

直连项目独立 Mock，模型标签 `DeepSeek33BV3`。未加载真实模型。

| 指标 | 结果 |
|---|---:|
| 配置并发 / HTTP 实际峰值 | 200 / {peak} |
| 发压窗口 | 60 秒 |
| 含排空时长 / 吞吐统计墙钟 | {result['aiperf_duration_including_drain_seconds']:.3f} / {throughput_duration:.3f} 秒 |
| 成功 / 失败 / 未完成 | {len(records)} / 0 / 0 |
| TTFT 平均 / P99 | {result['ttft_ms_mean']:.3f} / {result['ttft_ms_p99']:.3f} ms |
| AIPerf 推导生成间隔平均 / P99 | {result['mock_derived_interval_ms_per_work_unit_mean']:.3f} / {result['mock_derived_interval_ms_per_work_unit_p99']:.3f} ms/工作单位 |
| 成功吞吐 | {result['request_throughput_per_second_including_drain']:.3f} 请求/秒 |
| 输出吞吐 | {result['output_work_units_per_second_including_drain']:.3f} 工作单位/秒 |
| 请求总时延 P99 | {result['request_latency_ms_p99']:.3f} ms |

吞吐沿用 AIPerf 导出值，分母为 summary.end_time-start_time={throughput_duration:.6f} 秒（含排空），与工具 benchmark_duration 字段有约15ms边界差。P99采用AIPerf线性插值，不冒称旧协议最近秩。Mock 每个 SSE 正文块最多包含八个工作单位，推导生成间隔不等于原生每步解码等待，更不能当作真实模型 TPOT。

保留完整原始请求/响应、逐请求指标、工具日志、环境依赖及 Mock 采样；未调整原冻结协议、未恢复原正式压测，也未运行 D/O 对照。自有 Mock 已停止。

完整参数见 `execution-context.json`，机器可读结果见 `result.json`，工具原始报告见 `artifacts/profile_export_aiperf.json`。
'''
(ROOT / 'REPORT.md').write_text(report, encoding='utf-8')
paths = [ROOT/'execution-context.json', ROOT/'inputs.jsonl', ROOT/'result.json', ROOT/'REPORT.md', ROOT/'mock-final.prom', ROOT/'mock-metrics.jsonl', ROOT/'aiperf.stdout.log', ROOT/'aiperf.stderr.log', ROOT/'python-packages.json', ROOT/'run_once.py', ROOT/'summarize.py', ROOT/'cleanup-verification.json']
paths += [p for p in (ROOT/'artifacts').rglob('*') if p.is_file()]
rows = []
for path in sorted(paths):
    h = hashlib.sha256()
    with path.open('rb') as f:
        for block in iter(lambda: f.read(1024*1024), b''):
            h.update(block)
    rows.append(f'{h.hexdigest()}  {path.relative_to(ROOT).as_posix()}')
(ROOT/'SHA256SUMS').write_text('\n'.join(rows)+'\n', encoding='utf-8')
print(json.dumps(result, ensure_ascii=True))
