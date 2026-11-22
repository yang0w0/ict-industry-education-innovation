"""Reconstruct an explicitly estimated two-GPU/four-replica C64 experiment."""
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
    calibration_tags = []
    output_unit_tags = []
    server_request_id = None
    stream_errors = []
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
                server_request_id = body['id'][match.end():]
            simulation = body.get('mock_simulation') or {}
            if 'mock_simulation' in body:
                calibration_tags.append(simulation.get('calibration_status'))
                output_unit_tags.append(simulation.get('output_unit'))
            if body.get('error'):
                stream_errors.append(body['error'])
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
            'server_request_id': server_request_id,
            'all_simulation_tags_estimated': bool(calibration_tags) and all(v == 'estimated' for v in calibration_tags),
            'all_output_unit_tags_mock': bool(output_unit_tags) and all(v == 'mock_output_work_unit' for v in output_unit_tags),
            'raw_error': raw.get('error'), 'stream_errors': stream_errors,
            'payload_model': payload.get('model'),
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
    for path in [folder / 'cluster.log']:
        for line in path.read_text(encoding='utf-8', errors='replace').splitlines():
            offset = line.find('{')
            if offset >= 0:
                try:
                    value = json.loads(line[offset:])
                except json.JSONDecodeError:
                    continue
                if value.get('event') == 'mock_request_stages':
                    events.append(value)
    good = [e for e in events if e.get('status') == 'completed']
    normalize = lambda value: (value or '').replace('-', '')
    request_ids = {normalize(r['request_id']) for r in data}
    matched = sum(normalize(e.get('request_id')) in request_ids for e in good)
    response_ids = {(r['node'], r['server_request_id']) for r in data}
    response_matched = sum((e.get('backend_id'), e.get('request_id')) in response_ids for e in good)
    total_units = sum(e['output_work_units'] for e in good)
    return {'count': len(events), 'completed': len(good),
            'status_counts': dict(Counter(e.get('status') for e in events)),
            'node_distribution': dict(Counter(e.get('backend_id') for e in good)),
            'total_output_work_units': total_units,
            'request_id_matches_client': matched,
            'request_id_matches_response': response_matched,
            'all_stages_estimated': bool(events) and all(e.get('calibration_status') == 'estimated' for e in events),
            'timing_basis_counts': dict(Counter(e.get('timing_basis') for e in events)),
            'gpu_distribution': dict(Counter(e.get('gpu_id') for e in good)),
            'unique_stage_response_ids': len({(e.get('backend_id'), e.get('request_id')) for e in events}) == len(events),
            'decode_ms_per_work_unit': stats([e['decode_wall_ms'] / e['output_work_units'] for e in good if e.get('output_work_units', 0) > 0]),
            'weighted_decode_ms_per_work_unit': sum(e['decode_wall_ms'] for e in good) / total_units if total_units else None,
            'decode_wall_ms': stats([e.get('decode_wall_ms') for e in good]),
            'queue_wall_ms': stats([e.get('queue_wall_ms') for e in good]),
            'prefill_wall_ms': stats([e.get('prefill_wall_ms') for e in good])}


def gpu_resources(telemetry, profile):
    node_to_gpu = {r['id']: r['gpu_id'] for r in profile['replicas']}
    active = [s for s in telemetry if s.get('load_elapsed_s') is not None and 0 <= s['load_elapsed_s'] < 60]
    per_gpu = {}
    for gpu in profile['gpus']:
        gpu_id = gpu['id']
        samples = []
        for sample in active:
            nodes = [n for n in sample.get('nodes', []) if n.get('gpu_id') == gpu_id]
            if not nodes:
                continue
            samples.append({'busy_ratio': nodes[0].get('gpu_busy_ratio_last_second'),
                            'cache_used_bytes': sum(n.get('cache_used_bytes', 0) for n in nodes),
                            'kv_used_bytes': sum(n.get('kv_used_bytes', 0) for n in nodes),
                            'recurrent_used_bytes': sum(n.get('recurrent_used_bytes', 0) for n in nodes),
                            'running': sum(n.get('running', 0) for n in nodes),
                            'waiting': sum(n.get('waiting', 0) for n in nodes),
                            'context_units': sum(n.get('context_units', 0) for n in nodes)})
        replicas = [r for r in profile['replicas'] if r['gpu_id'] == gpu_id]
        fixed = sum(r['weight_bytes'] + r['runtime_bytes'] for r in replicas)
        reservation = fixed + sum(r['cache_bytes'] for r in replicas)
        per_gpu[gpu_id] = {'replicas': [r['id'] for r in replicas],
                           'nominal_memory_bytes': gpu['memory_bytes'], 'fixed_weight_runtime_bytes': fixed,
                           'reserved_total_bytes': reservation, 'reservation_headroom_bytes': gpu['memory_bytes'] - reservation,
                           **{key: stats([s[key] for s in samples]) for key in ('busy_ratio','cache_used_bytes','kv_used_bytes','recurrent_used_bytes','running','waiting','context_units')},
                           'peak_fixed_plus_observed_cache_bytes': fixed + max((s['cache_used_bytes'] for s in samples), default=0)}
    all_nodes = [n for s in telemetry for n in s.get('nodes', [])]
    return {'basis': 'first 60s observed-load window; shared GPU busy selected once per GPU per sample; replica cache budgets summed',
            'sampling_is_not_atomic': True, 'gpu_count': len(per_gpu), 'node_to_gpu': node_to_gpu,
            'per_gpu': per_gpu,
            'all_status_calibration_estimated': bool(all_nodes) and all(n.get('calibration_status') == 'estimated' for n in all_nodes),
            'all_node_gpu_mappings_match_profile': all(node_to_gpu.get(n.get('node_id')) == n.get('gpu_id') for n in all_nodes),
            'all_cache_within_replica_budget': all(0 <= n.get('cache_used_bytes', -1) <= n.get('cache_budget_bytes', -2) for n in all_nodes),
            'max_dropped_stage_logs': max((n.get('dropped_stage_logs', 0) for n in all_nodes), default=0)}


def analyze_face(face, mapping, thresholds, profile):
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
    replica_profiles = {r['id']: r for r in profile['replicas']}
    telemetry = list(rows(folder / 'telemetry.jsonl'))
    sampled = [sum(n.get('inflight', 0) for n in sample.get('nodes', [])) for sample in telemetry]
    ttft_diffs = [abs(r['native_ttft_ms'] - r['content_ttft_ms']) for r in good if r['native_ttft_ms'] is not None and r['content_ttft_ms'] is not None]
    itl_formula_diffs = [abs(r['native_itl_ms'] - (r['native_e2e_ms'] - r['native_ttft_ms']) / (r['native_osl'] - 1))
                         for r in good if all(isinstance(r[k], (int, float)) for k in ('native_itl_ms', 'native_e2e_ms', 'native_ttft_ms', 'native_osl')) and r['native_osl'] > 1]
    observed_concurrency = client_concurrency(data)
    stage_summary = mock_stages(folder, data)
    resources = gpu_resources(telemetry, profile)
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
        'frozen_replica_profiles_match_initial_final': len(final) == 4 and all(state.get('profile') == replica_profiles.get(state.get('node_id')) for state in initial + final),
        'all_success_sse_unit_count_matches_usage': all(r['content_events'] == r['output_units'] for r in good),
        'all_success_sse_estimated_tags': all(r['all_simulation_tags_estimated'] and r['all_output_unit_tags_mock'] for r in good),
        'all_payload_model_matches_profile': all(r['payload_model'] == profile['model']['id'] for r in data),
        'total_client_concurrency_at_most_64': observed_concurrency['max'] <= 64 and observed_concurrency['terminal_active'] == 0,
        'client_intervals_valid': observed_concurrency['all_interval_end_after_start'],
        'native_ttft_matches_content': len(ttft_diffs) == len(good) and max(ttft_diffs, default=math.inf) < 1e-5,
        'native_itl_fallback_formula_matches': bool(itl_formula_diffs) and max(itl_formula_diffs) < 1e-5,
        'mock_log_completed_count_matches': stage_summary['completed'] == len(good),
        'mock_log_output_unit_sum_matches': stage_summary['total_output_work_units'] == sum(r['output_units'] for r in good),
        'all_stage_logs_estimated': stage_summary['all_stages_estimated'],
        'unique_stage_request_ids': stage_summary['unique_stage_response_ids'],
        'all_completed_stages_match_response_ids': stage_summary['request_id_matches_response'] == len(good),
        'all_status_calibration_estimated': resources['all_status_calibration_estimated'],
        'node_gpu_topology_matches_profile': resources['all_node_gpu_mappings_match_profile'] and resources['gpu_count'] == 2,
        'all_replica_cache_within_budget': resources['all_cache_within_replica_budget'],
        'no_dropped_stage_logs': resources['max_dropped_stage_logs'] == 0,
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
               'schema_version': profile['schema_version'], 'calibration_status': profile['calibration_status'],
               'client_concurrency': observed_concurrency, 'sampled_backend_total_inflight': stats(sampled),
               'node_distribution': node_counts, 'backend_completed_deltas': backend_counts,
               'input_mapping': {'expected': stats([r['expected_input_units'] for r in good]), 'actual_usage': stats([r['input_units'] for r in good]),
                                  'source_input': stats([r['trace_input_tokens'] for r in good]), 'source_2_clamped_to_3_observed': sum(r['trace_input_tokens'] == 2 for r in good)},
               'output_usage': stats([r['output_units'] for r in good]), 'content_event_count': dict(Counter(str(r['content_events']) for r in good)),
               'native_content_ttft_abs_difference_ms': stats(ttft_diffs), 'native_itl_formula_abs_difference_ms': stats(itl_formula_diffs),
               'mock_backend_diagnostics': stage_summary,
               'gpu_resources': resources,
               'failures': [{key:r[key] for key in ('request_id','session_id','status','cancelled','raw_error','stream_errors')} for r in data if not r['success']],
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
    b,g=(result['faces'][face] for face in FACES)
    profile=result['manifest']['profile'];dataset=result['dataset_manifest']
    lines=['# ESTIMATED：Qwen3.8-27B INT4 / 两张A100 / 四副本 C64', '',
      '**硬件约束估算，不是真实 Qwen/A100 实测。** 本机没有执行Qwen权重或GPU推理；观测值是估算调度器和HTTP链路的实际运行结果，不能把公开硬件上限和效率假设当作同硬件校准。', '',
      f'冻结schema=`{profile["schema_version"]}`，calibration_status=`{profile["calibration_status"]}`；模型ID=`{profile["model"]["id"]}`，revision=`{profile["model"]["revision"]}`。vLLM/FlashAttention-2是计划目标，真实引擎版本未测量。', '',
      '## 拓扑与冻结协议', '',
      '2×A100名义80GB，总160GB；每卡2个独立TP=1副本。mock-1/2共享gpu-0，mock-3/4共享gpu-1。**四HTTP端点不是四张GPU。** 同卡两引擎批次轮流占用同一模拟算力/带宽预算，两卡各自推进；队列与缓存预算独立且不能互借。', '',
      'roofline及向上覆盖桶估算采用计算效率0.60、HBM效率0.75、每批100微秒开销，这些均为工程假设。每副本checkpoint约19.45GB、runtime预留2GiB、KV/循环状态预算14GiB，max_sequences=32、max_context=16384。具体来源、公式和未建模因素见 `profile/MODEL.md`。', '',
      '基线轮询代理→动态路由网关，各一次60秒新增派发、120秒grace/单请求超时；全局总并发64，4 workers、2 record processors，无业务预热。缓存/前缀亲和关闭；两面同profile/binary/输入/seed和序列，不注入故障、不运行时调参追分。', '',
      '有效目录为本报告目录。首次 `...-20261111-01` 因复核发现“一批可装多条短prefill、而状态流量按一条估算”的不一致而主动中止，证据保留、不引用任何性能数字。本次实现改为每批最多一条prefill，profile和效率参数未变。', '',
      '## 长度来源与输入一致性', '',
      f'联合输入/输出长度取自 [Azure公开会话轨迹]({dataset["source_url"]})，共{dataset["rows"]:,}行；[来源说明]({dataset["source_documentation"]})。{dataset["attribution"]}；{dataset["license"]}。源SHA256：`{dataset["source_sha256"]}`。', '',
      '保留ContextTokens/GeneratedTokens联合记录，seed=20261111打乱整表后sequential single_turn无放回派发；未重放生产TIMESTAMP，到达为C64闭环。合成ASCII长度N=max(1,2×max(3,P)−6)只匹配近似计数；原始P=2的6行映射到3。工作单位不是已校验的Qwen tokenizer token。', '',
      '本协议让上下文KV随请求增长，单序列另计循环状态，并表示同卡共享批次/排队。模型、GPU板卡、量化kernel、效率和干扰仍未校准；不能和旧默认Mock当作同协议跨轮收益，更不能把估算TTFT/吞吐称为真实A100能力。', '',
      '## 完整性、并发与时间', '',
      '| 面 | 发出/成功/失败或不完整/取消 | 派发跨度s | 首发至末完成s | 客户端峰值并发 | 首60s均值并发 | 核对 | AIPerf退出 |',
      '|---|---:|---:|---:|---:|---:|---|---:|']
    for d in (b,g):
        c,t,cc=d['counts'],d['timing'],d['client_concurrency']
        lines.append(f'| {d["face"]} | {c["raw"]}/{c["success"]}/{c["failed_or_incomplete"]}/{c["cancelled"]} | {fmt(t["dispatch_span_s"])} | {fmt(t["first_start_to_last_end_s"])} | {cc["max"]} | {fmt(cc["time_weighted_mean_first_60s"])} | {"PASS" if d["all_checks_pass"] else "需核对"} | {d["process"]["aiperf_exit_code"]} |')
    lines+=['', '并发按全部workers的原始请求区间重建，64是总量；时间均值含初始填充。RPS/输出吞吐照录AIPerf总计量窗口（含排空），不简单除以60。失败、超时、取消及HTTP/SSE终态保留于raw/summary，不删失败换成绩。', '',
      '## 本估算协议的全体指标', '', '| 指标 | 基线 | 网关 | 网关相对基线 |', '|---|---:|---:|---|']
    for label,key,higher in [('RPS','request_throughput',True),('Mock输出单位/s','output_token_throughput',True)]:
        bv,gv=(b['native'].get(key) or {}).get('avg'),(g['native'].get(key) or {}).get('avg')
        lines.append(f'| {label} | {fmt(bv)} | {fmt(gv)} | {change(bv,gv,higher)} |')
    for label,key in [('TTFT ms','time_to_first_token'),('原生ITL ms/单位','inter_token_latency'),('E2E ms','request_latency')]:
        for q in ('avg','p50','p95','p99'):
            bv,gv=(b['native'].get(key) or {}).get(q),(g['native'].get(key) or {}).get(q)
            lines.append(f'| {label}/{q} | {fmt(bv)} | {fmt(gv)} | {change(bv,gv)} |')
    lines+=['', f'本轮每臂仅{b["counts"]["success"]}/{g["counts"]["success"]}条成功请求，P99只由少量尾部请求决定；一分钟短测的尾部百分比不稳定，不能用于定义模型上限。', '',
      f'关键敏感性：本轮共同前缀{result["common_prefix"]["count"]}条就是两面相同的全体请求。其ITL P99按最近秩为{fmt(result["common_prefix"]["baseline"]["itl_ms"]["p99"])}→{fmt(result["common_prefix"]["gateway"]["itl_ms"]["p99"])} ms/单位（{change(result["common_prefix"]["baseline"]["itl_ms"]["p99"],result["common_prefix"]["gateway"]["itl_ms"]["p99"])}），与官方插值P99的明显改善不同；这说明当前样本下该尾部收益不稳健。两种结果均保留，不择优选择。', '',
      '低于1%的变化标“基本持平”，只是展示约定。原生分位数照录AIPerf；独立重建/分组/共同前缀用最近秩，标准差为总体标准差。仅一次D→G，不声明统计显著或稳定收益。', '',
      '## 逐单位SSE与阶段计时', '',
      '每个工作单位一个非空content SSE；逐条核正文事件数=usage输出单位，role-only不计TTFT。独立接收窗口TPOT=(末正文−首正文)/(N−1)，不足两个事件不可用；没有旧Mock固定多工作单位合并一事件的规则，但网络接收仍可能批量到达。', '',
      'cluster阶段为scheduler_event_wall、estimated；queue/prefill/decode是模拟调度器墙钟区间，包含同卡另一副本等等待。prefill从首次开始到完成，发生抢占时也不是累计kernel时间。decode_wall/N与客户端N−1为不同口径，不能称真实GPU纯kernel耗时，也不能强行相加重建TTFT/E2E。', '',
      '| 面/量 | 有效数 | 平均 | P50 | P95 | P99 | 标准差 |', '|---|---:|---:|---:|---:|---:|---:|']
    for d in (b,g):
        for label,s in [('正文TTFT ms',d['all_requests']['ttft_ms']),('接收窗口TPOT ms/单位',d['all_requests']['receive_window_tpot_ms']),('调度器queue墙钟ms',d['mock_backend_diagnostics']['queue_wall_ms']),('调度器prefill墙钟ms',d['mock_backend_diagnostics']['prefill_wall_ms']),('调度器decode墙钟/N ms/单位',d['mock_backend_diagnostics']['decode_ms_per_work_unit'])]:
            lines.append(f'| {d["face"]}/{label} | {s["count"]} | '+' | '.join(fmt(s[k]) for k in PCTS)+' |')
    for d in (b,g):
        s=d['mock_backend_diagnostics'];lines+=['',f'{d["face"]}：TPOT不可用{d["all_requests"]["receive_window_tpot_unavailable"]}；阶段completed={s["completed"]}，匹配SSE响应ID={s["request_id_matches_response"]}；丢阶段日志计数峰值={d["gpu_resources"]["max_dropped_stage_logs"]}。']
    lines+=['', '## 两卡共享资源观测（模拟状态）', '',
      '采样范围为首次观测负载后0–60秒。每GPU的busy每次只取一份，不能把同卡两副本相加；cache/KV/循环状态按独立副本求和。四次HTTP读取非原子，有轮询偏差。busy是模拟调度器最近1秒忙碌比例，不是nvidia-smi实测GPU利用率。', '',
      '| 面/GPU | 副本 | 模拟busy平均/峰值 | cache峰值GB | KV峰值GB | 循环状态峰值GB | running峰值 | waiting峰值 |', '|---|---|---:|---:|---:|---:|---:|---:|']
    for d in (b,g):
        for gpu_id,r in d['gpu_resources']['per_gpu'].items():
            memory=[fmt(r[k]['max']/1e9 if r[k]['max'] is not None else None) for k in ('cache_used_bytes','kv_used_bytes','recurrent_used_bytes')]
            lines.append(f'| {d["face"]}/{gpu_id} | {"/".join(r["replicas"])} | {fmt(r["busy_ratio"]["avg"])}/{fmt(r["busy_ratio"]["max"])} | '+' | '.join(memory)+f' | {fmt(r["running"]["max"])} | {fmt(r["waiting"]["max"])} |')
    lines+=['', '| GPU | 名义容量GB | 权重+runtime固定GB | 含cache预算预留GB | 预留后余量GB |', '|---|---:|---:|---:|---:|']
    for gpu_id,r in b['gpu_resources']['per_gpu'].items():
        lines.append(f'| {gpu_id} | '+' | '.join(fmt(r[k]/1e9) for k in ('nominal_memory_bytes','fixed_weight_runtime_bytes','reserved_total_bytes','reservation_headroom_bytes'))+' |')
    lines+=['', 'GB=10^9字节。预算不是实机分配显存；cache峰值不含固定权重/runtime，不能把预算和动态使用重复相加。状态estimated标记、节点/GPU映射和各副本cache限额均逐项核对。', '',
      '| 面 | mock-1 | mock-2 | mock-3 | mock-4 | gpu-0完成 | gpu-1完成 |', '|---|---:|---:|---:|---:|---:|---:|']
    for d in (b,g):
        s=d['mock_backend_diagnostics']['gpu_distribution']
        lines.append(f'| {d["face"]} | '+' | '.join(str(d['node_distribution'].get(f'mock-{i}',0)) for i in range(1,5))+f' | {s.get("gpu-0",0)} | {s.get("gpu-1",0)} |')
    common=result['common_prefix']
    lines+=['', '## 同一派发前缀', '',f'共同派发序号0–{common["count"]-1}，共{common["count"]}条；两面都成功的相同source/session及联合长度子集{common["paired_success_count"]}条。不从子集拼造吞吐；闭环队列状态仍非严格配对。', '',
      '| 同前缀指标 | 基线 | 网关 | 网关相对基线 |', '|---|---:|---:|---|']
    cb,cg=common['baseline'],common['gateway']
    for label,key in [('TTFT ms','ttft_ms'),('ITL ms/单位','itl_ms'),('接收窗口TPOT ms/单位','receive_window_tpot_ms'),('E2E ms','e2e_ms')]:
        for q in ('avg','p50','p95','p99'):
            bv,gv=cb[key][q],cg[key][q];lines.append(f'| {label}/{q} | {fmt(bv)} | {fmt(gv)} | {change(bv,gv)} |')
    ls=result['full_trace_length_stats']['output_units']
    lines+=['', '## 长短输出分组', '',f'完整源轨迹固定阈值：短≤P50({ls["p50"]})；中为P50<输出≤P95({ls["p95"]})；长>P95。各组完整分位数/std见summary，小组P99可退化为最大值。', '',
      '| 面/组 | 成功数 | TTFT平均/P99 ms | ITL平均/P99 ms/单位 | E2E平均/P99 ms |', '|---|---:|---:|---:|---:|']
    for d in (b,g):
        for name,c in d['groups'].items():lines.append(f'| {d["face"]}/{name} | {c["successful"]} | '+' | '.join(f'{fmt(c[k]["avg"])}/{fmt(c[k]["p99"])}' for k in ('ttft_ms','itl_ms','e2e_ms'))+' |')
    lines+=['', '## 每5秒波动', '', '完成吞吐按完成时间分桶；P99按该窗口开始的成功请求分组，包含后续排空。60秒后不追加派发。', '',
      '| 面 | 窗口s | 开始/完成 | 完成RPS | 输出单位/s | TTFT P99 ms | ITL P99 ms/单位 | E2E P99 ms |', '|---|---:|---:|---:|---:|---:|---:|---:|']
    for d in (b,g):
        for bucket in d['time_buckets_5s']:
            c=bucket['start_cohort'];a,z=bucket['window_s']
            lines.append(f'| {d["face"]} | {a}–{z} | {bucket["started_successful"]}/{bucket["completed"]} | {fmt(bucket["completion_rps"])} | {fmt(bucket["completion_output_units_per_s"])} | {fmt(c["ttft_ms"]["p99"])} | {fmt(c["itl_ms"]["p99"])} | {fmt(c["e2e_ms"]["p99"])} |')
    lines+=['', '## 工具与证据', '']
    for d in (b,g):
        p=d['process'];failed=[k for k,v in d['checks'].items() if not v]
        lines.append(f'- {d["face"]}：{len(d["checks"])}项检查，未通过={"、".join(failed) if failed else "无"}；AIPerf exit={p["aiperf_exit_code"]}，raw聚合={d["raw_aggregate_bytes"]}字节，Unicode错误={p["unicode_error"]}，强制客户端收尾={p["client_shutdown_forced_after_export"]}；scrape失败日志={p["gateway_scrape_failure_log_count"]}。')
        if p['optional_telemetry_warnings']:lines.append(f'  AIPerf可选GPU/server-metrics告警{len(p["optional_telemetry_warnings"])}行；资源表取模拟器status，不是失效遥测或真实GPU读数。')
    lines+=['', '冻结profile及来源证据/binary SHA、源轨迹和映射、全部raw SSE、cluster阶段日志、receipt、telemetry均保留。逐条核文本hash、input usage、output cap、唯一session/连续前缀、并发、profile身份和SSE估算标记。完整数据与SHA见summary.json。', '',
      '下一步可复制提示词（不自动授权发压）：', '',
      '> 保留当前ESTIMATED协议与失败证据，在独立目录准备同profile更长多轮ABBA，先核时长/资源授权；保留退化、共同前缀、两卡资源和失败率。若目标为真实Qwen/A100性能，应在相同checkpoint/量化后端/引擎/attention/cache dtype及每卡双副本部署采集prefill、decode、内存和干扰原始数据，校准后另建measured协议，不能把硬件估算结果改名为实测。', '']
    return '\n'.join(lines)


def main():
    manifest=read(OUT/'manifest.json');dataset=read(OUT/'dataset-manifest.json')
    trace=list(rows(OUT/'trace-map.jsonl'));mapping={r['session_id']:r for r in trace}
    lengths={'input_tokens':stats([r['source_input_tokens'] for r in trace]),'output_units':stats([r['output_units'] for r in trace])}
    summaries={};raw={}
    profile=manifest['profile']
    for face in FACES:summaries[face],raw[face]=analyze_face(face,mapping,lengths['output_units'],profile)
    byseq={face:{r['sequence']:r for r in raw[face]} for face in FACES}
    common=0
    while all(common in byseq[face] for face in FACES):common+=1
    paired_indices=[i for i in range(common) if all(byseq[face][i]['success'] for face in FACES)]
    shared={face:[byseq[face][i] for i in paired_indices] for face in FACES}
    common_checks={'same_source_and_joint_lengths':all(byseq['baseline'][i]['source_index']==byseq['gateway'][i]['source_index'] and byseq['baseline'][i]['expected_input_units']==byseq['gateway'][i]['expected_input_units'] and byseq['baseline'][i]['expected_output_units']==byseq['gateway'][i]['expected_output_units'] for i in range(common)),
                   'common_prefix_is_minimum_arm_count':common==min(len(raw[face]) for face in FACES)}
    hash_checks={}
    for key,digest in manifest['sha256'].items():
        target=OUT/key
        if key.startswith('source-bin/'):
            target=Path(manifest['source_root'])/'bin'/key.split('/',1)[1]
        hash_checks[key]=target.is_file() and sha(target)==digest
    profile_checks={'estimated':profile.get('calibration_status')=='estimated','schema':profile.get('schema_version')=='shared-gpu-mock-v1','two_gpus':len(profile['gpus'])==2,'four_replicas':len(profile['replicas'])==4}
    result={'generated_at':dt.datetime.now().isoformat(),'manifest':manifest,'dataset_manifest':dataset,'full_trace_length_stats':lengths,
            'faces':summaries,'common_prefix':{'count':common,'paired_success_count':len(paired_indices),'checks':common_checks,**{face:cohort(shared[face]) for face in FACES}},
            'frozen_hash_checks':hash_checks,'profile_checks':profile_checks,
            'all_checks_pass':all(d['all_checks_pass'] for d in summaries.values()) and all(common_checks.values()) and all(hash_checks.values()) and all(profile_checks.values())}
    (OUT/'summary.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
    (OUT/'REPORT.md').write_text(report(result),encoding='utf-8')
    print(json.dumps({'all_checks_pass':result['all_checks_pass'],'common_prefix':common,
                      **{face:{'counts':d['counts'],'checks':d['checks'],'rps':d['native']['request_throughput'],'ttft':d['native']['time_to_first_token'],'itl':d['native']['inter_token_latency'],'e2e':d['native']['request_latency'],'concurrency':d['client_concurrency']} for face,d in summaries.items()}},ensure_ascii=False))


if __name__=='__main__':main()
