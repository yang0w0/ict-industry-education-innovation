"""Closed evidence only. Publish control diagnostics and preserve failed pair state."""
from pathlib import Path
from datetime import datetime, timezone
import hashlib
import json
import math
import psutil

from round_report import resource_summary, ROLES, ROLE_NAMES

BASE = Path(__file__).resolve().parent
ROOT = BASE / 'diagnostic-acquire-003'
BATCH = ROOT / 'batches/acquire-control-2ms'

def read(path):
    return json.loads(path.read_text(encoding='utf-8'))

def sha(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()

def bound(path):
    return {'path': str(path), 'bytes': path.stat().st_size, 'sha256': sha(path)}

def save(path, obj):
    with path.open('x', encoding='utf-8') as stream:
        json.dump(obj, stream, ensure_ascii=False, separators=(',', ':'))
        stream.write('\n')

def fmt(value, digits=3):
    return 'null' if value is None else f'{value:.{digits}f}'

summary_path = ROOT / 'control-diagnostic-summary.json'
summary = read(summary_path)
audit_path = ROOT / 'failure-audit.json'
audit = read(audit_path)
checkpoint = read(ROOT / 'checkpoint.json')
protocol = read(ROOT / 'protocol.json')
originals = audit['all_original_files'] + audit['external_originals']
for item in originals:
    path = Path(item['path'])
    assert path.stat().st_size == item['bytes'] and sha(path) == item['sha256'], str(path)
assert sha(ROOT / 'controller-review.json') == '6207115a1f0ed4a8ba3cf3fea7f5dd89fef8e3ee90b86da0ca4e5e85d58b81aa'
assert checkpoint['state'] == 'incomplete' and checkpoint['completed_windows'] == 1
assert checkpoint['expected_windows'] == 2
control_window = read(BATCH / 'window.json')
treatment_batch = ROOT / 'batches/acquire-treatment-8ms'
treatment_window = read(treatment_batch / 'window.json')
assert control_window['state'] == 'complete' and control_window['exit_code'] == 0
assert treatment_window['state'] == 'failed' and treatment_window['exit_code'] == 1
treatment_samples = [json.loads(line) for line in (treatment_batch / 'resources.jsonl').read_text(encoding='utf-8').splitlines() if line.strip()]
stop = treatment_samples[-1]
assert len(stop['inventory_errors']) == 1
assert stop['inventory_errors'][0]['path'].endswith('/wal/.atomicwritexy6kKb') or stop['inventory_errors'][0]['path'].endswith('\\wal\\.atomicwritexy6kKb')
assert 'FileNotFoundError' in stop['inventory_errors'][0]['error']
assert math.isclose(stop['elapsed_seconds'], 31.032, abs_tol=1e-6)
assert stop['aggregate_evidence_bytes'] < protocol['limits']['aggregate_early_bytes']
assert stop['available_memory_bytes'] > protocol['limits']['memory_floor_bytes']
assert stop['volume_free_bytes'] > protocol['limits']['disk_floor_bytes']

closure = []
for name in ('nc', 'nt'):
    path = ROOT / name / 'role-closed.json'
    receipt = read(path)
    assert receipt['closed'] is True and not receipt['surviving_owned_pids'] and receipt['error'] is None
    for item in receipt['processes']:
        assert item['stopped'] is True
        try:
            current = psutil.Process(item['pid'])
            assert current.create_time() != item['create_time'], 'Owned process identity still exists'
            state = 'PID_reused_other_creation'
        except psutil.NoSuchProcess:
            state = 'no_such_PID'
        closure.append({'role': receipt['role'], 'name': item['name'], 'pid': item['pid'], 'create_time': item['create_time'], 'current_identity': state})

candidate_path = BASE / 'round-004/candidate-v16.json'
build_path = BASE / 'round-004/build-receipt-v16.json'
candidate, build = read(candidate_path), read(build_path)
assert sha(candidate_path) == '0bfdd2dc27e4d8cee6d16f939c0adcd2e26fa06afcf6f0a695ae45eff7646dcb'
assert sha(build_path) == '2a09328497555c144a77fe3cfe75df00188b36f3dbe74a1812b16cbae536bc10'
source_files = protocol['candidate']['source_files']
assert len(source_files) == 30 and source_files == build['source_before'] == build['source_after'] == candidate['source_files']
for name, expected in source_files.items():
    assert sha(Path(candidate['source_root']) / name) == expected
for name, expected in protocol['script_sha256'].items():
    assert sha(BASE / name) == expected
binary = Path(protocol['candidate']['diagnostic_binary']['path'])
assert sha(binary) == 'c69242dd757d9b34fec30930e96110441c6a071e93e88f5036e65d9f8a58c16e'
ledger_path = BASE / 'load-ledger.jsonl'
ledger = read(audit_path)['pure_load_ledger']
assert sha(ledger_path) == ledger['original']['sha256'] and ledger['charged_total_seconds'] == 32012

independent_path = BATCH / 'independent-verification.json'
independent = read(independent_path)
assert independent['passed'] is True
assert independent['counts']['raw_records'] == independent['counts']['successful_complete'] == 8192
native_path = BATCH / 'artifacts/profile_export_aiperf.json'
native = read(native_path)
metrics = {key: value for key, value in native.items() if isinstance(value, dict) and 'unit' in value}
assert len(metrics) == 62 and summary['native_metrics'] == metrics
assert native['is_complete'] is True and native['was_cancelled'] is False and native['error_summary'] == []
assert math.isclose(metrics['inter_token_latency']['avg'], summary['groups']['all']['native_arithmetic_mean_tpot_ms']['mean'], abs_tol=1e-12)
resources = resource_summary(BATCH / 'resources.jsonl')
role_final = read(BATCH / 'final-role-resource-check.json')
assert resources['inventory_error_samples'] == 0 and role_final['passed'] is True
assert not resources['issues']
resources['roles'] = {key: {k: v for k, v in value.items() if k != 'identity_intervals'} for key, value in resources['roles'].items()}
for path in ('native/cache-stats-before.json', 'native/cache-stats-after.json', 'native/debug-capture-before.json', 'native/debug-capture-after.json'):
    assert (BATCH / path).exists()

new_bytes = []
gate_names = ('workflow/capacity', 'rerank/acquire_timeout', 'embedding/pool_full')
opportunity = math.fsum(summary['groups'][name]['ideal_tpot_sum_over8192_ms'] for name in gate_names)
compact = {
    'schema': 'acquire003_complete_control_linked_summary_v1',
    'at_utc': datetime.now(timezone.utc).isoformat(),
    'scope': 'complete_control8192_only_pair_invalid_not_scored',
    'control_summary': bound(summary_path), 'native_export': bound(native_path),
    'native_status': {key: native.get(key) for key in ('is_complete', 'was_cancelled', 'error_summary', 'error_request_count')},
    'native_metric_object_count': 62,
    'resources': resources, 'final_role_resource': bound(BATCH / 'final-role-resource-check.json'),
    'counts': independent['counts'], 'cohort_and_path_groups': independent['groups'],
    'actual_HTTP_concurrency': independent['http_observed_concurrency_all_responses'],
    'business_request_errors': independent['request_error_classification'],
    'HTTP_status_counts': independent['http_status_counts'],
    'integrity_issues': independent['integrity_issues'],
    'gate_ideal_sum_TPOT_over8192_ms': opportunity,
    'NEW_window_TPOT_p99_ms_nearest_rank': summary['groups']['NEW']['native_arithmetic_mean_tpot_ms']['p99'],
    'capture_window_helper_arrival_rates': None, 'time_weighted_pool_occupancy': None,
    'pool_occupancy_when_waiter_present': None, 'unique_model_RPC_counts': None,
    'limitations': ['HTTP lifetime concurrency is not instantaneous backend in-flight.',
        'Pool/key facts are request-local sequential samples, not an atomic occupancy census.',
        'Helper call stamps/counts do not establish complete capture-window arrival rates or RPC totals.',
        'Profile active1 at after snapshot is right-censored; finished lifetime means omit unfinished owners.',
        'Only complete control is diagnostic; treatment remains resourceStopped/failed, paired performance invalid.']}
linked_path = ROOT / 'control-linked-metrics-and-resources.json'
save(linked_path, compact)

lines = ['# acquire-003：完整 control 单臂诊断', '',
    '**整轮无效，checkpoint 保持 incomplete（1/2）；不作 control/treatment 性能比较，不拼接旧 2ms，不计入 screen、正式配对或目标认证。** control-2ms 原生 complete/exit0，8192/0；treatment-8ms 在资源采样第31.032秒被严格库存错误门停止，failed/exit1。load累计32012，本轮500不退，formal完成0、hold14640。', '',
    '这是同一 frozen Mock 上的 L3 小诊断：first8192原字节，NEW4096/REPEAT4096，C1024、16 workers、四prime、串行 fresh nc/nt 全依赖。以下指标只来自完整 control。', '',
    '## 原生指标', '', '| 指标 | control-2ms |', '|---|---:|']
for key in ('avg', 'p50', 'p90', 'p95', 'p99'):
    lines.append(f"| TTFT {key} ms（原生插值） | {fmt(metrics['time_to_first_token'][key],6)} |")
for key, label in (('inter_token_latency', '逐请求TPOT算术均值 ms'), ('request_throughput', '请求吞吐 requests/s'), ('output_token_throughput', '交付吞吐 Mock单位/s'), ('benchmark_duration', '原生benchmark duration 秒')):
    lines.append(f"| {label} | {fmt(metrics[key]['avg'],6)} |")
lines += [f"| NEW正文窗口TPOT P99 ms（最近秩，4096/4096） | {fmt(compact['NEW_window_TPOT_p99_ms_nearest_rank'],6)} |", '',
    'TPOT按逐请求(末非空正文−首非空正文)/(usage输出单位−1)后取算术均值；HIT单正文回放的真实0保留。NEW附加P99不是NEW TTFT或请求总时长。Mock输出工作单位、缓存交付单位均不等于真实模型新生成token。62项原生指标含单位及全部分位原样保存在关联摘要；全部原始导出仍在原路径、SHA不变。', '',
    '## 人群与路径', '', '| 人群/路径 | n | TTFT均/P50/P90/P95/P99 ms（最近秩） | TPOT均 ms | 交付单位 |', '|---|---:|---|---:|---:|']
for group in independent['groups']:
    if group['cohort'] == 'NEW' and group['path'] != 'ALL':
        continue
    t = group['ttft_ms']
    q = ' / '.join(fmt(t[key]) for key in ('mean', 'p50', 'p90', 'p95', 'p99'))
    lines.append(f"| {group['cohort']}/{group['path']} | {group['requests']} | {q} | {fmt(group['request_mean_tpot_ms'])} | {group['completion_units']} |")
counts = independent['counts']
lines += ['', f"L3 HIT862、MISS7330；REPEAT真实L3比例862/4096=21.044922%；NEW全部MISS，L1/L2/MERGED/NEW误reuse为0。862个HIT已按同臂prime或先完成MISS的同intent正文来源校验，不等于唯一profile ID或答案事实正确性证明。", '',
    f"交付总量{counts['completion_units']}={counts['backend_new_mock_work_units_observed']}后端新工作+{counts['cache_delivery_units']}缓存交付；已见证后端生成请求{counts['backend_generation_diagnostic_requests']}。UTF-8内容{counts['output_bytes']}B、字符{counts['output_characters']}、内容事件{counts['content_events']}。", '',
    f"输入长度均{fmt(metrics['input_sequence_length']['avg'])}、范围{metrics['input_sequence_length']['min']}–{metrics['input_sequence_length']['max']}、总量{metrics['input_sequence_length']['sum']:.0f}；输出长度均{fmt(metrics['output_sequence_length']['avg'])}、范围{metrics['output_sequence_length']['min']}–{metrics['output_sequence_length']['max']}、总量{metrics['output_sequence_length']['sum']:.0f}。输出吞吐衡量实际交付，未用effective指标替代。", '',
    '## 决策相关 gate 与机会量', '', '| gate | NEW/REPEAT | TTFT均 ms | TPOT均 ms | sum(TPOT)/8192 ms |', '|---|---:|---:|---:|---:|']
for name in gate_names:
    group = summary['groups'][name]
    lines.append(f"| {name} | {group['cohorts'].get('NEW',0)}/{group['cohorts'].get('REPEAT',0)} | {fmt(group['ttft_ms']['mean'])} | {fmt(group['native_arithmetic_mean_tpot_ms']['mean'])} | {fmt(group['ideal_tpot_sum_over8192_ms'],6)} |")
lines += ['', f"三组互斥合计1355次，理想贡献{opportunity:.6f}ms：只是假定这1355条TPOT全部变0、其余8192样本保持不变时的算术上界，不是可达收益、命中预测或新策略不可能证明。", '',
    '- workflow/capacity697：全为cold/memoFalse，selected_limit4；active_keys=4:434、5:227、6:31、7:5；随后workflow_pool used=4:608、3:84、2:4、1:1，continuations=0:595、1:94、2:8。wait均0.002269ms。',
    '- rerank/acquire_timeout644：真实rerank_pool used/limit全4/4，continuations=1:576、2:66、3:2；workflow hot1024/memoTrue617、cold4/memoFalse27；准入wait均2.167551ms。',
    '- embedding/pool_full14：全cold4，active_keys3，随后workflow_pool used4/continuations0；准入wait均0ms。',
    '- 2768条workflow事实中cold4共995、hot1024共1773；其余5424资格未知，不推成0或直接宣称逐条已证Stage1。active_keys与pool是不同采样时点；active_keys>4不等于cold门越限，混有共享map的hot owner。', '',
    '## Helper阶段（完整control，非互斥分解）', '', '| helper | entered/8192 | caller均 ms | gate wait均 ms（n） | shared wait均 ms（n） | work均 ms（n） |', '|---|---:|---:|---:|---:|---:|']
for name, item in summary['groups']['all']['phase'].items():
    if name == 'admission':
        continue
    cells = []
    for key in ('gate_wait_ns', 'shared_wait_ns', 'work_ns'):
        value = item['ms'][key]
        cells.append(f"{fmt(value['mean'])} ({value['n']})")
    lines.append(f"| {name} | {item['entered']}/8192 | {fmt(item['ms']['caller_ns']['mean'])} | {' | '.join(cells)} |")
lines += ['', 'admission有事实2768，wait均0.507135ms；其余5424为资格未知。各component缺测均保留null，不把shared-report数、joined布尔和worker RPC数相加。', '',
    '全部4096 NEW的admission/embedding/vector/rerank均无进入事实，均值null；本地单进程monotonic阶段覆盖4096/4096：', '', '| NEW本地阶段 | 均 ms | n |', '|---|---:|---:|']
for name, item in summary['new_same_process_phases_ms'].items():
    lines.append(f"| {name}（已换算ms） | {fmt(item['mean'],6)} | {item['n']} |")
lines += ['', 'dispatch→upstream首可见正文均1176.617991ms；它包含上游等待、网络和读取，不等于模型纯计算。handler/adapter/write/visible/terminal/finalize是不同真实时点，不用epoch或opaqueRequestId推导，也不相减两个人群P99。', '',
    '## 实际持槽、结束与覆盖', '', '前后epoch均1、coverage=observer_workers_only。均值为已结束owner完整持槽寿命之和/已结束数；包含模型调用后的解码、复制及取消收尾，非模型CPU。独立atomic字段不是同一原子快照。', '',
    '| 类别 | acquire调用Δ | startedΔ | finishedΔ | active前→后 | finished持槽均 ms | 首末已观测调用跨度 秒 |', '|---|---:|---:|---:|---:|---:|---:|']
for item in summary['slot_classes']:
    d = item['delta']
    lines.append(f"| {item['class']} / {item['pool']} | {d['acquire_calls']} | {d['hold_started']} | {d['hold_finished']} | {item['before']['active']}→{item['after']['active']} | {fmt(item['finished_lifetime_mean_ms'],6)} | {fmt(item['observed_call_time_span_seconds'],6)} |")
lines += ['', 'profile Δ已扣除前快照4prime，但首末跨度的首点仍来自prime，不能当业务到达窗；profile后快照active1为右删失。其他类前计数为0，首末调用跨度约17.3–17.5秒，也不含首前/末后空段。后端profile最后调用戳58.001681201秒、实际业务首profile戳null。', '',
    '**同窗真实阶段到达率、时间加权占用、waiter存在时的占用分布、唯一RPC数均为null。** 当前只有请求采样点与helper首末戳、计数边界，不能用完成数/客户端20.701秒替代这些量。不得把各类holder均值相加当TTFT，也不将profile vs query差异当因果。', '',
    '## 实际HTTP并发、错误与资源', '']
c = independent['http_observed_concurrency_all_responses']
lines += [f"原始HTTP操作寿命半开区间（含建连）：均并发{c['average']:.6f}、峰{c['peak']}、跨度{c['span_seconds']:.6f}秒；≥1000累计/最长连续{c['thresholds']['1000']['duration_seconds']:.6f}/{c['thresholds']['1000']['longest_continuous_seconds']:.6f}秒；=1024累计{c['thresholds']['1024']['duration_seconds']:.6f}秒，最长连续{c['thresholds']['1024']['longest_continuous_seconds']:.6f}秒。不是socket或backend在途观测，不声称持续1024或均值≥1000。", '',
    'control HTTP200共8192；完整成功8192，业务失败0，native error_summary=[]、was_cancelled=false、request_error_rate=0%；独审error分类与integrity_issues为空。原生未导出error_request_count，记null。treatment资源保护失败是独立采集失败，不改写为业务错误或完整成绩。', '',
    '| control角色 | RSS采样均/峰 MiB | 已观测CPU增量 秒 | CPU覆盖身份 |', '|---|---:|---:|---:|']
for role in ROLES:
    value = resources['roles'][role]
    lines.append(f"| {ROLE_NAMES[role]} | {fmt(value['rss_sum_sample_mean_bytes']/2**20 if value['rss_sum_sample_mean_bytes'] is not None else None)} / {fmt(value['rss_sum_sample_peak_bytes']/2**20 if value['rss_sum_sample_peak_bytes'] is not None else None)} | {fmt(value['observed_cpu_delta_sum_seconds'],6)} | {value['cpu_delta_measured_identities']}/{value['identities']} |")
lines += ['', f"control资源{resources['samples']}样本、跨度{resources['observed_span_seconds']:.6f}秒（包含准备/导出/drain）；最低available RAM {resources['minimum_available_memory_bytes']/2**30:.3f}GiB、盘空闲{resources['minimum_volume_free_bytes']/2**30:.3f}GiB；库存错误0。闭合后batch+nc实际分配{role_final['window_with_dependencies']['allocated_bytes']}B，final-role resource门passed。CPU按PID+creation样本末−初累计；RSS按role采样求和，非物理唯一内存/连续峰值。client角色含未单列后代；GPU遥测null。", '',
    f"treatment尾样本31.032秒：available RAM {stop['available_memory_bytes']}B、盘空闲{stop['volume_free_bytes']}B、aggregate {stop['aggregate_evidence_bytes']}B低于25769803776早线，但sole FileNotFoundError命中Qdrant WAL `.atomicwritexy6kKb`，evidence_bytes=null；完整库存不可证，严格停止正确保留。最后Mock completed_total={stop.get('mock_completed_total')}只是该次单poll事实，非客户端完整请求数。未读取或补齐treatment以追认配对；两套共10自有服务均已关闭，semantic_drained仍unverified。", '',
    '## 冻结来源与范围', '',
    f"candidate16 SHA `{sha(candidate_path)}`；runtime binary `{sha(binary)}`；source30及build前后map逐hash一致；旧controller `{sha(ROOT/'controller-review.json')}` 和原scripts仍一致。control实际timeout2ms、model pool4、profile queue1024、vector32；metrics accept/latency开启，普通tenant只有scalar。config仅报告hash，不复制key。", '',
    f"input SHA `{protocol['input_sha256']}`；labels SHA `{protocol['labels_sha256']}`。same first8192原字节、NEW/REPEAT各4096。源模型输入/缓存策略/阈值未在本轮分析改动。", '',
    '主要证据：'+', '.join(f'[{p.name}](<{p.as_posix()}>)' for p in (summary_path, linked_path, native_path, independent_path, ROOT/'failure-audit.json', ROOT/'checkpoint.json', ROOT/'protocol.json')), '',
    '下一步仅可依据完整control选择离线假设或最小受控比较；本轮不授权重派，未作2→8收益、目标达标或根因已证声明。']
details_path = ROOT / 'DETAILS.md'
with details_path.open('x', encoding='utf-8') as stream:
    stream.write('\n'.join(lines)+'\n')

# Recheck all original bytes after analysis; never rewrite original receipts/windows.
for item in originals:
    path = Path(item['path'])
    assert path.stat().st_size == item['bytes'] and sha(path) == item['sha256']
review = {
    'schema': 'independent_acquire003_failure_control_only_review_v1',
    'at_utc': datetime.now(timezone.utc).isoformat(),
    'accepted': False, 'pair_accepted': False, 'performance_comparison_permitted': False,
    'complete_control_diagnostic_evidence_valid': True,
    'original_state': {'checkpoint': 'incomplete', 'completed_windows': 1, 'expected_windows': 2, 'treatment': 'failed_exit1_resource_inventory_stop_31.032s'},
    'failure_classification': 'Resource inventory incomplete due sole disappearing Qdrant WAL atomic temporary child; no RAM/disk/aggregate threshold exceed proven; original strict stop retained.',
    'failure_audit': bound(audit_path), 'checkpoint': bound(ROOT/'checkpoint.json'),
    'protocol': bound(ROOT/'protocol.json'), 'controller': bound(ROOT/'controller-review.json'),
    'original_file_count': audit['original_file_count'], 'original_logical_bytes': audit['original_logical_bytes'],
    'all_original_and_external_bindings_recomputed_before_and_after': True,
    'source_file_count': 30, 'current_source_and_build_before_after_match': True,
    'candidate': bound(candidate_path), 'build_receipt': bound(build_path), 'binary': bound(binary),
    'current_process_identity_rechecks': closure,
    'semantic_drained': 'unverified',
    'control_independent': bound(independent_path),
    'control_only_full_scalar_ID_raw_check': {'passed': summary['control_scalar_and_ID_raw_validation_passed'], 'rows': 8192, 'verifier_sha256': summary['original_verifier_sha256'], 'adaptation': summary['single_arm_adaptation'], 'analyzer': bound(BASE/'round-004/analyze-acquire003-control.py')},
    'treatment_stop': {'resource_tail': bound(treatment_batch/'resources.jsonl'), 'elapsed_seconds': stop['elapsed_seconds'], 'available_memory_bytes': stop['available_memory_bytes'], 'disk_free_bytes': stop['volume_free_bytes'], 'aggregate_bytes': stop['aggregate_evidence_bytes'], 'evidence_bytes': stop['evidence_bytes'], 'inventory_errors': stop['inventory_errors'], 'client_complete_count': None},
    'ledger': bound(ledger_path), 'charged_seconds': 32012, 'current500_refunded': False, 'formal_complete': 0, 'formal_hold': 14640,
    'outputs': [bound(path) for path in (summary_path, linked_path, details_path)],
    'original_native_metric_objects_preserved': 62,
    'limits': compact['limitations'], 'no_services_tests_Go_pressure_or_source_changes': True,
    'summary_script': bound(Path(__file__)),
}
review_path = ROOT/'independent-failure-review.json'
save(review_path, review)
print(json.dumps({'review_sha256': sha(review_path), 'summary_sha256': sha(summary_path), 'linked_sha256': sha(linked_path), 'details_sha256': sha(details_path), 'public_report_bytes': sum(p.stat().st_size for p in (summary_path, linked_path, details_path, review_path)), 'pair_accepted': False, 'complete_control_valid': True}, ensure_ascii=True))
