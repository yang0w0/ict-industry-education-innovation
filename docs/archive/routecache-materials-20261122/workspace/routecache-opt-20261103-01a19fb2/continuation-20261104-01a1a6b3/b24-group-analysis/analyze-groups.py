"""B24 fresh-pair grouped observations; read-only original evidence.

Group P99 uses the inherited verifier's nearest-rank statistics. Headline P99
continues to come from the original native/independent paired-result helpers.
"""
from pathlib import Path
import argparse
import collections
import csv
import hashlib
import importlib.util
import json
import math
import sys


def sha(path):
    with Path(path).open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def read(path):
    return json.loads(Path(path).read_text(encoding='utf-8'))


def csv_write(path, rows, fields):
    with path.open('w', newline='', encoding='utf-8-sig') as stream:
        writer = csv.DictWriter(stream, fieldnames=fields)
        writer.writeheader()
        writer.writerows({field: row.get(field) for field in fields} for row in rows)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--run-root', type=Path, required=True)
    parser.add_argument('--shared-root', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    root, base, output = args.run_root, args.shared_root, args.output
    output.mkdir(parents=True, exist_ok=True)
    old_audit = output.parent / 'offload-audit/audit_b23.py'
    spec = importlib.util.spec_from_file_location('prior_read_only_audit', old_audit)
    prior = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(prior)
    read_jsonl = prior.read_jsonl
    sys.path.insert(0, str(base))
    import independent_verify as original

    gateway = root / 'batches/c064-gateway'
    direct = root / 'batches/c064-direct'
    sources = {
        'labels': root / 'data/c064/labels.jsonl',
        'gateway_native': gateway / 'artifacts/profile_export.jsonl.gz',
        'gateway_native_summary': gateway / 'artifacts/profile_export_aiperf.json',
        'gateway_access': gateway / 'native/gateway.stdout.log.gz',
        'gateway_mock': gateway / 'native/mock.stderr.log.gz',
        'gateway_cost': gateway / 'overlap-cost-verification.json',
        'gateway_closed': gateway / 'native/closed.json',
        'direct_native': direct / 'artifacts/profile_export.jsonl.gz',
        'paired_decision': root / 'DO-value-and-cost-decision.json',
        'original_metric_mapping': base / 'independent_verify.py',
        'original_paired_metric_mapping': base / 'takeover-20261104-01a1a514/overlap-v19/overlap_oo_verifier_v2.py',
        'prior_bounded_audit_parser': old_audit,
    }
    hashes_before = {name: sha(path) for name, path in sources.items()}
    labels = {row['session_id']: row for _, row in read_jsonl(sources['labels'])}
    access = collections.defaultdict(list)
    for line, row in read_jsonl(sources['gateway_access']):
        if row.get('msg') == 'request':
            access[row['request_id']].append((line, row))
    stages = collections.defaultdict(list)
    for line, row in read_jsonl(sources['gateway_mock'], prefixed=True):
        if row.get('event') == 'mock_request_stages':
            stages[row['request_id']].append((line, row))
    decision = read(sources['paired_decision'])
    cost = decision['all_backend_costs']['gateway']
    batch_cost = read(sources['gateway_cost'])
    assert batch_cost['passed'] and batch_cost['count_complete']
    assert cost['passed'] and cost['count_complete'] and not cost['unknown_Do_only_or_stage_only_IDs']
    assert not cost['duplicate_backend_IDs'] and not cost['unexpected_backend_IDs'] and not cost['invalid_backend_records']
    assert cost['conditional_no_channel_overflow'] is True
    costs = {row['request_id']: row for row in cost['requests'] if not row['is_prime']}
    closed = read(sources['gateway_closed'])
    assert decision['capture_integrity'] is True

    known_verdicts = ('candidates', 'definite_miss', 'escalate')
    all_verdicts = (*known_verdicts, 'UNKNOWN')
    rows, seen = [], set()
    for native_line, native in read_jsonl(sources['gateway_native']):
        headers = {k.lower(): v for k, v in native['trace_data']['response_headers'].items()}
        request_id = headers['x-request-id']
        assert request_id not in seen and len(access[request_id]) == 1
        seen.add(request_id)
        access_line, row = access[request_id][0]
        request_cost = costs[request_id]
        session = native['metadata']['conversation_id']
        cohort = labels[session]['cohort']
        raw_present = 'request_execution_stage1_verdict' in row
        raw_verdict = row.get('request_execution_stage1_verdict')
        verdict = raw_verdict if raw_verdict in known_verdicts else 'UNKNOWN'
        unknown = None
        if verdict == 'UNKNOWN':
            unknown = ('missing_access_field' if not raw_present else
                       'lookup_complete_does_not_identify_consumed_Stage1' if raw_verdict == 'lookup_complete' else
                       'null_access_field' if raw_verdict is None else
                       'observed_value_is_not_a_Stage1_three_state_verdict')
        do_calls = row.get('semantic_overlap_do_calls')
        assert type(do_calls) is int and do_calls == request_cost['Do_calls']
        actual_stages = stages[request_id]
        assert len(actual_stages) == request_cost['observed_Mock_records']
        units = sum(stage['output_work_units'] for _, stage in actual_stages)
        assert units == request_cost['executed_Mock_units']
        wait = row.get('request_execution_dispatch_wait_ns')
        assert wait is None or type(wait) is int and wait >= 0
        ttft = original.native_value(native, 'time_to_first_token')
        tpot = original.native_value(native, 'inter_token_latency')
        assert ttft is not None and tpot is not None and math.isfinite(ttft) and math.isfinite(tpot)
        zero_proof = do_calls == 0 and request_cost['observed_Mock_records'] == 0 and not actual_stages and request_cost['work_units_complete'] is True and request_cost['executed_Mock_units'] == 0
        row_out = {
            'request_id': request_id, 'session_id': session, 'cohort': cohort,
            'cache_status': row['cache_status'], 'cohort_path': cohort + '/' + row['cache_status'],
            'actual_stage1_field_present': raw_present, 'actual_stage1_value': raw_verdict,
            'group_stage1': verdict, 'stage1_unknown_reason': unknown,
            'dispatch_wait_ns': wait, 'dispatch_wait_ms': wait / 1e6 if wait is not None else None,
            'dispatch_wait_unknown_reason': None if wait is not None else 'missing_actual_dispatch_wait_field',
            'native_ttft_ms': ttft, 'native_delivery_tpot_ms_per_Mock_unit': tpot,
            'native_usage_completion_units': original.native_value(native, 'usage_completion_tokens'),
            'native_status': native['trace_data']['response_status_code'],
            'native_cancelled': native['metadata']['was_cancelled'],
            'Do_calls_field_present': 'semantic_overlap_do_calls' in row, 'Do_calls': do_calls,
            'callback_entered_actual_field': row.get('request_execution_pre_adapter_callback_entered'),
            'callback_entered_field_present': 'request_execution_pre_adapter_callback_entered' in row,
            'observed_Mock_records': len(actual_stages),
            'Mock_terminal_statuses': [stage['status'] for _, stage in actual_stages],
            'Mock_executed_output_units': units,
            'Mock_unit': 'mock_output_work_unit',
            'cost_per_request_complete': request_cost['work_units_complete'],
            'zero_Do_no_Mock_proven_within_original_count_contract': zero_proof,
            'zero_Do_proof': {
                'actual_gateway_Do_count': do_calls,
                'cost_gate_actual_Do_count': request_cost['Do_calls'],
                'raw_Mock_ID_record_count': len(actual_stages),
                'cost_gate_Mock_record_count': request_cost['observed_Mock_records'],
                'per_request_work_unit_count_complete': request_cost['work_units_complete'],
                'global_cost_count_complete': cost['count_complete'],
                'global_all_Do_counts_observed': cost['all_Do_call_counts_observed'],
                'global_no_duplicate_unexpected_unknown_IDs': True,
                'global_log_count_contract_no_overflow': cost['conditional_no_channel_overflow'],
                'closed_native_window': True,
                'physical_remote_stop_ACK_not_claimed': True,
            } if do_calls == 0 else None,
            'semantic_reason': row.get('semantic_reason'),
            'lookup_start_elapsed_ns': row.get('semantic_overlap_lookup_start_elapsed_ns'),
            'lookup_done_elapsed_ns': row.get('semantic_overlap_lookup_done_elapsed_ns'),
            'Do_start_elapsed_ns': row.get('semantic_overlap_do_start_elapsed_ns'),
            'Do_return_elapsed_ns': row.get('semantic_overlap_do_return_elapsed_ns'),
            'cancel_requested_elapsed_ns': row.get('semantic_overlap_cancel_requested_elapsed_ns'),
            'local_work_released_elapsed_ns': row.get('semantic_overlap_work_released_elapsed_ns'),
            'remote_stop_ACK_elapsed_ns': row.get('semantic_overlap_remote_end_elapsed_ns'),
            'source_native_line': native_line, 'source_access_line': access_line,
            'source_mock_lines': [line for line, _ in actual_stages],
        }
        rows.append(row_out)
    assert len(rows) == decision['metrics']['gateway']['issued'] == 1990
    assert seen == set(costs)

    def summarize(selected):
        waits = [r['dispatch_wait_ms'] for r in selected if r['dispatch_wait_ms'] is not None]
        return {
            'n': len(selected), 'final_HIT_count': sum(r['cache_status'] == 'HIT' for r in selected),
            'actual_Do_calls': sum(r['Do_calls'] for r in selected),
            'requests_with_actual_Do': sum(r['Do_calls'] > 0 for r in selected),
            'explicit_zero_Do_requests': sum(r['Do_calls'] == 0 for r in selected),
            'proven_zero_Do_no_Mock_requests': sum(r['zero_Do_no_Mock_proven_within_original_count_contract'] for r in selected),
            'Mock_received_records': sum(r['observed_Mock_records'] for r in selected),
            'Mock_terminal_status_counts': dict(collections.Counter(status for r in selected for status in r['Mock_terminal_statuses'])),
            'Mock_executed_output_units': sum(r['Mock_executed_output_units'] for r in selected),
            'dispatch_wait_ms': original.statistics(waits),
            'dispatch_wait_missing_count': len(selected) - len(waits),
            'native_ttft_ms': original.statistics([r['native_ttft_ms'] for r in selected]),
            'native_delivery_tpot_ms_per_Mock_unit': original.statistics([r['native_delivery_tpot_ms_per_Mock_unit'] for r in selected]),
            'semantic_reason_counts': dict(collections.Counter(str(r['semantic_reason']) for r in selected)),
            'actual_stage1_raw_value_counts': dict(collections.Counter(str(r['actual_stage1_value']) for r in selected)),
            'Stage1_UNKNOWN_reason_counts': dict(collections.Counter(r['stage1_unknown_reason'] for r in selected if r['group_stage1'] == 'UNKNOWN')),
        }

    cohort_paths = ('NEW/MISS', 'REPEAT/MISS', 'REPEAT/HIT')
    assert set(r['cohort_path'] for r in rows) == set(cohort_paths)
    cross_groups = [{'cohort_path': group, 'actual_Stage1_group': verdict,
                     **summarize([r for r in rows if r['cohort_path'] == group and r['group_stage1'] == verdict])}
                    for group in cohort_paths for verdict in all_verdicts]
    by_stage1 = {v: summarize([r for r in rows if r['group_stage1'] == v]) for v in all_verdicts}
    by_path = {v: summarize([r for r in rows if r['cohort_path'] == v]) for v in cohort_paths}
    overall = summarize(rows)
    assert original.near(overall['native_delivery_tpot_ms_per_Mock_unit']['mean'], decision['metrics']['gateway']['all_TPOT_mean_ms'])
    assert overall['actual_Do_calls'] + 4 == cost['total_known_Do_calls_including_four_primes']
    assert overall['Mock_received_records'] + 4 == cost['all_observed_Mock_records']
    assert overall['Mock_executed_output_units'] + sum(r['executed_Mock_units'] for r in cost['requests'] if r['is_prime']) == cost['all_executed_Mock_work_units']
    candidate_misses = sorted([r for r in rows if r['group_stage1'] == 'candidates' and r['cache_status'] == 'MISS'], key=lambda r: r['dispatch_wait_ns'] if r['dispatch_wait_ns'] is not None else -1, reverse=True)

    direct_rows = []
    for line, native in read_jsonl(sources['direct_native']):
        cohort = labels[native['metadata']['conversation_id']]['cohort']
        direct_rows.append({'cohort': cohort, 'native_ttft_ms': original.native_value(native, 'time_to_first_token'),
                            'native_delivery_tpot_ms_per_Mock_unit': original.native_value(native, 'inter_token_latency')})
    assert len(direct_rows) == decision['metrics']['direct']['issued'] == 1534
    direct_groups = {cohort: {'n': len(selected),
                             'native_ttft_ms': original.statistics([r['native_ttft_ms'] for r in selected]),
                             'native_delivery_tpot_ms_per_Mock_unit': original.statistics([r['native_delivery_tpot_ms_per_Mock_unit'] for r in selected])}
                     for cohort in ('ALL', 'NEW', 'REPEAT')
                     for selected in [[r for r in direct_rows if cohort == 'ALL' or r['cohort'] == cohort]]}
    assert original.near(direct_groups['ALL']['native_delivery_tpot_ms_per_Mock_unit']['mean'], decision['metrics']['direct']['all_TPOT_mean_ms'])
    hashes_after = {name: sha(path) for name, path in sources.items()}
    assert hashes_before == hashes_after
    result = {
        'schema': 'B24_fresh_native_pair_actual_Stage1_cross_group_observations_v1',
        'scope': 'B24 b2 gateway1990 business requests; four primes excluded. Fresh direct1534 summarized separately; complete populations are not truncated or equalized.',
        'headline_metrics_original_paired_helper_unchanged': decision['metrics'],
        'headline_value_gate_original_paired_helper_unchanged': decision['value_gate'],
        'headline_quantile_rule': 'All-request TTFT P99 is the native profile_export_aiperf.json p99. NEW generation-window P99 is the inherited helper nearest rank. Neither is replaced by subgroup recomputation.',
        'group_metric_mapping': {
            'native_ttft': 'profile_export.jsonl.metrics.time_to_first_token.value',
            'delivery_tpot': 'profile_export.jsonl.metrics.inter_token_latency.value; original accepted per-request native mapping, arithmetic mean over every business request',
            'dispatch_wait': 'gateway request_execution_dispatch_wait_ns / 1e6, observed gate duration; no lookup-derived substitution',
            'group_P99': 'original independent_verify.statistics: nearest_rank ceil(n*.99)-1; descriptive subgroups, not native whole-population P99 interpolation',
            'missing': 'null with explicit counts/reasons, never filled with0; actual0 native cached delivery TPOT remains valid',
            'unit': 'ms/Mock output work unit; no real-model token or decode-speed claim',
        },
        'Stage1_classification_rule': 'Only actual access field candidates/definite_miss/escalate identifies Stage1. lookup_complete, absent, null and every other value are UNKNOWN. No classification from final HIT/MISS, cohort, semantic_reason or latency.',
        'overall_gateway': overall, 'by_actual_Stage1': by_stage1,
        'by_cohort_path': by_path, 'cross_groups': cross_groups,
        'direct_native_descriptive_groups': direct_groups,
        'candidate_final_MISS_tail': summarize(candidate_misses),
        'cost_scope': {'business_Do_calls': overall['actual_Do_calls'], 'business_Mock_records': overall['Mock_received_records'],
                       'business_Mock_units': overall['Mock_executed_output_units'],
                       'all_including_four_primes_Do_calls': cost['total_known_Do_calls_including_four_primes'],
                       'all_including_four_primes_Mock_records': cost['all_observed_Mock_records'],
                       'all_including_four_primes_Mock_units': cost['all_executed_Mock_work_units'],
                       'precise_remote_lifetime_complete': cost['precise_remote_lifetime_complete'],
                       'shutdown_flush_ACK': cost['shutdown_flush_ACK'],
                       'zero_Do_proof': 'Explicit actual gateway Do0 plus per-ID count-complete accepted original cost gate and no raw Mock record; not inferred merely from HIT or missing callback field.'},
        'interpretation_limits': [
            'Candidates final MISS waiting is a direct gate-duration observation; whole-population P99 differences cannot be decomposed into this stage or treated as its causal effect.',
            'Cross groups differ in request mix, lookup outcomes and backend conditions; their mean/P99 are descriptive, not randomized mechanism comparisons.',
            'Fresh direct and gateway complete populations have different counts under closed-loop replenishment; no truncation, suffix deletion or resampling was used.',
            'Zero callback count with complete no-Mock records proves no call/receipt within the original collection count contract; it is not a physical remote-lifecycle ACK.',
            'No new pressure, tests, source edits, evidence rewrites, ledger updates, official600s or PPU validation.',
        ],
        'source_paths': {name: str(path) for name, path in sources.items()},
        'source_sha256_before': hashes_before, 'source_sha256_after': hashes_after,
        'raw_evidence_unchanged': True, 'new_load_started': False, 'new_tests_run': False,
    }
    (output / 'summary.json').write_text(json.dumps(result, ensure_ascii=True, indent=2) + '\n', encoding='utf-8')
    (output / 'requests.jsonl').write_text(''.join(json.dumps(r, ensure_ascii=True) + '\n' for r in rows), encoding='utf-8')
    request_fields = [k for k, v in rows[0].items() if not isinstance(v, (dict, list))]
    csv_write(output / 'requests.csv', rows, request_fields)
    csv_write(output / 'candidate-miss-tail.csv', candidate_misses, request_fields)
    flat = []
    for group in cross_groups:
        row = {k: group[k] for k in ('cohort_path', 'actual_Stage1_group', 'n', 'final_HIT_count', 'actual_Do_calls', 'Mock_received_records', 'Mock_executed_output_units', 'proven_zero_Do_no_Mock_requests', 'dispatch_wait_missing_count')}
        for metric in ('dispatch_wait_ms', 'native_ttft_ms', 'native_delivery_tpot_ms_per_Mock_unit'):
            for statistic in ('count', 'mean', 'p99', 'max'):
                row[metric + '_' + statistic] = group[metric].get(statistic)
        row['group_P99_method'] = 'nearest_rank'
        flat.append(row)
    csv_write(output / 'cross-groups.csv', flat, list(flat[0]))
    print(json.dumps({'gateway_requests': len(rows), 'direct_requests': len(direct_rows),
                      'Stage1_counts': {k: v['n'] for k, v in by_stage1.items()},
                      'candidate_MISS': summarize(candidate_misses), 'output': str(output)}, ensure_ascii=True))


if __name__ == '__main__':
    main()
