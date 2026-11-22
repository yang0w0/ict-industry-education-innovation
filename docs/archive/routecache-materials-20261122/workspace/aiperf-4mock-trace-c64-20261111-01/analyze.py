"""Read-only reconstruction of the trace-length-driven C64 experiment."""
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
PCTS = ('avg', 'p50', 'p95', 'p99', 'std')


def read(path):
    return json.loads(path.read_text(encoding='utf-8'))


def rows(path):
    with path.open(encoding='utf-8') as handle:
        for line in handle:
            if line.strip():
                yield json.loads(line)


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def stats(values):
    values = sorted(v for v in values if isinstance(v, (int, float)) and math.isfinite(v))
    if not values:
        return {'count': 0, **{k: None for k in (*PCTS, 'min', 'max')}}
    return {'count': len(values), 'avg': statistics.mean(values), 'std': statistics.pstdev(values),
            'min': values[0], 'max': values[-1],
            **{f'p{p}': values[max(0, math.ceil(len(values) * p / 100) - 1)] for p in (50, 95, 99)}}


def metric(row, key):
    return (row.get('metrics', {}).get(key) or {}).get('value')


def parse(raw, native, mapping):
    meta = raw.get('metadata', {})
    first = last = usage = None
    events = 0
    node = None
    done = finish = False
    for response in raw.get('responses', []):
        for packet in response.get('packets', []):
            value = packet.get('value')
            if value == '[DONE]':
                done = True
                continue
            if not isinstance(value, str):
                continue
            try:
                body = json.loads(value)
            except json.JSONDecodeError:
                continue
            if not isinstance(body, dict):
                continue
            match = re.search(r'chatcmpl-mock-(mock-[1-4])-', body.get('id', ''))
            if match:
                node = match.group(1)
            if isinstance(body.get('usage'), dict):
                usage = body['usage']
            for choice in body.get('choices') or []:
                finish |= choice.get('finish_reason') is not None
                content = (choice.get('delta') or {}).get('content')
                if isinstance(content, str) and content:
                    first = response['perf_ns'] if first is None else first
                    last = response['perf_ns']
                    events += 1
    usage = usage or {}
    units = usage.get('completion_tokens')
    request_id = meta.get('x_request_id')
    native_row = native.get(request_id, {})
    sid = meta.get('conversation_id')
    trace = mapping.get(sid)
    payload = raw.get('payload') or {}
    messages = payload.get('messages') or []
    text = ''.join(m.get('content', '') for m in messages if m.get('role') == 'user' and isinstance(m.get('content'), str))
    content_ttft = (first - raw['start_perf_ns']) / 1e6 if first is not None else None
    content_tpot = (last - first) / 1e6 / (units - 1) if events >= 2 and units and units > 1 else None
    return {'request_id': request_id, 'session_id': sid,
            'sequence': trace['sequence'] if trace else None,
            'source_index': trace['source_index'] if trace else None,
            'trace_input_tokens': trace['source_input_tokens'] if trace else None,
            'expected_input_units': trace['mock_input_units'] if trace else None,
            'expected_output_units': trace['output_units'] if trace else None,
            'text_hash_matches_trace': bool(trace) and hashlib.sha256(text.encode()).hexdigest() == trace['text_sha256'],
            'status': raw.get('status'), 'done': done, 'finish': finish,
            'cancelled': bool(meta.get('was_cancelled')), 'benchmark_phase': meta.get('benchmark_phase'),
            'success': raw.get('status') == 200 and done and finish and units is not None,
            'start_ns': meta.get('request_start_ns'), 'end_ns': meta.get('request_end_ns'),
            'credit_ns': meta.get('credit_issued_ns'), 'profiling_index': meta.get('profiling_index'),
            'node': node, 'output_units': units, 'input_units': usage.get('prompt_tokens'),
            'payload_max_tokens': payload.get('max_tokens'), 'content_events': events,
            'content_ttft_ms': content_ttft, 'content_tpot_ms': content_tpot,
            'native_ttft_ms': metric(native_row, 'time_to_first_token'),
            'native_itl_ms': metric(native_row, 'inter_token_latency'),
            'native_e2e_ms': metric(native_row, 'request_latency'),
            'native_osl': metric(native_row, 'output_sequence_length')}


def cohort(data):
    good = [r for r in data if r['success']]
    return {'count': len(data), 'successful': len(good),
            'input_units': stats([r['input_units'] for r in good]),
            'output_units': stats([r['output_units'] for r in good]),
            'ttft_ms': stats([r['native_ttft_ms'] for r in good]),
            'itl_ms': stats([r['native_itl_ms'] for r in good]),
            'receive_window_tpot_ms': stats([r['content_tpot_ms'] for r in good]),
            'receive_window_tpot_unavailable': sum(r['content_tpot_ms'] is None for r in good),
            'e2e_ms': stats([r['native_e2e_ms'] for r in good])}


def client_concurrency(data, duration=60):
    first = min(r['start_ns'] for r in data)
    right = first + duration * 1e9
    event_map = Counter()
    for row in data:
        event_map[row['start_ns']] += 1
        event_map[row['end_ns']] -= 1
    active = maximum = 0
    previous = first
    area = at_limit = 0
    for stamp, change in sorted(event_map.items()):
        a, b = max(previous, first), min(stamp, right)
        if b > a:
            area += active * (b - a)
            at_limit += (b - a) if active == 64 else 0
        active += change
        maximum = max(maximum, active)
        previous = stamp
    return {'basis': 'raw client request_start_ns <= t < request_end_ns; aggregate across all workers',
            'max': maximum, 'time_weighted_mean_first_60s': area / (duration * 1e9),
            'fraction_first_60s_at_64': at_limit / (duration * 1e9),
            'all_interval_end_after_start': all(r['end_ns'] >= r['start_ns'] for r in data),
            'terminal_active': active}


def mock_stages(folder, data):
    events = []
    for path in sorted(folder.glob('mock-*.log')):
        for line in path.read_text(encoding='utf-8', errors='replace').splitlines():
            offset = line.find('{"event":"mock_request_stages"')
            if offset >= 0:
                events.append(json.loads(line[offset:]))
    good = [e for e in events if e.get('status') == 'completed']
    normalize = lambda value: (value or '').replace('-', '')
    request_ids = {normalize(r['request_id']) for r in data}
    matched = sum(normalize(e.get('request_id')) in request_ids for e in good)
    total_units = sum(e['output_work_units'] for e in good)
    return {'count': len(events), 'completed': len(good),
            'status_counts': dict(Counter(e.get('status') for e in events)),
            'node_distribution': dict(Counter(e.get('backend_id') for e in good)),
            'total_output_work_units': total_units,
            'request_id_matches_client': matched,
            'decode_ms_per_work_unit': stats([e['decode_wall_ms'] / e['output_work_units'] for e in good if e.get('output_work_units', 0) > 0]),
            'weighted_decode_ms_per_work_unit': sum(e['decode_wall_ms'] for e in good) / total_units if total_units else None,
            'decode_wall_ms': stats([e.get('decode_wall_ms') for e in good]),
            'queue_wall_ms': stats([e.get('queue_wall_ms') for e in good]),
            'prefill_wall_ms': stats([e.get('prefill_wall_ms') for e in good])}


def analyze_face(face, mapping, thresholds):
    folder = OUT / face
    artifact = folder / 'aiperf'
    export = read(artifact / 'profile_export_aiperf.json')
    receipt = read(folder / 'receipt.json')
    aggregate = artifact / 'profile_export_raw.jsonl'
    sources = [aggregate] if aggregate.exists() and aggregate.stat().st_size else sorted((artifact / 'raw_records').glob('raw_records_record_processor_*.jsonl'))
    native_rows = list(rows(artifact / 'profile_export.jsonl'))
    native = {r.get('metadata', {}).get('x_request_id'): r for r in native_rows}
    data = [parse(raw, native, mapping) for source in sources for raw in rows(source)]
    good = [r for r in data if r['success']]
    first, last_start, last_end = min(r['start_ns'] for r in data), max(r['start_ns'] for r in data), max(r['end_ns'] for r in data)
    sequence = [r['sequence'] for r in data]
    by_credit = sorted(data, key=lambda r: (r['credit_ns'], r['profiling_index']))
    final, initial = receipt.get('final_status', []), receipt.get('initial_status', [])
    node_counts = dict(Counter(r['node'] for r in good))
    backend_counts = {f'mock-{i+1}': state.get('completed', 0) - initial[i].get('completed', 0) for i, state in enumerate(final)}
    curves = ['base_latency_ms', 'tpot_ms', 'queue_threshold', 'queue_slope_ms', 'max_queue_delay_ms', 'max_inflight', 'tokens_range', 'tpot_batch_profile', 'tpot_batch_threshold', 'tpot_batch_slope', 'tpot_max_multiple', 'kv_tokens_per_req', 'kv_pool_tokens']
    telemetry = list(rows(folder / 'telemetry.jsonl'))
    sampled = [sum(n.get('inflight', 0) for n in sample.get('nodes', [])) for sample in telemetry]
    ttft_diffs = [abs(r['native_ttft_ms'] - r['content_ttft_ms']) for r in good if r['native_ttft_ms'] is not None and r['content_ttft_ms'] is not None]
    itl_formula_diffs = [abs(r['native_itl_ms'] - (r['native_e2e_ms'] - r['native_ttft_ms']) / (r['native_osl'] - 1))
                         for r in good if all(isinstance(r[k], (int, float)) for k in ('native_itl_ms', 'native_e2e_ms', 'native_ttft_ms', 'native_osl')) and r['native_osl'] > 1]
    observed_concurrency = client_concurrency(data)
    stage_summary = mock_stages(folder, data)
    checks = {
        'export_complete': export.get('is_complete') is True,
        'raw_request_count_matches_export': len(data) == (export.get('request_count') or {}).get('avg'),
        'native_completed_matches_success': len(good) == (export.get('completed_request_count') or {}).get('avg'),
        'native_record_count_matches_raw': len(native_rows) == len(data),
        'unique_request_ids': len({r['request_id'] for r in data}) == len(data),
        'unique_trace_sessions_no_repeat': len(set(sequence)) == len(data),
        'all_sessions_mapped': all(r['sequence'] is not None for r in data),
        'dispatched_set_is_contiguous_trace_prefix': set(sequence) == set(range(len(data))),
        'all_output_usage_matches_payload_max_tokens': all(r['output_units'] == r['payload_max_tokens'] for r in good),
        'all_output_usage_matches_trace': all(r['output_units'] == r['expected_output_units'] for r in good),
        'all_input_usage_matches_mapping': all(r['input_units'] == r['expected_input_units'] for r in good),
        'all_payload_text_hash_matches_trace': all(r['text_hash_matches_trace'] for r in data),
        'all_raw_profiling': all(r['benchmark_phase'] == 'profiling' for r in data),
        'backend_completed_counts_match': backend_counts == node_counts,
        'backend_no_final_inflight': len(final) == 4 and all(s.get('inflight') == 0 for s in final),
        'no_runtime_parameter_changes': receipt.get('runtime_parameter_changes') == [],
        'mock_curves_unchanged': len(final) == 4 and all(all(before.get(k) == after.get(k) for k in curves) for before, after in zip(initial, final)),
        'total_client_concurrency_at_most_64': observed_concurrency['max'] <= 64 and observed_concurrency['terminal_active'] == 0,
        'client_intervals_valid': observed_concurrency['all_interval_end_after_start'],
        'native_ttft_matches_content': len(ttft_diffs) == len(good) and max(ttft_diffs, default=math.inf) < 1e-5,
        'native_itl_fallback_formula_matches': bool(itl_formula_diffs) and max(itl_formula_diffs) < 1e-5,
        'mock_log_completed_count_matches': stage_summary['completed'] == len(good),
        'mock_log_output_unit_sum_matches': stage_summary['total_output_work_units'] == sum(r['output_units'] for r in good),
    }
    grouped = {}
    p50, p95 = thresholds['p50'], thresholds['p95']
    for name, selected in [('short_le_trace_p50', [r for r in good if r['expected_output_units'] <= p50]),
                           ('medium_trace_p50_to_p95', [r for r in good if p50 < r['expected_output_units'] <= p95]),
                           ('long_gt_trace_p95', [r for r in good if r['expected_output_units'] > p95])]:
        grouped[name] = cohort(selected)
    buckets = []
    for index in range(max(1, math.ceil((last_end - first) / 1e9 / 5))):
        left, right = index * 5, (index + 1) * 5
        started = [r for r in good if left <= (r['start_ns'] - first) / 1e9 < right]
        completed = [r for r in good if left <= (r['end_ns'] - first) / 1e9 < right]
        buckets.append({'window_s': [left, right], 'started_successful': len(started), 'completed': len(completed),
                        'completion_rps': len(completed) / 5,
                        'completion_output_units_per_s': sum(r['output_units'] for r in completed) / 5,
                        'start_cohort': cohort(started)})
    console = (folder / 'console.log').read_text(encoding='utf-8', errors='replace')
    service_log = (folder / f'{face}.log').read_text(encoding='utf-8', errors='replace')
    summary = {'face': face, 'aiperf_version': export.get('aiperf_version'),
               'native': {key: export.get(key) for key in ('request_throughput', 'output_token_throughput', 'time_to_first_token', 'inter_token_latency', 'request_latency', 'request_count', 'completed_request_count', 'request_error_rate', 'benchmark_duration', 'output_sequence_length', 'input_sequence_length')},
               'checks': checks, 'all_checks_pass': all(checks.values()),
               'counts': {'raw': len(data), 'success': len(good), 'failed_or_incomplete': len(data)-len(good), 'cancelled': sum(r['cancelled'] for r in data),
                          'status': dict(Counter(str(r['status']) for r in data))},
               'timing': {'dispatch_span_s': (last_start-first)/1e9, 'first_start_to_last_end_s': (last_end-first)/1e9, 'drain_after_last_start_s': (last_end-last_start)/1e9},
               'sequence': {'min': min(sequence), 'max': max(sequence), 'duplicates': len(sequence)-len(set(sequence)),
                            'credit_order_exactly_trace_order': [r['sequence'] for r in by_credit] == list(range(len(data))),
                            'source_prefix_sha256': hashlib.sha256(json.dumps(sorted(sequence)).encode()).hexdigest()},
               'all_requests': cohort(data), 'groups': grouped, 'time_buckets_5s': buckets,
               'client_concurrency': observed_concurrency, 'sampled_backend_total_inflight': stats(sampled),
               'node_distribution': node_counts, 'backend_completed_deltas': backend_counts,
               'input_mapping': {'expected': stats([r['expected_input_units'] for r in good]), 'actual_usage': stats([r['input_units'] for r in good]),
                                  'source_input': stats([r['trace_input_tokens'] for r in good]), 'source_2_clamped_to_3_observed': sum(r['trace_input_tokens'] == 2 for r in good)},
               'output_usage': stats([r['output_units'] for r in good]), 'content_event_count': dict(Counter(str(r['content_events']) for r in good)),
               'native_content_ttft_abs_difference_ms': stats(ttft_diffs), 'native_itl_formula_abs_difference_ms': stats(itl_formula_diffs),
               'mock_backend_diagnostics': stage_summary,
               'process': {'aiperf_exit_code': receipt.get('aiperf_exit_code'), 'client_shutdown_forced_after_export': receipt.get('client_shutdown_forced_after_export', False),
                           'receipt_error': receipt.get('error'), 'unicode_error': 'UnicodeEncodeError' in console or 'UnicodeDecodeError' in console,
                           'optional_telemetry_warnings': [line.strip() for line in console.splitlines() if ('gpu_telemetry' in line or 'server_metrics' in line) and ('heartbeat' in line or 'dropped' in line)],
                           'gateway_scrape_failure_log_count': service_log.count('metrics_scrape_failed')},
               'raw_source_files': [str(p.relative_to(artifact)) for p in sources],
               'raw_aggregate_bytes': aggregate.stat().st_size if aggregate.exists() else None,
               'file_sha256': {str(p.relative_to(folder)): sha(p) for p in [artifact/'profile_export_aiperf.json', artifact/'profile_export.jsonl', *sources]}}
    return summary, data


def fmt(value):
    return 'N/A' if value is None else f'{value:,.3f}'


def change(b, g, higher=False):
    if b is None or g is None or b == 0:
        return 'N/A'
    p = (g-b)/b*100
    label = '基本持平' if abs(p) < 1 else ('改善' if (p > 0) == higher else '退化')
    return f'{p:+.2f}%（{label}）'


def report(result):
    b, g = (result['faces'][face] for face in FACES)
    ds = result['dataset_manifest']
    lines = ['# 真实长度轨迹驱动的四 Mock / C64 压测', '',
             '2026-11-11；基线轮询代理 → 动态路由网关，各一次；**全局总并发 64**，每臂 60 秒新增派发、120 秒排空宽限/单请求超时，4 workers、2 record processors，无请求预热。', '',
             '四后端同规格：base=120ms、configured TPOT=8ms、queue threshold=16/slope=40ms/cap=1500ms、max-inflight=200、legacy batching。全程不改速、不注入故障，关闭网关缓存、前缀亲和和 Mock 前缀缓存。config.yaml 的旧快慢节点名/注释是历史标签；实际参数以 manifest 和各节点 initial/final status 为准。', '',
             '## 负载来源与真实性边界', '',
             f'输入/输出长度来自 [Azure 公开会话轨迹]({ds["source_url"]})，共 {ds["rows"]:,} 行，来源说明：[Azure LLM Inference Trace]({ds["source_documentation"]})。归属：{ds["attribution"]}；许可声明：{ds["license"]}。', '',
             f'源文件 SHA256：`{ds["source_sha256"]}`。固定 seed={ds["shuffle_seed"]} 打乱整表，逐条保留 ContextTokens/GeneratedTokens 联合长度，以 sequential single_turn 无放回派发，未使用生产 TIMESTAMP 重放到达过程。', '',
             '这是**真实长度分布驱动、未以 GPU 校准的 Mock 实验**。提示词为合成 ASCII；字符数 N=max(1,2×max(3,P)−6)，只匹配现有 Mock 估计器，不证明真实 tokenizer 长度。原始 P=2 的 6 行映射到 3；每请求输出上限直接来自 GeneratedTokens（7–1000），逐条核对实际 usage。', '',
             '闭环到达由 64 个并发槽位驱动，系统越快可派发越多请求；两面长度组成可能不同，因此另列共同派发前缀对比。Mock KV 每在途固定占 512 单位，未按实际 ContextTokens 占用；legacy batch 效应依据全体 inflight（含排队）而非真实引擎 decode batch。无 GPU 利用率/真实模型性能结论。', '',
             '| 全轨迹长度 | 最小 | 平均 | P50 | P95 | P99 | 最大 |', '|---|---:|---:|---:|---:|---:|---:|']
    for label, stat in result['full_trace_length_stats'].items():
        lines.append(f'| {label} | '+ ' | '.join(fmt(stat[k]) for k in ('min','avg','p50','p95','p99','max'))+' |')
    lines += ['', '## 数据完整性、并发和时间', '',
              '| 面 | 发出/成功/失败或不完整/取消 | 请求开始跨度 s | 首发至末完成 s | 实测客户端峰值并发 | 首60s时间加权并发 | 数据核对 | AIPerf退出 |',
              '|---|---:|---:|---:|---:|---:|---|---:|']
    for d in (b,g):
        c, t, cc = d['counts'], d['timing'], d['client_concurrency']
        lines.append(f'| {d["face"]} | {c["raw"]}/{c["success"]}/{c["failed_or_incomplete"]}/{c["cancelled"]} | {fmt(t["dispatch_span_s"])} | {fmt(t["first_start_to_last_end_s"])} | {cc["max"]} | {fmt(cc["time_weighted_mean_first_60s"])} | {"PASS" if d["all_checks_pass"] else "需核对"} | {d["process"]["aiperf_exit_code"]} |')
    lines += ['', '并发由全部 workers 的原始 request_start_ns/request_end_ns 区间并集计数重建，64 是合计上限。首60秒时间加权并发包括初始填充；后端状态是约1秒一次的辅助采样。官方 RPS/输出吞吐分母为 AIPerf 总计量窗口，包含在途完成，不简单除以60。', '',
              '## 全体请求指标', '', '| 指标 | 基线 | 网关 | 网关相对基线 |', '|---|---:|---:|---|']
    for label, key, higher in [('RPS','request_throughput',True), ('输出工作单位/s','output_token_throughput',True)]:
        bv, gv = (b['native'].get(key) or {}).get('avg'), (g['native'].get(key) or {}).get('avg')
        lines.append(f'| {label} | {fmt(bv)} | {fmt(gv)} | {change(bv,gv,higher)} |')
    for label, key in [('TTFT ms','time_to_first_token'), ('原生 ITL ms/工作单位','inter_token_latency'), ('E2E ms','request_latency')]:
        for stat in ('avg','p50','p95','p99'):
            bv, gv = (b['native'].get(key) or {}).get(stat), (g['native'].get(key) or {}).get(stat)
            lines.append(f'| {label} / {stat} | {fmt(bv)} | {fmt(gv)} | {change(bv,gv)} |')
    lines += ['', '低于1%的均值变化仅标“基本持平”；此阈值是展示约定，不是统计显著性检验。只有单次 D→G，不作稳定收益或因果显著性承诺。', '',
              '## 接收窗口与 Mock 后端 decode 核查', '',
              '正文 TTFT 从首个非空 content 计算，role-only 不算。接收窗口估算 TPOT=(末正文−首正文)/(usage.completion_tokens−1)，仅至少两个正文 SSE 事件的请求可用；单事件不填0。多个工作单位可合并推送，原生 ITL 的 OSL−1 回退分母不等于真实后台逐 step 耗时。', '',
              'Mock 后端日志另按每请求 decode_wall_ms/output_work_units（**N 分母**）计算模拟 decode 墙钟均摊，包含完整 decode 循环，既不是客户端 N−1 接收估算，也不是实机 GPU token 速度。', '',
              '| 面/指标 | 有效数量 | 平均 | P50 | P95 | P99 | 标准差 |', '|---|---:|---:|---:|---:|---:|---:|']
    for d in (b,g):
        for label, stat in [('正文TTFT ms', d['all_requests']['ttft_ms']), ('接收窗口估算TPOT ms/单位', d['all_requests']['receive_window_tpot_ms']), ('Mock decode墙钟/N ms/单位', d['mock_backend_diagnostics']['decode_ms_per_work_unit'])]:
            lines.append(f'| {d["face"]}/{label} | {stat["count"]} | '+' | '.join(fmt(stat[k]) for k in PCTS)+' |')
    for d in (b,g):
        diagnostic=d['mock_backend_diagnostics']
        lines += ['', f'{d["face"]}：接收窗口TPOT不可用 {d["all_requests"]["receive_window_tpot_unavailable"]} 条；Mock completed日志={diagnostic["completed"]}，日志ID与客户端匹配={diagnostic["request_id_matches_client"]}。未匹配时仅作全体分布汇总，不声称逐请求配对；日志总工作单位/完成数量另与客户端核对。']
    lines += ['', '## 共同派发前缀：同一长度组合', '',
              f'两面共同前缀为序号 0–{result["common_prefix"]["count"]-1}，共 {result["common_prefix"]["count"]} 条。以下只比较相同 source/session 的成功请求延迟；不从子集拼造吞吐。长度组成一致，闭环下到达和队列状态仍不相同。', '',
              '| 同前缀指标 | 基线 | 网关 | 网关相对基线 |', '|---|---:|---:|---|']
    cb,cg=result['common_prefix']['baseline'],result['common_prefix']['gateway']
    for label,key in [('TTFT ms','ttft_ms'),('原生ITL ms/单位','itl_ms'),('接收窗口TPOT ms/单位','receive_window_tpot_ms'),('E2E ms','e2e_ms')]:
        for stat in ('avg','p50','p95','p99'):
            bv,gv=cb[key][stat],cg[key][stat]
            lines.append(f'| {label}/{stat} | {fmt(bv)} | {fmt(gv)} | {change(bv,gv)} |')
    p50,p95=result['full_trace_length_stats']['output_units']['p50'],result['full_trace_length_stats']['output_units']['p95']
    lines += ['', '## 长短请求分组', '',
              f'阈值在完整19366行源轨迹上计算：输出≤P50({p50})为短，P50<输出≤P95({p95})为中，输出>P95为长；不根据本轮收益挑阈值。', '',
              '| 面/组 | 成功数 | TTFT平均/P99 ms | ITL平均/P99 ms/单位 | 接收TPOT平均/P99 ms/单位 | E2E平均/P99 ms |', '|---|---:|---:|---:|---:|---:|']
    for d in (b,g):
        for name,group in d['groups'].items():
            cells=[f'{fmt(group[k]["avg"])}/{fmt(group[k]["p99"])}' for k in ('ttft_ms','itl_ms','receive_window_tpot_ms','e2e_ms')]
            lines.append(f'| {d["face"]}/{name} | {group["successful"]} | '+' | '.join(cells)+' |')
    lines += ['', '各分组的完整均值/P50/P95/P99/std保存在 summary.json；长组样本较少时P99可退化为最大值，不作稳定尾延迟结论。', '',
              '## 输入映射及节点分布', '', '| 面 | 输入usage平均/P50/P95 | 输出usage平均/P50/P95 | 重复session | 顺序资格严格一致 | 节点完成数1/2/3/4 |', '|---|---:|---:|---:|---|---|']
    for d in (b,g):
        ins,outs=d['input_mapping']['actual_usage'],d['output_usage']
        lines.append(f'| {d["face"]} | '+ '/'.join(fmt(ins[k]) for k in ('avg','p50','p95'))+' | '+ '/'.join(fmt(outs[k]) for k in ('avg','p50','p95'))+f' | {d["sequence"]["duplicates"]} | {d["sequence"]["credit_order_exactly_trace_order"]} | '+ '/'.join(str(d['node_distribution'].get(f'mock-{i}',0)) for i in range(1,5))+' |')
    lines += ['', '逐条检查 payload文本SHA、trace映射、实际prompt usage、payload.max_tokens和completion usage；并检查唯一session、无回绕、派发集合为固定序列前缀。worker异步可造成实际请求开始顺序小幅交错；不把正文重复（相同输入长度的x串）误报为trace记录重复。', '',
              '## 每5秒波动', '', '完成RPS/工作单位吞吐按完成时间分桶；尾延迟按在窗口开始的成功请求分组。60秒后为排空，非追加派发。', '',
              '| 面 | 窗口 s | 开始/完成 | 完成RPS | 输出单位/s | TTFT P99 ms | ITL P99 ms/单位 | E2E P99 ms |', '|---|---:|---:|---:|---:|---:|---:|---:|']
    for d in (b,g):
        for bucket in d['time_buckets_5s']:
            c=bucket['start_cohort'];left,right=bucket['window_s']
            lines.append(f'| {d["face"]} | {left}–{right} | {bucket["started_successful"]}/{bucket["completed"]} | {fmt(bucket["completion_rps"])} | {fmt(bucket["completion_output_units_per_s"])} | {fmt(c["ttft_ms"]["p99"])} | {fmt(c["itl_ms"]["p99"])} | {fmt(c["e2e_ms"]["p99"])} |')
    lines += ['', '## 工具退出与证据', '']
    for d in (b,g):
        p=d['process']
        lines.append(f'- {d["face"]}：AIPerf exit={p["aiperf_exit_code"]}，Unicode错误={p["unicode_error"]}，导出后强制收尾={p["client_shutdown_forced_after_export"]}，原生raw聚合大小={d["raw_aggregate_bytes"]}字节；网关scrape失败日志={p["gateway_scrape_failure_log_count"]}。')
        if p['optional_telemetry_warnings']:
            lines.append(f'  可选GPU/server-metrics遥测告警{len(p["optional_telemetry_warnings"])}行；不提供GPU指标收益结论。')
        failed=[key for key,value in d['checks'].items() if not value]
        if failed:lines.append('  待核对：'+'、'.join(failed))
    lines += ['', '完整原始记录、官方导出、后端阶段日志、receipt、独立telemetry、源轨迹与映射均保留；summary.json包含完整检查、各组分布和SHA256。Python UTF-8环境仅修复工具读写，不改服务性能曲线。', '',
              '下一步可复制提示词（本段不自动授权发压）：', '',
              '> 保持本轮C64、公开长度联合轨迹、四同规格Mock及全部冻结参数，在独立新目录准备更长多轮ABBA方案，先说明时长和资源并核对执行授权。保留全量请求和同前缀对照、短请求单SSE不可用TPOT、Mock后端decode墙钟/N和失败率。若需要真实模型结论，先用同一硬件实测校准prefill、decode、KV与batching；不能把未校准Mock收益写成真实GPU收益。', '']
    return '\n'.join(lines)


def main():
    manifest=read(OUT/'manifest.json');dataset=read(OUT/'dataset-manifest.json')
    trace=list(rows(OUT/'trace-map.jsonl'));mapping={r['session_id']:r for r in trace}
    lengths={'input_tokens':stats([r['source_input_tokens'] for r in trace]),'output_units':stats([r['output_units'] for r in trace])}
    summaries={};raw={}
    for face in FACES:summaries[face],raw[face]=analyze_face(face,mapping,lengths['output_units'])
    byseq={face:{r['sequence']:r for r in raw[face]} for face in FACES}
    common=0
    while all(common in byseq[face] for face in FACES):common+=1
    shared={face:[byseq[face][i] for i in range(common)] for face in FACES}
    common_checks={'same_source_and_joint_lengths':all(shared['baseline'][i]['source_index']==shared['gateway'][i]['source_index'] and shared['baseline'][i]['expected_input_units']==shared['gateway'][i]['expected_input_units'] and shared['baseline'][i]['expected_output_units']==shared['gateway'][i]['expected_output_units'] for i in range(common)),
                   'common_prefix_is_minimum_arm_count':common==min(len(raw[face]) for face in FACES)}
    result={'generated_at':dt.datetime.now().isoformat(),'manifest':manifest,'dataset_manifest':dataset,'full_trace_length_stats':lengths,
            'faces':summaries,'common_prefix':{'count':common,'checks':common_checks,**{face:cohort(shared[face]) for face in FACES}},
            'dataset_hash_checks':{key:sha(OUT/key)==digest for key,digest in manifest['sha256'].items() if (OUT/key).is_file()},
            'all_checks_pass':all(d['all_checks_pass'] for d in summaries.values()) and all(common_checks.values())}
    (OUT/'summary.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
    (OUT/'REPORT.md').write_text(report(result),encoding='utf-8')
    print(json.dumps({'all_checks_pass':result['all_checks_pass'],'common_prefix':common,
                      **{face:{'counts':d['counts'],'checks':d['checks'],'rps':d['native']['request_throughput'],'ttft':d['native']['time_to_first_token'],'itl':d['native']['inter_token_latency'],'e2e':d['native']['request_latency'],'concurrency':d['client_concurrency']} for face,d in summaries.items()}},ensure_ascii=False))


if __name__=='__main__':main()
