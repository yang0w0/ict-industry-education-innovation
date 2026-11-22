"""Read-only S1 choice audit. Never regenerate RNG draws or run services."""
import collections
import csv
import datetime as dt
import gzip
import hashlib
import json
import math
import re
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
BASE = HERE.parent
OLD = BASE / 'scheduler-c64-20261105-infra2'
SEAL = BASE / 'scheduler-c64-20261105/source-candidate.json'
PARTS = ('gpu', 'concurrency', 'ewma_ttft', 'queue', 'context', 'affinity',
         'ewma_tpot', 'decode_queue', 'decode_tokens', 'long_request')


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def read(path):
    return json.loads(path.read_text('utf-8-sig'))


def timestamp_ns(value):
    match = re.fullmatch(r'(\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2})(?:\.(\d{1,9}))?(Z|[+-]\d{2}:\d{2})', value)
    assert match, 'missing or invalid RFC3339 timestamp'
    whole = dt.datetime.fromisoformat(match[1] + ('+00:00' if match[3] == 'Z' else match[3]))
    delta = whole.astimezone(dt.timezone.utc) - dt.datetime(1970, 1, 1, tzinfo=dt.timezone.utc)
    return (delta.days * 86400 + delta.seconds) * 1_000_000_000 + int((match[2] or '').ljust(9, '0'))


def rows(path):
    with gzip.open(path, 'rt', encoding='utf-8') as stream:
        for line in stream:
            try:
                value = json.loads(line[line.index('{'):])
            except (ValueError, json.JSONDecodeError):
                continue
            if isinstance(value, dict):
                yield value


def lottery(costs, epsilon):
    best = min(costs.values())
    weights = {node: epsilon - (cost - best) + 1e-9
               for node, cost in costs.items() if cost - best <= epsilon}
    total = sum(weights.values())
    return best, {node: weights.get(node, 0) / total for node in costs}, list(weights)


def streaks(records):
    runs = []
    for row in records:
        if not runs or runs[-1]['backend_id'] != row['actual_selected_backend']:
            runs.append({'backend_id': row['actual_selected_backend'], 'requests': 0,
                         'first_request_id': row['request_id'], 'first_at_ns': row['decision_completed_unix_ns']})
        run = runs[-1]
        run['requests'] += 1
        run['last_request_id'] = row['request_id']
        run['last_at_ns'] = row['decision_completed_unix_ns']
    for run in runs:
        run['span_ms'] = (run['last_at_ns'] - run['first_at_ns']) / 1e6
    return runs


def nullable_signal(fields, node, key):
    field = fields.get(node, {}).get(key)
    return field['value'] if field and field.get('valid') is True else None


def arm(index):
    directory = OLD / f'arm-{index:02d}'
    native = BASE / f'sc64i2/a{index:02d}/batches/c064-gateway/native'
    paths = [directory / name for name in ('requests.csv', 'switch-decisions.jsonl.gz',
                                         'switch-boundaries.jsonl.gz', 'switch-summary.json')]
    paths += [native / name for name in ('gateway.stdout.log.gz', 'gateway-config-redacted.json')]
    with paths[0].open(encoding='utf-8-sig', newline='') as stream:
        requests = {row['response_request_id']: row for row in csv.DictReader(stream)}
    original = list(rows(paths[1]))
    boundaries = list(rows(paths[2]))
    old_summary = read(paths[3])
    logs = {}
    for row in rows(paths[4]):
        rid = row.get('request_id')
        if row.get('msg') == 'request' and rid in requests:
            assert rid not in logs, 'duplicate raw access log'
            logs[rid] = row
    assert set(logs) == set(requests) == {row['request_id'] for row in original}
    assert len(original) == len(requests)
    cfg = read(paths[5])['routing']
    epsilon = cfg['tie_epsilon']
    weight_sum = sum(value for key, value in cfg['weights'].items() if key != 'prefix_affinity')
    assert epsilon == .02 and weight_sum == 1.3 and cfg.get('hysteresis_bonus') == 0
    assert not cfg.get('fair_share', {}).get('enabled', False)
    assert not cfg.get('prediction_guard', {}).get('enabled', False)
    assert cfg.get('strategy', 'weighted_cost') == 'weighted_cost'
    counts = collections.Counter()
    delta_counts = collections.defaultdict(collections.Counter)
    output = []
    for sequence, derived in enumerate(original):
        rid = derived['request_id']
        raw = logs[rid]
        evidence = raw['route_decision_evidence']
        assert len(evidence) == 1
        evidence = evidence[0]
        selected = raw['backend_id']
        assert selected == evidence['selected_backend'] == derived['selected_backend'] == requests[rid]['backend_id']
        assert evidence['decision_backend_matches_scheduler_choice'] is True
        assert raw['status'] == 200 and len(raw['gateway_observation']['attempts']) == 1
        fields = collections.defaultdict(dict)
        for field in evidence['fields']:
            assert field['field'] not in fields[field['candidate_backend_id']]
            fields[field['candidate_backend_id']][field['field']] = field
        scores = evidence['candidate_scores']
        costs = {score['backend_id']: score['cost'] for score in scores}
        assert len(costs) == len(scores) == 2
        best, probabilities, support = lottery(costs, epsilon)
        assert set(support) == set(derived['tie_eligible_nodes'])
        strategy = raw['route_strategy']
        assert strategy == derived['actual_strategy']
        rule = 'tie_break_weighted_random' if len(support) > 1 else 'lowest_cost'
        assert strategy == rule
        chosen_in_support = selected in support
        assert chosen_in_support
        minimum_nodes = [node for node, cost in costs.items() if abs(cost - best) < 1e-12]
        assert minimum_nodes == derived['score_minimum_nodes']
        assert sum(score.get('selected_by_scheduler') is True for score in scores) == 1
        assert next(score['backend_id'] for score in scores if score.get('selected_by_scheduler')) == selected
        reserve_rejections = [r for r in evidence['rejected_candidates'] if r.get('stage') == 'reserve']
        candidates = {}
        for score in scores:
            node = score['backend_id']
            old_candidate = derived['candidates'][node]
            assert score['cost'] == old_candidate['cost']
            parts = score['contributions']
            normalized = sum(parts[name] for name in PARTS) / weight_sum + parts['error_penalty']
            adjustment = score['cost'] - normalized
            assert abs(adjustment - old_candidate['post_normalization_adjustment_residual']) < 1e-12
            assert -.02 - 1e-12 <= adjustment <= 1e-12
            assert abs(probabilities[node] - old_candidate['tie_weight_probability_if_random_rule_applies']) < 1e-12
            raw_load = nullable_signal(fields, node, 'gateway_concurrency')
            effective = nullable_signal(fields, node, 'effective_inflight')
            delta = effective - raw_load if raw_load is not None and effective is not None else None
            assert delta == old_candidate['derived_uncommitted_reservation_difference']
            delta_counts[node][str(delta)] += 1
            counts['candidate_exploration_adjustment_nonzero'] += adjustment < -1e-10
            candidates[node] = {
                'cost': score['cost'], 'raw_contributions': parts,
                'weighted_base_plus_error': normalized, 'exploration_adjustment_residual': adjustment,
                'exploration_source_consistency': 'range_and_frozen_source_consistent;exact_scoring_idle_time_unobserved',
                'tie_probability': probabilities[node], 'raw_gateway_inflight': raw_load,
                'effective_inflight': effective, 'active_decode': nullable_signal(fields, node, 'active_decode'),
                'concurrency_scale': nullable_signal(fields, node, 'concurrency_scale'),
                'derived_nonatomic_reservation_difference': delta,
                'reservation_difference_is_atomic_snapshot': False,
                'ttft_history': fields[node].get('ewma_ttft_ms'),
                'tpot_history': fields[node].get('effective_tpot_ms'),
            }
        decision_ns = raw['handler_enter_unix_ns'] + round(raw['gateway_decision_completed_elapsed_ms'] * 1e6)
        assert decision_ns == derived['decision_completed_unix_ns_derived']
        completion_ns = timestamp_ns(raw['ts'])
        assert completion_ns > decision_ns
        t_ms = raw['first_visible_ttft_ns'] / 1e6 - raw['gateway_decision_completed_elapsed_ms']
        observation = {'t_ms': t_ms, 'd_ms': raw['service_curve_tpot_ms'],
                       't_valid': t_ms > 0 and raw['backend_generation_complete'] is True,
                       'd_valid': raw['service_curve_tpot_valid'] is True and raw['backend_generation_complete'] is True,
                       'source': raw['service_curve_tpot_source'], 'unit': raw['service_curve_tpot_unit']}
        assert observation['t_valid'] and observation['d_valid'] and observation['unit'] == 'ms/mock_output_work_unit'
        record = {
            'request_id': rid, 'arm': index, 'label_id': derived['label_id'],
            'actual_selected_backend': selected, 'actual_choice_status': 'OBSERVED_AND_CORRELATED',
            'known_observed_choice': True, 'chosen_in_probability_support': chosen_in_support,
            'exact_rng_reexecution_unknown': len(support) > 1,
            'atomic_reservation_reexecution_unknown': True,
            'actual_strategy': strategy, 'actual_reason': raw.get('route_explain'),
            'original_sequence_index': sequence, 'decision_completed_unix_ns': decision_ns,
            'completion_unix_ns': completion_ns, 'observation': observation,
            'decision_started_unix_ns': derived['decision_started_unix_ns_derived'],
            'dispatch_unix_ns': derived['dispatch_unix_ns'], 'decision_precision_ns': 1000,
            'decision_snapshot_timestamp': evidence['decision_timestamp'],
            'prompt_tokens': raw['estimated_prompt_tokens'], 'expected_output': raw['expected_output_tokens'],
            'candidates': candidates, 'cost_minimum_nodes': minimum_nodes,
            'tie_support': support, 'chosen_in_support': chosen_in_support,
            'preference_reconstruction': 'DETERMINISTIC_SINGLE_SUPPORT' if len(support) == 1 else 'STOCHASTIC_SUPPORT_ONLY',
            'exact_random_replay_status': 'NOT_REQUIRED' if len(support) == 1 else 'UNKNOWN',
            'exact_full_atomic_replay_status': 'UNKNOWN',
            'atomic_reservation_evidence_status': 'dispatch_confirmed;lock_time_snapshot_and_lease_ID_unobserved',
            'recorded_reserve_rejections': reserve_rejections,
            'screening_baseline_choice': selected,
        }
        output.append(record)
        counts['decisions'] += 1
        counts['actual_choices_observed'] += 1
        counts['chosen_within_support'] += chosen_in_support
        counts['deterministic_preferences'] += len(support) == 1
        counts['stochastic_preferences_exact_RNG_unknown'] += len(support) > 1
        counts['actual_chosen_differs_from_cost_argmin'] += selected not in minimum_nodes
        counts['recorded_reserve_rejections'] += len(reserve_rejections)
    key = lambda row: (row['decision_completed_unix_ns'], row['dispatch_unix_ns'] or 0, row['request_id'])
    assert output == sorted(output, key=key)
    by_id = {row['request_id']: row for row in output}
    expected_boundaries = []
    for before, after in zip(output, output[1:]):
        switched = before['actual_selected_backend'] != after['actual_selected_backend']
        min_switched = before['cost_minimum_nodes'] != after['cost_minimum_nodes']
        counts['selected_switches'] += switched
        counts['minimum_score_switches'] += min_switched
        counts['adjacent_selection_intervals_overlap_or_touch'] += after['decision_started_unix_ns'] <= before['decision_completed_unix_ns']
        if switched or min_switched:
            expected_boundaries.append((before['request_id'], after['request_id'], switched, min_switched))
    actual_boundaries = [(b['before_request_id'], b['after_request_id'], b['selected_node_changed'], b['score_minimum_changed']) for b in boundaries]
    assert actual_boundaries == expected_boundaries
    assert counts['selected_switches'] == old_summary['selected_switches']
    assert counts['minimum_score_switches'] == old_summary['minimum_score_switches']
    counts['same_completion_timestamp_extra'] = len(output) - len({r['decision_completed_unix_ns'] for r in output})
    runs = streaks(output)
    longest = max(runs, key=lambda row: row['requests'])
    assert longest['requests'] == old_summary['longest_decision_runs'][0]['requests']
    counts['atomic_reservation_exact_replay_unknown'] = len(output)
    return {
        'arm': index, 'summary': dict(counts),
        'first_decision_ns': output[0]['decision_completed_unix_ns'],
        'node_counts': dict(collections.Counter(row['actual_selected_backend'] for row in output)),
        'longest_runs_by_node': {node: max((run for run in runs if run['backend_id'] == node), key=lambda row: row['requests'])
                                 for node in ('mock-a', 'mock-b')},
        'reservation_difference_distributions': {node: dict(counter) for node, counter in delta_counts.items()},
        'boundary_reference_validation': {'count': len(boundaries), 'all_references_and_flags_match': True,
                                          'max_recorded_contribution_closure_error': max(abs(b['change_decomposition_error']) for b in boundaries)},
        'sources': {str(p.relative_to(BASE)).replace('\\', '/'): sha(p) for p in paths},
        'records': output,
    }


def main():
    seal = read(SEAL)
    source = Path(seal['source_root']) / 'internal/routing/scheduler.go'
    assert sha(source) == seal['candidate_source_files']['internal/routing/scheduler.go']
    arms = [arm(index) for index in (2, 3)]
    result = {
        'schema': 's1_actual_choice_reconstruction_v1', 'status': 'PASS_WITH_EXPLICIT_UNKNOWNS',
        'purpose': 'preserve_actual_historical_choice_and_verify_support;not_counterfactual_performance',
        'source_identity': {'seal': str(SEAL.relative_to(BASE)).replace('\\', '/'), 'seal_sha256': sha(SEAL),
                            'scheduler_sha256': sha(source), 'script_sha256': sha(Path(__file__).resolve())},
        'frozen_source_rules': {'tie_epsilon': .02,
            'lottery_weight': 'epsilon-(cost-mincost)+1e-9;no_static_node_weight',
            'cost': 'sum(ten_weighted_contributions)/sum_weights_excluding_affinity+error_penalty+exploration_adjustment',
            'exploration': 'default_bonus_0.02;5s_grace;15s_linear_window;residual_not_RNG_or_exact_idle_time',
            'random_state': 'NewScheduler_seeds_math/rand_with_time.Now().UnixNano();seed_and_draws_not_recorded',
            'atomic_order': 'try_preference_then_remaining_cost_order;successful_chosen_confirmed_but_live_lock_snapshot_missing'},
        'limits': ['actual choices are observed for every record; random replay is UNKNOWN without seed/state/draw order',
                   'no global Pick sequence; equal or overlapping selection intervals keep order uncertain',
                   'effective minus raw concurrency is a non-atomic difference, not exact pending reservation count',
                   'screening must use actual_selected_backend, never cost argmin',
                   'single-support preference reconstruction does not prove full atomic lifecycle replay'],
        'arms': arms,
    }
    (HERE / 'reconstruction.json').write_text(json.dumps(result, ensure_ascii=True, indent=2) + '\n', encoding='utf-8')
    lines = ['# S1 实际选点重建审计', '',
             '实际选择由原 gateway 请求日志、原生 request_id 索引和 switch-decisions 三方逐条核对。保留真实轨迹；不从成本最小值替代随机抽签结果。未发压、未修改生产源。', '',
             '|臂|全部决策/实际选择已证|单支持可确定首选|多支持随机精确重放UNKNOWN|实际选择在support内|实际非argmin|切换|最长快/慢串|',
             '|---|---:|---:|---:|---:|---:|---:|---|']
    for a in arms:
        c = a['summary']; runs = a['longest_runs_by_node']
        lines.append(f"|{a['arm']}|{c['decisions']}/{c['actual_choices_observed']}|{c['deterministic_preferences']}|{c['stochastic_preferences_exact_RNG_unknown']}|{c['chosen_within_support']}|{c['actual_chosen_differs_from_cost_argmin']}|{c['selected_switches']}|{runs['mock-a']['requests']}/{runs['mock-b']['requests']}|")
    lines += ['', '同分候选支持为 cost−mincost≤0.02，条件概率由 `0.02−(cost−mincost)+1e−9` 归一得到，不乘静态节点权重。冻结源码使用时间播种 RNG，但日志没有种子、随机数或准确全局抽签顺序。因此可证明实际选择位于支持内，不能声称重跑 RNG 会复现该选择。', '',
              '归一化后的十项加权贡献、错误项及探索修正闭合；探索修正与源码允许的−0.02..0范围核对。残差不是随机数，也不能用于倒推准确空闲时间。所有 switch-boundaries 的前后 ID、切换/最低分翻转标志与记录逐项匹配。', '',
              '|臂|同完成时刻额外条目|相邻选点区间重叠/接触|原子预留精确重放UNKNOWN|记录到reserve拒绝|',
              '|---|---:|---:|---:|---:|']
    for a in arms:
        c = a['summary']
        lines.append(f"|{a['arm']}|{c['same_completion_timestamp_extra']}|{c['adjacent_selection_intervals_overlap_or_touch']}|{c['atomic_reservation_exact_replay_unknown']}|{c['recorded_reserve_rejections']}|")
    lines += ['', '原最长串和切换按原排序键（选点完成、实际dispatch、request_id）复核；它是可复核展示次序，不是准确全局 Pick 顺序。实际派发和成功响应确认选择执行过，但缺少锁内容量快照、租约 ID 及逐条登记/提交/结算事件。effective_inflight−gateway_concurrency 两侧并非同一原子时点，不能把该差当精确未提交预留。', '',
              '后续独立候选以 `reconstruction.json → arms[].records[].actual_selected_backend` 为原选择，按 arm/request_id 关联原 replay-input 的同请求预测快照；条件不足沿用该真实选择。`exact_random_replay_status=UNKNOWN` 条目可以观察原选择，但不能宣称随机机制精确重放成功。', '',
              '原始 SHA、全部逐请求记录、概率、成本、探索残差、预留差、时间和边界校验在 [reconstruction.json](reconstruction.json)。本审计没有新的客户端性能数据，S1 原先 TPOT 违约及 B24 冻结决定均不改变。']
    (HERE / 'reconstruction.md').write_text('\n'.join(lines) + '\n', encoding='utf-8')
    print(json.dumps({'status': result['status'], 'arms': [{'arm': a['arm'], **a['summary']} for a in arms]}, ensure_ascii=True))


def selftest():
    best, probabilities, support = lottery({'a': .3, 'b': .31}, .02)
    assert support == ['a', 'b'] and probabilities['a'] > probabilities['b'] > 0
    assert abs(sum(probabilities.values()) - 1) < 1e-12
    assert lottery({'a': .3, 'b': .4}, .02)[2] == ['a']
    assert lottery({'a': .3, 'b': .3}, .02)[1] == {'a': .5, 'b': .5}
    print('reconstruction selftest: PASS (unique support, stochastic support/probabilities, equal scores)')


if __name__ == '__main__':
    if sys.argv[1:] == ['--selftest']:
        selftest()
    elif sys.argv[1:]:
        raise SystemExit('usage: reconstruction.py [--selftest]')
    else:
        main()
