"""Bounded offline B24 b2 analysis. Does not start services or modify inputs."""
from pathlib import Path
import collections
import csv
import datetime as dt
import gzip
import hashlib
import json
import math
import statistics

HERE = Path(__file__).resolve().parent
BASE = HERE.parent.parent
DATA = BASE/'t-01a1a6b3'/'b2'

def read(path):
    return json.loads(path.read_text('utf-8'))

def sha(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()

def stats(values):
    values = sorted(v for v in values if isinstance(v, (int, float)) and math.isfinite(v))
    if not values:
        return {'n': 0, 'mean': None, 'p99_nearest_rank': None, 'p99_linear': None, 'min': None, 'max': None, 'sum': None}
    position = .99*(len(values)-1)
    low, high = math.floor(position), math.ceil(position)
    return {'n': len(values), 'mean': statistics.mean(values),
        'p99_nearest_rank': values[math.ceil(.99*len(values))-1],
        'p99_linear': values[low]+(values[high]-values[low])*(position-low),
        'min': values[0], 'max': values[-1], 'sum': sum(values)}

def canonical(row):
    return json.dumps(row, sort_keys=True, separators=(',', ':'))

def save_csv(name, rows):
    with (HERE/name).open('x', encoding='utf-8', newline='') as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)

def main():
    result = {'schema': 'b24_b2_fresh_backend_descriptive_analysis_v1',
        'at_utc': dt.datetime.now(dt.timezone.utc).isoformat(), 'data_root': str(DATA),
        'percentile_primary': 'nearest rank: sorted[ceil(0.99*n)-1]; linear interpolation retained separately',
        'arms': {}, 'source_sha256': {}, 'source_files_unchanged': True}
    request_rows, resource_rows = [], []
    for arm, side in (('direct', 'nc'), ('gateway', 'nt')):
        batch = DATA/'batches'/('c064-'+arm)
        paths = {name: batch/name for name in ('overlap-cost-verification.json', 'window.json', 'resources.jsonl')}
        paths['profile'] = batch/'artifacts'/'profile_export.jsonl.gz'
        paths['raw_Mock_stages'] = batch/'native'/'mock.stderr.log.gz'
        paths['actual_lifecycle'] = DATA/'c064'/side/'lifecycle.jsonl'
        paths['closure'] = DATA/'c064'/side/'role-closed.json'
        hashes = {str(path): sha(path) for path in paths.values()}
        result['source_sha256'].update(hashes)
        cost, window = read(paths['overlap-cost-verification.json']), read(paths['window.json'])
        if cost['passed'] is not True or cost['count_complete'] is not True or window['state'] != 'complete':
            raise RuntimeError('Unclosed or cost-incomplete arm')
        with gzip.open(paths['profile'], 'rt', encoding='utf-8') as stream:
            profiles = [json.loads(line) for line in stream if line.strip()]
        with gzip.open(paths['raw_Mock_stages'], 'rt', encoding='utf-8') as stream:
            stages = [json.loads(line[line.index('{'):]) for line in stream if '"event":"mock_request_stages"' in line]
        flattened = [stage for row in cost['requests'] for stage in row['raw_stage_records']]
        flattened += cost.get('anonymous_prime_stage_records', [])
        if collections.Counter(map(canonical, flattened)) != collections.Counter(map(canonical, stages)):
            raise RuntimeError('Cost stages differ from original raw Mock stages')
        by_id = {row['request_id']: row for row in cost['requests']}
        grouped = collections.defaultdict(list)
        native_units = 0
        do_calls = 0
        linked = []
        first_request = min(row['metadata']['request_start_ns'] for row in profiles)
        first_credit = min(row['metadata']['credit_issued_ns'] for row in profiles)
        benchmark_start = int(dt.datetime.fromisoformat(window['benchmark_started_at_utc']).timestamp()*10**9)
        for profile in profiles:
            metadata, trace = profile['metadata'], profile['trace_data']
            cohort = 'NEW' if '-NEW-' in metadata['conversation_id'] else 'REPEAT'
            headers = {key.lower(): value for key, value in trace['response_headers'].items()}
            request_id = metadata['x_request_id'] if arm == 'direct' else headers['x-request-id']
            row = by_id[request_id]
            if row.get('is_prime'):
                raise RuntimeError('Prime incorrectly linked to native profile')
            path = row.get('actual_delivery_path') or 'MISS'
            if cohort == 'NEW' and path != 'MISS':
                raise RuntimeError('NEW incorrectly served from cache')
            if path == 'MISS' and len(row['raw_stage_records']) != 1:
                raise RuntimeError('MISS stage uniqueness missing')
            grouped[cohort+'/'+path].append(row)
            linked.append(request_id)
            do_calls += row.get('Do_calls', row.get('actual_HTTP_requests', 0))
            native_units += sum(stage['output_work_units'] for stage in row['raw_stage_records'])
            for stage in row['raw_stage_records']:
                request_rows.append({'arm': arm, 'request_id': request_id, 'conversation_id': metadata['conversation_id'],
                    'cohort': cohort, 'delivery_path': path, 'status': stage['status'],
                    **{key: stage[key] for key in ('queue_rule_ms', 'queue_wall_ms', 'prefill_rule_ms', 'prefill_wall_ms',
                        'first_content_elapsed_ms', 'decode_start_elapsed_ms', 'generation_done_elapsed_ms', 'decode_wall_ms',
                        'decode_sleep_sum_ms', 'output_work_units')},
                    'decode_wall_per_Mock_work_unit_ms': stage['decode_wall_ms']/stage['output_work_units']})
        if len(set(linked)) != len(profiles):
            raise RuntimeError('Native association not one-to-one')
        group_summary = {}
        for label, rows in grouped.items():
            observed = [stage for row in rows for stage in row['raw_stage_records']]
            group_summary[label] = {'client_requests': len(rows), 'actual_backend_stage_records': len(observed),
                'executed_Mock_units': sum(stage['output_work_units'] for stage in observed),
                'stage_statistics': {key: stats([stage[key] for stage in observed]) for key in
                    ('queue_wall_ms', 'prefill_wall_ms', 'first_content_elapsed_ms', 'decode_wall_ms', 'decode_sleep_sum_ms', 'output_work_units')},
                'decode_wall_per_Mock_work_unit_ms': stats([stage['decode_wall_ms']/stage['output_work_units'] for stage in observed if stage['output_work_units'] > 0]),
                'queue_rule_at_800_count': sum(stage['queue_rule_ms'] == 800 for stage in observed),
                'prefill_rule_counts': dict(collections.Counter(stage['prefill_rule_ms'] for stage in observed))}
        resources = [json.loads(line) for line in paths['resources.jsonl'].read_text('utf-8').splitlines() if line.strip()]
        resource_groups = {
            'all_recorded_points': resources,
            'predeclared_recorded_elapsed_10_to_60_inclusive': [r for r in resources if 10 <= r['elapsed_seconds'] <= 60],
            'first_UUID_request_start_to_plus_60s_poll_begin_inclusive': [r for r in resources if first_request <= r['mock_poll_begin_unix_ns'] <= first_request+60*10**9]}
        resource_summary = {}
        for name, rows in resource_groups.items():
            valid = [r for r in rows if isinstance(r.get('mock_running'), (int, float))]
            resource_summary[name] = {'records': len(rows), 'valid_running_points': len(valid),
                'mock_running': stats([r['mock_running'] for r in valid]),
                'histogram': dict(sorted(collections.Counter(r['mock_running'] for r in valid).items())),
                'recorded_elapsed_seconds': stats([r['elapsed_seconds'] for r in rows]),
                'consecutive_recorded_elapsed_intervals_seconds': stats([b['elapsed_seconds']-a['elapsed_seconds'] for a,b in zip(rows,rows[1:])]),
                'consecutive_poll_begin_intervals_seconds': stats([(b['mock_poll_begin_unix_ns']-a['mock_poll_begin_unix_ns'])/10**9 for a,b in zip(rows,rows[1:])]),
                'arithmetic_mean_over_points_only': True, 'continuous_occupancy_not_proved': True}
        for row in resources:
            resource_rows.append({'arm': arm, 'recorded_elapsed_seconds': row['elapsed_seconds'], 'at_utc': row['at_utc'],
                'mock_running': row.get('mock_running'), 'mock_poll_http_status': row.get('mock_poll_http_status'),
                'poll_begin_unix_ns': row['mock_poll_begin_unix_ns'], 'poll_end_unix_ns': row['mock_poll_end_unix_ns'],
                'poll_begin_minus_first_credit_seconds': (row['mock_poll_begin_unix_ns']-first_credit)/10**9,
                'within_predeclared_10_to_60': 10 <= row['elapsed_seconds'] <= 60,
                'within_first_UUID_start_plus_60s': first_request <= row['mock_poll_begin_unix_ns'] <= first_request+60*10**9})
        lifecycle = [json.loads(line) for line in paths['actual_lifecycle'].read_text('utf-8').splitlines() if line.strip()]
        actual_argv = [r['argv'] for r in lifecycle if r.get('event') == 'PROCESS_PREPARED' and r.get('name') == 'mock']
        if len(actual_argv) != 1:
            raise RuntimeError('Actual Mock argv is ambiguous')
        flags = dict(zip(actual_argv[0][1::2], actual_argv[0][2::2]))
        rules = {key: flags[key] for key in ('-base-latency-ms', '-tpot-ms', '-queue-threshold', '-queue-slope-ms', '-max-queue-delay-ms',
            '-max-inflight', '-tpot-batch-threshold', '-tpot-batch-slope', '-tpot-max-multiple', '-tpot-batch-profile', '-tokens-min', '-tokens-max', '-rng-seed')}
        result['arms'][arm] = {'client_requests': len(profiles), 'native_actual_backend_requests': do_calls,
            'native_executed_Mock_units': native_units, 'including_initialization_units': cost['all_executed_Mock_work_units'],
            'including_initialization_stage_records': cost['all_observed_Mock_records'],
            'native_complete_throughput_requests_per_second': window['brief']['request_throughput']['avg'],
            'native_errors_and_cancel': {'errors': 0, 'cancelled': 0, 'scope': 'Already-accepted original native/cost gate; not inferred from these means'},
            'groups': group_summary, 'actual_Mock_flags': rules, 'resource_point_samples': resource_summary,
            'first_native_credit_after_benchmark_start_seconds': (first_credit-benchmark_start)/10**9,
            'first_UUID_request_after_benchmark_start_seconds': (first_request-benchmark_start)/10**9,
            'last_native_credit_minus_first_seconds': (max(r['metadata']['credit_issued_ns'] for r in profiles)-first_credit)/10**9,
            'raw_stage_multiset_exact': True, 'all_native_IDs_unique_and_linked': True,
            'precise_remote_lifetime_complete': cost['precise_remote_lifetime_complete']}
        if any(sha(Path(name)) != digest for name,digest in hashes.items()):
            raise RuntimeError('Input changed during analysis')
    d,o = result['arms']['direct'],result['arms']['gateway']
    result['closed_loop_descriptive_arithmetic'] = {'client_request_delta': o['client_requests']-d['client_requests'],
        'O_HIT_zero_stage_requests': o['groups']['REPEAT/HIT']['client_requests'],
        'backend_native_request_delta': o['native_actual_backend_requests']-d['native_actual_backend_requests'],
        'all_executed_unit_delta': o['including_initialization_units']-d['including_initialization_units'],
        'NEW_request_delta': o['groups']['NEW/MISS']['client_requests']-d['groups']['NEW/MISS']['client_requests'],
        'interpretation': 'O zero-Do HITs are real. 456 additional closed-loop client requests accompany 460 HITs; actual native backend calls remain1534 versus1530. Different complete populations, not exact arrival rate or isolated causality.'}
    result['limitations'] = ['No totals divided by issuance duration as exact arrival rates.',
        'No subtraction of overall percentiles for causal stage attribution.',
        'Raw decode wall scales with output units; per-request wall/N is reported separately.',
        'Mock decode wall/N covers its N executed work units. Client NEW window uses first/last content and N-1; these are different metrics.',
        'Resource means are arithmetic means of irregular point polls, not time-weighted or continuous occupancy.',
        'Recorded elapsed starts near AIPerf process launch, before first native credit; the predeclared10..60 window retains the two O startup zeros.',
        'The extra aligned sample window is selected only by first UUID request start plus the frozen60s issuance duration, never by observed running values.',
        'No exact remote final release or complete HTTP function return timing inferred.',
        'This is a single60s single-Mock paired screen, not3 independent verification or official600s/PPU acceptance.']
    result['next_candidate'] = {'selected': False, 'reason': 'Current evidence does not identify a supported mechanism covering remaining TTFT627.509ms and client NEW-window8.7338ms/Mock-unit gaps while improving actual NEW/MISS queue/prefill/decode under the fixed workload and resource rules.',
        'not_a_universal_impossibility_claim': True, 'new_pressure_started': False, 'cap_scan_or_open_loop_matrix_started': False}
    save_csv('request-stages.csv', request_rows)
    save_csv('resource-points.csv', resource_rows)
    with (HERE/'SUMMARY.json').open('x', encoding='utf-8') as stream:
        json.dump(result, stream, ensure_ascii=True, indent=2);stream.write('\n')
    print(json.dumps({arm: result['arms'][arm]['groups']['NEW/MISS']['decode_wall_per_Mock_work_unit_ms'] for arm in ('direct','gateway')}))

if __name__ == '__main__':
    main()
