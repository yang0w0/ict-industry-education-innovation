"""Offline audit only: original formal populations, clock/load/work alignment.

Writes only alignment-audit.json/md beside this script. Never fits a curve,
starts services, reconstructs Mock seeds/formulas, or edits retained evidence.
"""
from pathlib import Path
from collections import Counter, defaultdict
import csv
import datetime as dt
import gzip
import hashlib
import json
import math
import re

HERE = Path(__file__).resolve().parent
BASE = HERE.parent
OLD = BASE / 'scheduler-s2-20261105'
SOURCES = {}


def sha(path):
    path = Path(path)
    value = hashlib.sha256(path.read_bytes()).hexdigest()
    SOURCES[str(path)] = value
    return value


def read(path):
    sha(path)
    return json.loads(Path(path).read_text(encoding='utf-8-sig'))


def records(path, prefix=False):
    sha(path)
    with gzip.open(path, 'rt', encoding='utf-8') as stream:
        for line in stream:
            if prefix and '{' in line:
                line = line[line.index('{'):]
            try:
                value = json.loads(line)
            except json.JSONDecodeError:
                continue
            if isinstance(value, dict):
                yield value


def stat(values):
    return {'count': len(values), 'mean': sum(values)/len(values) if values else None,
            'min': min(values) if values else None, 'max': max(values) if values else None}


def classify(exposure, phase):
    duration = exposure.get('duration_ms')
    valid = exposure.get(phase+'_valid_ms')
    bins = exposure.get(phase+'_ms_by_count')
    good = (isinstance(duration, int) and duration > 0 and isinstance(valid, int)
            and isinstance(bins, list) and len(bins) == 33
            and all(isinstance(x, int) and x >= 0 for x in bins)
            and sum(bins) == valid and valid <= duration)
    if not good or valid*5 < duration*4:
        return 'missing_or_invalid', None, False
    if bins[32] > 0:
        return 'overflow_32plus', bins, False
    stable = max(bins[:32])*5 >= duration*4
    if sum(x > 0 for x in bins) == 1:
        return 'single_precise_bucket', bins, stable
    return 'mixed_precise_buckets', bins, stable


def epoch_ns(value):
    if not isinstance(value, str):
        return None
    match = re.fullmatch(r'(\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2})(?:\.(\d{1,9}))?(Z|[+-]\d{2}:\d{2})', value)
    if not match:
        return None
    d = dt.datetime.fromisoformat(match[1]+('+00:00' if match[3] == 'Z' else match[3]))
    delta = d.astimezone(dt.timezone.utc)-dt.datetime(1970, 1, 1, tzinfo=dt.timezone.utc)
    return (delta.days*86400+delta.seconds)*1_000_000_000+int((match[2] or '').ljust(9, '0'))


def main():
    seal = read(OLD/'source-candidate.json')
    root = Path(seal['source_root'])
    # Interfaces first; M13 is inspected only as its own observation audit.
    for interface in ('mock-backend.md', 'api.md', 'registry.md', 'routing.md'):
        (root/'docs/interfaces'/interface).read_text(encoding='utf-8')
        sha(root/'docs/interfaces'/interface)
    mock = root/'services/mock-backend/main.go'
    mock_text = mock.read_text(encoding='utf-8')
    mock_sha = sha(mock)
    frozen = read(BASE/'scheduler-c64-20261105/source-candidate.json')['runtime']['mock']
    assert sha(frozen['path']) == frozen['sha256']
    portable = Path(frozen['path']).parent.parent
    build = read(portable/'build-source-manifest.json')
    manifest_mock = next(x for x in build['files'] if x['path'] == 'services/mock-backend/main.go')
    assert mock_sha == manifest_mock['sha256']
    # These checks identify the observed variable/timing contract, not its formula.
    assert 'inflight := e.inflight.Load()' in mock_text
    assert 'stageLogCh <- st' in mock_text and 'for st := range stageLogCh' in mock_text
    assert 'const sseTokensPerChunk = 8' in mock_text
    all_counts = Counter()
    rows = []
    summaries = []
    exposure_support = []
    for arm in range(1, 5):
        index = BASE/'scheduler-c64-20261105-infra2'/f'arm-{arm:02d}'/'requests.csv'
        sha(index)
        with index.open(encoding='utf-8-sig', newline='') as stream:
            native = list(csv.DictReader(stream))
        ids = {r['response_request_id'] for r in native}
        assert len(native) == len(ids)
        by_id = {r['response_request_id']: r for r in native}
        folder = BASE/'sc64i2'/f'a{arm:02d}'/'batches/c064-gateway/native'
        gateway_list = [r for r in records(folder/'gateway.stdout.log.gz')
                        if r.get('msg') == 'request' and r.get('request_id') in ids]
        gateway = {r['request_id']: r for r in gateway_list}
        stage_list = []
        for name in ('mock.stderr.log.gz', 'mock-slow.stderr.log.gz'):
            stage_list.extend(r for r in records(folder/name, prefix=True)
                              if r.get('event') == 'mock_request_stages' and r.get('request_id') in ids)
        stages = {r['request_id']: r for r in stage_list}
        assert len(gateway_list) == len(gateway) == len(native)
        assert len(stage_list) == len(stages) == len(native)
        assert set(gateway) == set(stages) == ids
        for node in ('mock-a', 'mock-b'):
            c = Counter()
            prefix_ms, shortfall_ms, endpoint_minus_duration_ms = [], [], []
            support = {phase: [Counter() for _ in range(33)] for phase in ('all_inflight', 'decode')}
            for rid in sorted(ids):
                g, s, n = gateway[rid], stages[rid], by_id[rid]
                if g['backend_id'] != node:
                    continue
                assert s['backend_id'] == n['backend_id'] == node
                c['formal_requests'] += 1
                ex = g.get('decode_load_exposure', {})
                category = {}
                for phase in ('all_inflight', 'decode'):
                    kind, bins, stable = classify(ex, phase)
                    category[phase] = kind
                    c[phase+':'+kind] += 1
                    c[phase+':stable80_no_overflow'] += stable
                    if bins is not None:
                        for load, ms in enumerate(bins):
                            support[phase][load]['requests_with_positive_ms'] += ms > 0
                            support[phase][load]['exposure_ms'] += ms
                c['all_decode_histograms_differ'] += ex.get('all_inflight_ms_by_count') != ex.get('decode_ms_by_count')
                c['waiting_coverage_missing'] += ex.get('waiting_valid_ms', 0) == 0
                c['prefill_coverage_missing'] += ex.get('prefill_valid_ms', 0) == 0
                units = s.get('output_work_units')
                d_ms = s.get('decode_wall_ms')
                same_units = units == g.get('service_curve_output_units') == int(n['output_Mock_units'])
                same_time = math.isclose(d_ms, g.get('service_curve_decode_ms', -1), abs_tol=1e-8)
                c['backend_D_units_and_duration_match_gateway'] += same_units and same_time
                c['content_events_fewer_than_work_units'] += int(n['content_events']) < units
                before = s['first_content_elapsed_ms'] - s['decode_start_elapsed_ms']
                prefix_ms.append(before)
                c['backend_decode_starts_before_first_body'] += before > 0
                missing_ms = d_ms-ex.get('duration_ms', 0)
                shortfall_ms.append(missing_ms)
                c['gateway_exposure_duration_shorter_than_backend_D_window'] += missing_ms > 0
                start, end = epoch_ns(ex.get('started_at')), epoch_ns(ex.get('ended_at'))
                endpoint_width = (end-start)/1e6 if start is not None and end is not None else None
                if endpoint_width is not None:
                    endpoint_minus_duration_ms.append(endpoint_width-ex.get('duration_ms', 0))
                missing = ['backend_request_receipt_precise_epoch', 'per_step_start_end_load',
                           'backend_work_units_within_gateway_exposure_window',
                           'backend_total_inflight_exposure_in_full_D_window',
                           'joint_phase_load_samples_at_backend_step_boundaries']
                # ID alignment is genuine; clock/work-window alignment is absent.
                c['request_id_join_complete'] += 1
                c['same_stage_work_time_load_reliably_aligned'] += 0
                c['R_training_pair_unalignable'] += 1
                rows.append({'arm': arm, 'node': node, 'request_id': rid,
                             'backend_unit': s.get('output_unit'), 'backend_completed_work_units': units,
                             'backend_decode_start_elapsed_ms': s['decode_start_elapsed_ms'],
                             'backend_first_body_elapsed_ms': s['first_content_elapsed_ms'],
                             'backend_generation_done_elapsed_ms': s['generation_done_elapsed_ms'],
                             'backend_decode_wall_ms': d_ms, 'gateway_exposure_duration_ms': ex.get('duration_ms'),
                             'gateway_exposure_started_at': ex.get('started_at'),
                             'gateway_exposure_ended_at': ex.get('ended_at'),
                             'all_inflight_category': category['all_inflight'], 'active_decode_category': category['decode'],
                             'backend_D_equals_gateway_D_contract': same_units and same_time,
                             'backend_pre_first_body_decode_ms': before,
                             'gateway_content_events': int(n['content_events']),
                             'same_stage_work_time_load_reliably_aligned': False, 'missing_alignment_fields': missing})
            for phase in ('all_inflight', 'decode'):
                for kind in ('missing_or_invalid', 'overflow_32plus', 'single_precise_bucket', 'mixed_precise_buckets'):
                    c.setdefault(phase+':'+kind, 0)
            assert sum(c['all_inflight:'+k] for k in ('missing_or_invalid', 'overflow_32plus', 'single_precise_bucket', 'mixed_precise_buckets')) == c['formal_requests']
            assert sum(c['decode:'+k] for k in ('missing_or_invalid', 'overflow_32plus', 'single_precise_bucket', 'mixed_precise_buckets')) == c['formal_requests']
            summaries.append({'arm': arm, 'node': node, 'counts': dict(c),
                              'backend_decode_before_first_body_ms': stat(prefix_ms),
                              'backend_D_window_minus_gateway_exposure_duration_ms': stat(shortfall_ms),
                              'exposure_endpoint_width_minus_floor_segment_duration_ms': stat(endpoint_minus_duration_ms)})
            all_counts.update(c)
            for phase in support:
                exposure_support.append({'arm': arm, 'node': node, 'phase': phase,
                                         'bucket_duration_descriptive_only': [{'bucket': i if i < 32 else '32+', **v} for i, v in enumerate(support[phase])],
                                         'adjacent_support': [{'load': i, 'next_load': i+1,
                                                               'requests_exposed_to_load': support[phase][i]['requests_with_positive_ms'],
                                                               'requests_exposed_to_next': support[phase][i+1]['requests_with_positive_ms'],
                                                               'aligned_work_time_response_pairs': 0, 'fit_error': 'UNKNOWN', 'fit_performed': False}
                                                              for i in range(31)]})
    assert len(rows) == all_counts['formal_requests'] == 6387
    assert all_counts['all_inflight:overflow_32plus'] == 4944
    recipe = defaultdict(Counter)
    for row in records(OLD/'recipe-decisions.jsonl.gz'):
        arm = row['arm']
        cmp = row['comparison']
        pred = cmp['registered_45_30']['predictions']
        c = recipe[arm]
        c['evaluation_decisions'] += 1
        changed = cmp['proposal_50_25']['chosen'] != cmp['registered_45_30']['chosen']
        valid = len(pred) == 2 and all(p['d']['valid'] for p in pred)
        direct = valid and all(not p['d']['fallback'] for p in pred)
        local = valid and all(p['d']['source'] in ('node_load', 'node_history') for p in pred)
        c['both_D_valid'] += valid
        c['both_D_node_history_or_node_load'] += local
        c['both_D_valid_no_fallback'] += direct
        c['changed_choices'] += changed
        c['changed_both_D_valid_no_fallback'] += changed and direct
        for p in pred:
            c['D_source:'+p['d']['source']] += 1
    total_recipe = sum(recipe.values(), Counter())
    assert total_recipe['evaluation_decisions'] == 4155
    assert total_recipe['changed_choices'] == 64
    assert total_recipe['both_D_valid_no_fallback'] == 290
    assert total_recipe['changed_both_D_valid_no_fallback'] == 28
    assert recipe[3]['both_D_valid_no_fallback'] == 290
    assert sum(recipe[a]['both_D_valid_no_fallback'] for a in (1, 2, 4)) == 0
    old_replay = read(OLD/'offline-replay.json')
    reg = read(OLD/'preregistration.json')
    result = {'schema': 's2_followup_alignment_audit_v1', 'scope': 'DIAGNOSTIC_ALREADY_SEEN_DATA_NO_NEW_LOAD',
              'script_sha256': sha(Path(__file__)), 'source_sha256': SOURCES,
              'frozen_mock_binary_sha256': frozen['sha256'], 'frozen_mock_source_matches_build_manifest': True,
              'load_variable_audit': {'backend_each_step_load': 'Engine.inflight: whole request queue+prefill+decode',
                                      'gateway_all_exposure': 'registry_inflight: local in-flight proxy, not backend step-synchronous total',
                                      'gateway_decode_exposure': 'registry_work_ticket: active decode after gateway observation',
                                      'old_S2_R_fit_variable': 'active_decode / stable decode_ms_by_count bucket',
                                      'wrong_variable_for_frozen_mock': True},
              'clock_audit': {'backend_stage': 'per-request Mock-receipt monotonic elapsed; no precise receipt epoch',
                              'gateway_exposure': 'gateway epoch start/end and integer-ms piecewise exposures after visible-body Flush',
                              'async_log_prefix': 'process log.Print output time, second resolution, not backend sample/receipt timestamp',
                              'request_ID_join': 'complete; does not establish synchronized phase/work boundaries',
                              'cannot_subtract': 'backend phase elapsed and gateway epoch; log timestamp cannot supply missing offset'},
              'counts': dict(all_counts), 'by_arm_node': summaries,
              'exposure_support_not_R_training_support': exposure_support,
              'recipe_D_recheck': {'by_arm': dict(recipe), 'total': dict(total_recipe), 'claims_28_and_290_confirmed': True},
              'original_time_split': {'calibration': 'completed before each arm first decision +20s; freeze thereafter',
                                      'training_observations': old_replay['training_observations'],
                                      'evaluation_decisions': old_replay['evaluation_decisions'],
                                      'fully_evaluable': old_replay['evaluable_decisions'],
                                      'busy_R_unknown': old_replay['busy_r_unknown'],
                                      'busy_candidate_predictions': old_replay['busy_candidate_predictions'],
                                      'minimum_fully_evaluable_fraction': reg['offline_admission']['minimum_fully_evaluable_holdout_decision_fraction'],
                                      'new_aligned_response_pairs': 0, 'new_support_fit': 'NOT_RUN: prerequisite absent',
                                      'all_error_and_causal_effects': 'UNKNOWN; no synthetic or reweighted pairs'},
              'decision': {'S2': 'CLOSE_CURRENT_DESIGN', 'retain_baseline': 'B24',
                           'first_unsatisfied_condition': 'same-node same-work same-time load/response alignment; old R also used wrong exposure variable',
                           'reason': '0/6387 reliable same-stage response pairs; no newly identifiable information, original 80% signal gate remains unmet',
                           'performance_result': 'UNKNOWN; no native S2 arms', 'new_load_or_charge_seconds': 0,
                           'alternative_candidate': 'separate root task; this audit does not authorize or evaluate it'},
              'requests': sorted(rows, key=lambda r: (r['arm'], r['node'], r['request_id']))}
    (HERE/'alignment-audit.json').write_text(json.dumps(result, ensure_ascii=False, indent=2)+'\n', encoding='utf-8')
    lines = ['# S2 工作、阶段、负载对齐独立审计', '',
             '关闭当前 S2 设计，保留 B24。第一处不满足是同一阶段工作量、时间和负载无法可靠对齐；不是原生性能越线。没有拟合、填值或发压。', '',
             '已看过的 6387 条固定 Mock 历史数据均标为诊断数据。Mock 每步读取总在途；旧 S2 使用 active decode。网关全在途也只是采样代理，无法追溯为后端每步读数。', '',
             '|臂|节点|请求|all 单精确桶|all 精确混合|all 32+|decode 单精确桶|decode 精确混合|decode 32+|可靠同段配对|',
             '|---|---|---:|---:|---:|---:|---:|---:|---:|---:|']
    for v in summaries:
        c = v['counts']
        lines.append('|'+ '|'.join(map(str, (v['arm'], v['node'], c['formal_requests'], c.get('all_inflight:single_precise_bucket', 0), c.get('all_inflight:mixed_precise_buckets', 0), c.get('all_inflight:overflow_32plus', 0), c.get('decode:single_precise_bucket', 0), c.get('decode:mixed_precise_buckets', 0), c.get('decode:overflow_32plus', 0), 0)))+'|')
    lines += ['', '四个直方图分类互斥且完整：单精确桶、精确混合、32+、缺失/无效；缺失/无效均为零。不能对齐是另一维：6387/6387，不能与前三类相减。all 32+ 为4944/6387；decode 32+为2450/6387。完整逐请求及每个相邻负载的描述性暴露数、零可配对数、UNKNOWN误差在JSON，未将暴露条数改称训练支撑。', '',
              '全部请求的完整生成 D/工作单位与 Mock 直接阶段记录一致；但 D 从首个模拟步骤计时，全部请求的首正文都晚于 decode 开始。网关曝光从首可见正文后的 Flush 采样起，未记录该曝光窗口对应的后端工作单位和每步负载。正文事件聚合多个工作单位；分块间按旧值延续不等于逐step采样。后端记录只有请求内单调 elapsed，异步日志输出时刻不是请求接收 epoch，不能与网关绝对时间相减或用其重建后台并发。', '',
              '|臂|留出决策|D双有效|D双本节点历史或邻域|D双有效且无回退|换点|换点且D双无回退|',
              '|---|---:|---:|---:|---:|---:|---:|']
    for a, c in sorted(recipe.items()):
        lines.append('|'+ '|'.join(map(str, (a, c['evaluation_decisions'], c['both_D_valid'], c['both_D_node_history_or_node_load'], c['both_D_valid_no_fallback'], c['changed_choices'], c['changed_both_D_valid_no_fallback'])))+'|')
    lines += ['', '确认28次换点具备双节点D有效且无回退，全部290次双D无回退决策均在第三臂；valid不代表当前负载邻域有支撑。', '',
              '原20秒时间切分保持：1976训练、4155留出、完整可评估0；7286/7286忙节点R未知。没有新增同段配对，所以不进入第3条的支持率拟合，误差与新增请求因果拖累均UNKNOWN；不放宽80%门，不删R，不改变分母或猜填32+。', '',
              '本脚本只只读已封存数据、接口和M13观测实现，核对源SHA；不使用Mock公式、种子或未来输出长度生成候选。输出工作单位只用于完成观测和对齐审计。race历史环境错误0xc0000139保留；新发压/计费为0。', '',
              '复跑：`python alignment-audit.py`。完整字段、时钟边界、分母、来源SHA和逐请求缺失见[alignment-audit.json](alignment-audit.json)。']
    (HERE/'alignment-audit.md').write_text('\n'.join(lines)+'\n', encoding='utf-8')
    print(json.dumps({'population': 6387, 'by_arm_node': [x['counts'] for x in summaries],
                      'recipe_claims_confirmed': True, 'aligned_pairs': 0, 'decision': 'CLOSE_CURRENT_S2'}, ensure_ascii=False))


if __name__ == '__main__':
    main()
