"""Read only the B23 b3 records; emit bounded, prompt-free offload evidence."""
from pathlib import Path
import argparse
import collections
import csv
import gzip
import hashlib
import json
import math
import statistics


def read_jsonl(path, prefixed=False):
    opener = gzip.open if str(path).endswith('.gz') else open
    with opener(path, 'rt', encoding='utf-8') as stream:
        for line_number, line in enumerate(stream, 1):
            if prefixed:
                start = line.find('{')
                if start < 0:
                    continue
                line = line[start:]
            try:
                yield line_number, json.loads(line)
            except json.JSONDecodeError:
                continue


def stats(values):
    values = sorted(v for v in values if v is not None)
    if not values:
        return {'known': 0}
    return {
        'known': len(values), 'min': values[0],
        'p50_nearest_rank': values[math.ceil(len(values) * .5) - 1],
        'p99_nearest_rank': values[math.ceil(len(values) * .99) - 1],
        'max': values[-1], 'mean': statistics.mean(values),
        'sum': sum(values),
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--run-root', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    root, output = args.run_root, args.output
    output.mkdir(parents=True, exist_ok=True)
    source_names = {
        'labels': 'data/c064/labels.jsonl',
        'native': 'batches/c064-gateway/artifacts/profile_export.jsonl.gz',
        'access': 'batches/c064-gateway/native/gateway.stdout.log.gz',
        'mock': 'batches/c064-gateway/native/mock.stderr.log.gz',
        'old_cost': 'DO-value-and-cost-decision.json',
    }
    paths = {k: root / v for k, v in source_names.items()}
    labels = {j['session_id']: j for _, j in read_jsonl(paths['labels'])}
    access = collections.defaultdict(list)
    for line, j in read_jsonl(paths['access']):
        if j.get('msg') == 'request':
            access[j['request_id']].append((line, j))
    stages = collections.defaultdict(list)
    for line, j in read_jsonl(paths['mock'], prefixed=True):
        if j.get('event') == 'mock_request_stages':
            stages[j['request_id']].append((line, j))
    old_cost = json.loads(paths['old_cost'].read_text(encoding='utf-8'))['all_backend_costs']['gateway']
    old_requests = {j['request_id']: j for j in old_cost['requests']}
    rows, seen = [], set()
    issues = []
    for native_line, native in read_jsonl(paths['native']):
        rid = native['trace_data']['response_headers']['X-Request-ID']
        session = native['metadata']['conversation_id']
        if rid in seen or len(access[rid]) != 1 or len(stages[rid]) != 1:
            issues.append({'request_id': rid, 'duplicate_native': rid in seen,
                           'access_count': len(access[rid]), 'stage_count': len(stages[rid])})
            continue
        seen.add(rid)
        access_line, log = access[rid][0]
        mock_line, stage = stages[rid][0]
        label = labels[session]
        cohort, delivery = label['cohort'], log['cache_status']
        obs = log['semantic_observation']
        lookup_start = log.get('semantic_overlap_lookup_start_elapsed_ns')
        lookup_done = log.get('semantic_overlap_lookup_done_elapsed_ns')
        do_start = log.get('semantic_overlap_do_start_elapsed_ns')
        cancel = log.get('semantic_overlap_cancel_requested_elapsed_ns')
        decode_start = stage.get('decode_start_elapsed_ms')
        first_content = stage.get('first_content_elapsed_ms')
        # A zero decode anchor + first_content -1 is not a valid decode window.
        decode_valid = decode_start is not None and decode_start > 0 and first_content is not None and first_content >= 0
        r = {
            'request_id': rid, 'session_id': session, 'cohort': cohort,
            'cache_status': delivery, 'group': cohort + '/' + delivery,
            'source_native_line': native_line, 'source_access_line': access_line,
            'source_mock_line': mock_line,
            'lookup_start_elapsed_ns': lookup_start,
            'lookup_done_elapsed_ns': lookup_done,
            'lookup_duration_ms': (lookup_done - lookup_start) / 1e6 if lookup_start is not None and lookup_done is not None else None,
            'adapter_callback_entered': log.get('request_execution_pre_adapter_callback_entered'),
            'Do_calls': log.get('semantic_overlap_do_calls'),
            'Do_start_elapsed_ns': do_start,
            'Do_return_elapsed_ns': log.get('semantic_overlap_do_return_elapsed_ns'),
            'Do_started_before_lookup_result': do_start < lookup_done if do_start is not None and lookup_done is not None else None,
            'Do_and_lookup_same_observed_timestamp': do_start == lookup_done if do_start is not None and lookup_done is not None else None,
            'added_wait_until_lookup_result_from_actual_Do_ms': max(lookup_done - do_start, 0) / 1e6 if do_start is not None and lookup_done is not None else None,
            'cancel_requested_elapsed_ns': cancel,
            'local_work_release_elapsed_ns': log.get('semantic_overlap_work_released_elapsed_ns'),
            'local_response_close_elapsed_ns': log.get('semantic_overlap_response_close_elapsed_ns'),
            'remote_stop_ACK_elapsed_ns': log.get('semantic_overlap_remote_end_elapsed_ns'),
            'backend_received': True,
            'backend_receipt_absolute_ns': None,
            'backend_terminal_status': stage['status'],
            'backend_queue_wall_ms': stage['queue_wall_ms'],
            'backend_prefill_wall_ms': stage['prefill_wall_ms'],
            'backend_queue_prefill_wall_sum_ms': stage['queue_wall_ms'] + stage['prefill_wall_ms'],
            'backend_first_content_elapsed_ms': first_content if first_content is not None and first_content >= 0 else None,
            'backend_decode_start_elapsed_ms': decode_start if decode_valid else None,
            'backend_decode_wall_ms': stage['decode_wall_ms'] if decode_valid else None,
            'backend_raw_decode_anchor_valid': decode_valid,
            'backend_generation_done_elapsed_ms': stage['generation_done_elapsed_ms'],
            'backend_output_work_units': stage['output_work_units'],
            'backend_output_unit': stage['output_unit'],
            'backend_decode_sleep_sum_ms': stage['decode_sleep_sum_ms'],
            'backend_full_physical_lifetime_ms': None,
            'semantic_reason': log['semantic_reason'],
            'semantic_stage1_verdict': None,
            'semantic_stage1_candidate_count': None,
            'semantic_admission': obs['admission'],
            'semantic_embedding': obs['embedding'],
            'semantic_vector': obs['vector'],
            'semantic_rerank': obs['rerank'],
            'cached_delivered_units': old_requests[rid]['independent_delivered_units'] if delivery == 'HIT' else None,
            'gateway_observation': log.get('gateway_observation'),
        }
        rows.append(r)
    assert len(rows) == 1952 and not issues, (len(rows), issues)
    assert len({r['request_id'] for r in rows}) == 1952
    assert all(r['Do_calls'] == 1 and r['adapter_callback_entered'] is True for r in rows)
    assert all(r['backend_output_work_units'] == old_requests[r['request_id']]['executed_Mock_units'] for r in rows)
    grouped = collections.defaultdict(list)
    for r in rows:
        grouped[r['group']].append(r)
    summary = {
        'schema': 'b23_b3_offload_audit_v1', 'scope': '1952 native business requests; four primes excluded',
        'read_only_old_evidence': True, 'no_new_load_or_source_change': True,
        'issues': issues, 'business_requests': len(rows),
        'groups': {},
        'all_business_mock_units': sum(r['backend_output_work_units'] for r in rows),
        'original_all_including_four_primes_mock_units': old_cost['all_executed_Mock_work_units'],
        'unknowns': [
            'Exact backend receipt absolute time and exact physical remote release time are not recorded.',
            'Cancellation request and local Do/Close/release are not remote stop acknowledgments.',
            'No per-request uncancelled counterfactual exists: avoided output work units cannot be quantified exactly.',
            'Stage1 verdict and candidate count are absent from all selected access logs.',
            'Queue/prefill wall durations describe the fixed Mock waits, not CPU compute or real-model accelerator work.',
        ],
        'clock_rule': 'Gateway elapsed values share one handler clock. Mock elapsed values share a different receiver clock. Never subtract these origins.',
        'source_sha256': {source_names[k]: hashlib.sha256(p.read_bytes()).hexdigest() for k, p in paths.items()},
        'source_bytes': {source_names[k]: p.stat().st_size for k, p in paths.items()},
    }
    for group, rs in sorted(grouped.items()):
        summary['groups'][group] = {
            'requests': len(rs),
            'Do_calls': sum(r['Do_calls'] for r in rs),
            'backend_received_records': len(rs),
            'backend_status_counts': dict(collections.Counter(r['backend_terminal_status'] for r in rs)),
            'semantic_reason_counts': dict(collections.Counter(r['semantic_reason'] for r in rs)),
            'upstream_cancel_requested': sum(r['cancel_requested_elapsed_ns'] is not None for r in rs),
            'Do_started_before_lookup_result': sum(r['Do_started_before_lookup_result'] is True for r in rs),
            'Do_and_lookup_same_observed_timestamp': sum(r['Do_and_lookup_same_observed_timestamp'] is True for r in rs),
            'Do_started_after_lookup_result': sum(r['Do_start_elapsed_ns'] > r['lookup_done_elapsed_ns'] for r in rs if r['Do_start_elapsed_ns'] is not None and r['lookup_done_elapsed_ns'] is not None),
            'lookup_duration_ms': stats(r['lookup_duration_ms'] for r in rs),
            'would_wait_until_lookup_from_actual_Do_ms': stats(r['added_wait_until_lookup_result_from_actual_Do_ms'] for r in rs),
            'backend_output_work_units': stats(r['backend_output_work_units'] for r in rs),
            'backend_queue_wall_ms': stats(r['backend_queue_wall_ms'] for r in rs),
            'backend_prefill_wall_ms': stats(r['backend_prefill_wall_ms'] for r in rs),
            'backend_queue_prefill_wall_sum_ms': stats(r['backend_queue_prefill_wall_sum_ms'] for r in rs),
            'backend_first_content_elapsed_ms': stats(r['backend_first_content_elapsed_ms'] for r in rs),
            'backend_decode_wall_ms_valid_only': stats(r['backend_decode_wall_ms'] for r in rs),
            'backend_terminal_elapsed_ms': stats(r['backend_generation_done_elapsed_ms'] for r in rs),
            'remote_stop_ACK_observed': sum(r['remote_stop_ACK_elapsed_ns'] is not None for r in rs),
            'semantic_embedding_mode_status': dict(collections.Counter(f"{r['semantic_embedding']['mode']}/{r['semantic_embedding']['status']}" for r in rs)),
            'semantic_vector_mode_status': dict(collections.Counter(f"{r['semantic_vector']['mode']}/{r['semantic_vector']['status']}" for r in rs)),
            'semantic_rerank_mode_status': dict(collections.Counter(f"{r['semantic_rerank']['mode']}/{r['semantic_rerank']['status']}" for r in rs)),
        }
    assert set(summary['groups']) == {'NEW/MISS', 'REPEAT/MISS', 'REPEAT/HIT'}
    hit = grouped['REPEAT/HIT']
    assert len(hit) == 410 and all(r['backend_output_work_units'] == 0 and r['cancel_requested_elapsed_ns'] is not None for r in hit)
    summary['hit_cancellation_local_clock'] = {
        'cancel_after_actual_Do_ms': stats((r['cancel_requested_elapsed_ns'] - r['Do_start_elapsed_ns']) / 1e6 for r in hit),
        'Do_return_after_cancel_ms': stats((r['Do_return_elapsed_ns'] - r['cancel_requested_elapsed_ns']) / 1e6 for r in hit),
        'work_ticket_release_after_cancel_ms': stats((r['local_work_release_elapsed_ns'] - r['cancel_requested_elapsed_ns']) / 1e6 for r in hit),
        'cache_replayed_units': sum(r['cached_delivered_units'] for r in hit),
        'replayed_units_are_not_avoided_generation_counterfactual': True,
    }
    summary['conclusions'] = [
        'All410 cache HIT callbacks started, reached the Mock, and requested cancellation. All410 terminal Mock records are cancelled_or_incomplete with0 executed output units and no first content.',
        'All410 HIT remote records nevertheless include full queue and prefill waits; cancellation did not avoid those observed stages. Raw decode_start=0 with no first content is invalid and decode_wall is left unknown.',
        'Lookup-first HIT can safely avoid adapter invocation only after the unchanged safety lookup has accepted HIT; candidate presence alone is not an accepted cache result.',
        'Waiting for every lookup would also delay the observed MISS population; use measured wait distributions as exposure, not causal savings.',
        'Output generation was stopped before the first output step for410 HIT, but exact uncancelled work saved and exact remote in-flight release remain unknown.',
    ]
    (output / 'requests.jsonl').write_text(''.join(json.dumps(r, ensure_ascii=False) + '\n' for r in rows), encoding='utf-8')
    compact_keys = [k for k in rows[0] if not isinstance(rows[0][k], (dict, list))]
    with (output / 'requests.csv').open('w', newline='', encoding='utf-8-sig') as stream:
        writer = csv.DictWriter(stream, fieldnames=compact_keys)
        writer.writeheader()
        writer.writerows({k: r[k] for k in compact_keys} for r in rows)
    (output / 'summary.json').write_text(json.dumps(summary, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(json.dumps({'passed': True, 'business_requests': len(rows), 'group_counts': {k: len(v) for k, v in grouped.items()}, 'output': str(output)}, ensure_ascii=False))


if __name__ == '__main__':
    main()
