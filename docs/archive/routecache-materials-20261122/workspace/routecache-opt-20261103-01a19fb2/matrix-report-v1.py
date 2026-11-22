"""Closed native matrix reporting only; never starts services or emits load."""
from __future__ import annotations
import argparse
from collections import Counter, defaultdict
import csv
import hashlib
import json
import math
from pathlib import Path
import re
import statistics

import independent_verify as strict
from matrix_timed_verify_v1 import rows
from round_report import resource_summary

BASE = Path(__file__).resolve().parent


def read(path):
    return json.loads(Path(path).read_text(encoding='utf-8'))


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def stats(values):
    values = sorted(values)
    if not values:
        return {'count': 0, 'mean': None, 'p50': None, 'p90': None, 'p95': None, 'p99': None}
    return {'count': len(values), 'mean': statistics.fmean(values),
            **{name: values[math.ceil(q * len(values)) - 1]
               for name, q in (('p50', .5), ('p90', .9), ('p95', .95), ('p99', .99))},
            'min': values[0], 'max': values[-1], 'quantiles': 'nearest_rank'}


def occupancy(detail, concurrency):
    changes = Counter()
    for row in detail:
        begin, end = row['start_perf_ns'], row['read_marker_perf_ns']
        if type(begin) is not int or type(end) is not int or end < begin:
            raise ValueError('Missing/reversed reader interval')
        changes[begin] += 1; changes[end] -= 1
    times = sorted(changes); live = peak = area = 0
    thresholds = {n: {'duration_ns': 0, 'longest_continuous_ns': 0, 'run_ns': 0}
                  for n in sorted({math.ceil(.9 * concurrency), concurrency})}
    for index, when in enumerate(times[:-1]):
        live += changes[when]; peak = max(peak, live); width = times[index + 1] - when; area += live * width
        for limit, state in thresholds.items():
            state['run_ns'] = state['run_ns'] + width if live >= limit else 0
            if live >= limit:
                state['duration_ns'] += width
            state['longest_continuous_ns'] = max(state['longest_continuous_ns'], state['run_ns'])
    span = times[-1] - times[0]
    return {'peak': peak, 'mean': area / span if span else None, 'span_seconds': span / 1e9,
            'thresholds': {str(n): {'duration_seconds': v['duration_ns'] / 1e9,
                                   'longest_continuous_seconds': v['longest_continuous_ns'] / 1e9,
                                   'fraction': v['duration_ns'] / span if span else None} for n, v in thresholds.items()},
            'scope': 'Half-open native start to post-SSE-loop marker, before HTTP context exit; includes connection establishment, not socket occupancy.'}


def arm(batch, verification, marker):
    batch = Path(batch).resolve()
    strict.require_closed(batch)
    gate, marker = read(verification), read(marker)
    if gate.get('passed') is not True or marker.get('passed') is not True:
        raise ValueError('Rejected parent evidence')
    gate = gate.get('integrity', gate)
    marker = marker.get('marker_gate', marker)
    full = gate['strict_result']
    if not (gate.get('passed') is True and full.get('passed') is True and marker.get('passed') is True):
        raise ValueError('Only independently verified closed populations may be reported')
    window, launch = read(batch / 'window.json'), read(batch / 'launch.json')
    native = read(batch / 'artifacts/profile_export_aiperf.json')
    input_path = Path(strict.cli_option(launch['argv'], '--input-file'))
    label_path = input_path.with_name('labels.jsonl')
    labels = {v['session_id']: v for v in rows(label_path)}
    traces = {v['metadata']['x_request_id']: v for v in rows(batch / 'artifacts/profile_export.jsonl')}
    observer, detail, diagnostic, group_values = {}, [], defaultdict(list), defaultdict(list)
    for path in sorted((batch / 'artifacts/native-record-end-v1').glob('native-end-*.jsonl')):
        for value in rows(path):
            if value['client_uuid'] in observer:
                raise ValueError('Duplicate observer UUID')
            observer[value['client_uuid']] = value
    for record in rows(batch / 'artifacts/profile_export_raw.jsonl'):
        decoded = strict.decode_sse(record)
        if decoded['errors'] or decoded['tpot_ms'] is None:
            raise ValueError('Unverified incomplete request')
        meta = record['metadata']; identity = meta['conversation_id']; uuid = meta['x_request_id']
        label, trace, mark = labels[identity], traces[uuid], observer[uuid]
        headers = {k.lower(): v for k, v in trace['trace_data']['response_headers'].items()}
        path = ('DIRECT_MOCK' if full['arm'] == 'baseline' else
                'MERGED' if headers.get('x-cache-status', '').upper() == 'MERGED' else
                headers.get('x-cache-layer', '').upper() if headers.get('x-cache-status', '').upper() == 'HIT' else 'MISS')
        if not path:
            raise ValueError('Missing verified cache path')
        row = {'label_id': identity, 'client_uuid': uuid, 'response_request_id': headers.get('x-request-id'),
               'cohort': label['cohort'], 'intent_id': label['intent_id'], 'text_sha256': label['prompt_sha256'],
               'cache_status': headers.get('x-cache-status'), 'layer': headers.get('x-cache-layer'),
               'outcome': headers.get('x-cache-outcome'), 'path': path, 'status': record['status'],
               'start_perf_ns': record['start_perf_ns'], 'last_SSE_perf_ns': decoded['end_ns'],
               'read_marker_perf_ns': mark['consumer_sse_loop_finished_perf_ns'],
               'last_content_perf_ns': mark['last_content_perf_ns'], 'HTTP_release_perf_ns': None,
               'ttft_ms': decoded['ttft_ms'], 'tpot_ms_per_Mock_unit': decoded['tpot_ms'],
               'output_Mock_units': decoded['completion_units'], 'output_bytes': decoded['output_bytes'],
               'content_events': decoded['content_events']}
        detail.append(row)
        for key in ('ALL', label['cohort'], path, label['cohort'] + '/' + path):
            group_values[key].append(row)
        timing = headers.get('x-mock-stage-timing', '')
        for name, value in re.findall(r'(queue_ms|prefill_ms)=([\d.]+)', timing):
            diagnostic['backend_' + name].append(float(value))
        mock = decoded.get('diagnostic') or {}
        if mock.get('generation_complete') is True:
            diagnostic['backend_decode_wall_ms'].append(mock['decode_wall_ms'])
    if len(detail) != gate['issued_count'] or len(observer) != len(detail):
        raise ValueError('Reporting population differs from verified population')
    groups = {name: {'requests': len(values), 'ttft_ms': stats([r['ttft_ms'] for r in values]),
                    'delivery_TPOT_ms_per_Mock_unit': stats([r['tpot_ms_per_Mock_unit'] for r in values]),
                    'output_units': sum(r['output_Mock_units'] for r in values)}
              for name, values in group_values.items()}
    scalars = gate.get('gateway_scalar_observations', {})
    for value in scalars.get('scalar_records', []):
        for name, duration in (value.get('segments_ns') or {}).items():
            if type(duration) in (int, float):
                diagnostic['gateway_' + name + '_ms'].append(duration / 1e6)
    for key in ('ALL', 'NEW', 'REPEAT', 'HIT', 'MISS', 'L1', 'L2', 'L3', 'MERGED'):
        if key == 'HIT' and key not in groups:
            hits = [r for r in detail if r['cache_status'] == 'HIT']
            groups[key] = {'requests': len(hits), 'ttft_ms': stats([r['ttft_ms'] for r in hits]),
                          'delivery_TPOT_ms_per_Mock_unit': stats([r['tpot_ms_per_Mock_unit'] for r in hits]),
                          'output_units': sum(r['output_Mock_units'] for r in hits)}
        groups.setdefault(key, {'requests': 0, 'ttft_ms': stats([]),
                                'delivery_TPOT_ms_per_Mock_unit': stats([]), 'output_units': 0})
    resources = resource_summary(batch / 'resources.jsonl')
    out = {'batch': str(batch), 'verification': str(verification), 'issued': gate['issued_count'],
           'native_counters': gate['native_counters'], 'native_TTFT_ms': native['time_to_first_token'],
           'whole_request_TPOT_mean_ms_per_Mock_unit': groups['ALL']['delivery_TPOT_ms_per_Mock_unit']['mean'],
           'NEW_generation_window_P99_ms_per_Mock_unit': groups['NEW']['delivery_TPOT_ms_per_Mock_unit']['p99'],
           'success_failed_errors': {'success': full['counts']['successful_complete'],
                                    'classification': full['request_error_classification'],
                                    'native_cancelled': gate['native_counters']['cancelled'],
                                    'native_errors': gate['native_counters']['errors'],
                                    'HTTP_status': full['http_status_counts']},
           'actual_input': gate['actual_issued_cohorts'], 'output_counts': full['counts'],
           'output_length_Mock_units': stats([r['output_Mock_units'] for r in detail]),
           'native_request_throughput': native.get('request_throughput'),
           'native_output_delivery_throughput': native.get('output_token_throughput'),
           'native_business_duration': native.get('benchmark_duration'),
           'controller_native_wall_seconds': window['benchmark_wall_seconds'],
           'configured_concurrency': window['concurrency'],
           'observed_read_marker_concurrency': marker['observed_read_marker_concurrency'],
           'observed_read_marker_concurrency_by_tier': occupancy(detail, window['concurrency']),
           'last_SSE_interval_concurrency_proxy': full['http_observed_concurrency_successful_complete'],
           'real_REPEAT_L3_hit_rate': full['repeat_real_l3_hit_rate'], 'path_counts': full['path_counts'],
           'semantic_reasons': full['semantic_reasons'], 'groups': groups, 'resources': resources,
           'stage_ms': {k: stats(v) for k, v in diagnostic.items()},
           'stage_scope': 'Per-request source fields only. Overlapping stages are not added; no subtraction of population quantiles.',
           'semantic_observation_coverage': scalars.get('coverage'),
           'native_read_marker_Gamma_ns': marker.get('Gamma_read_marker_total_ns'),
           'unmeasured': {'HTTP_resource_release_and_full_call_return': None,
                          'kernel_connection_queue': None, 'precise_backend_arrival_rate': None,
                          'while_waiter_semantic_occupancy': None},
           'native_appendix': str(batch / 'artifacts/profile_export_aiperf.json'),
           'source_sha256': {str(verification): sha(verification), str(label_path): sha(label_path),
                             str(batch / 'window.json'): sha(batch / 'window.json')}}
    return out, detail


def pair(direct, gateway, output, concurrency):
    output = Path(output).resolve()
    if not output.is_relative_to(BASE) or output.exists():
        raise ValueError('Only new task-owned report directories permitted')
    d, dr = arm(*direct); o, gr = arm(*gateway)
    if d['configured_concurrency'] != concurrency or o['configured_concurrency'] != concurrency:
        raise ValueError('Cross-concurrency comparison forbidden')
    comparisons = {}
    values = [('TTFT_P99', d['native_TTFT_ms']['p99'], o['native_TTFT_ms']['p99'], .5),
              ('whole_TPOT_mean', d['whole_request_TPOT_mean_ms_per_Mock_unit'], o['whole_request_TPOT_mean_ms_per_Mock_unit'], .2),
              ('NEW_window_P99', d['NEW_generation_window_P99_ms_per_Mock_unit'], o['NEW_generation_window_P99_ms_per_Mock_unit'], .3)]
    for name, baseline, optimized, target in values:
        gain = (baseline - optimized) / baseline if baseline else None
        comparisons[name] = {'D': baseline, 'O': optimized, 'reduction': gain, 'target': target,
                             'passed': gain is not None and gain >= target}
    report = {'schema': 'closed_60s_matrix_pair_report_v1', 'C': concurrency, 'candidate': 'v16',
              'runtime_sha256': 'c69242dd757d9b34fec30930e96110441c6a071e93e88f5036e65d9f8a58c16e',
              'backend': 'single Go Mock, alias DeepSeek33BV3; not PPU/Qwen measurements',
              'native_issue_duration_seconds': 60, 'formal_pairs_added': 0,
              'comparisons': comparisons, 'all_performance_targets_passed': all(v['passed'] for v in comparisons.values()),
              'arms': {'D': d, 'O': o}, 'reporter_sha256': sha(__file__),
              'limitations': ['Original C1 failed checkpoint and250s charge remain preserved; only independently recovered closed D is reused.',
                              'Timed arms may have different request counts, actual category ratios and output lengths; no equalization.',
                              'Native TTFT quantiles use the unchanged native method; NEW-window P99 and diagnostic group quantiles use nearest-rank.',
                              'Read marker is before response/session context exit; full HTTP resource release unknown.',
                              'Output units are Mock work units; cache delivery is separate from new backend generation.',
                              '60-second exploratory comparisons do not fulfill original600-second or real PPU/Qwen qualification.']}
    output.mkdir()
    (output / 'pair-summary.json').write_text(json.dumps(report, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    for name, detail in (('D', dr), ('O', gr)):
        with (output / (name + '-requests.csv')).open('w', encoding='utf-8-sig', newline='') as f:
            writer = csv.DictWriter(f, fieldnames=list(detail[0])); writer.writeheader(); writer.writerows(detail)
    lines = [f'# C{concurrency}: native60s D/O, candidatev16, Mock exploratory', '',
             '| Main metric | D | O | Reduction | Target | Passed |', '|---|---:|---:|---:|---:|---|']
    for name, value in comparisons.items():
        lines.append(f'| {name} | {value["D"]:.6f} | {value["O"]:.6f} | {value["reduction"]:.3%} | {value["target"]:.0%} | {value["passed"]} |')
    for name, a in (('D', d), ('O', o)):
        t = a['native_TTFT_ms']
        lines += ['', f'## {name}', '',
                  f'Issued/completed {a["issued"]}; actual categories {a["actual_input"]}. Errors/cancel/HTTP: {a["success_failed_errors"]}.',
                  f'TTFT ms native mean/P50/P90/P95/P99: {t["avg"]:.6f}/{t["p50"]:.6f}/{t["p90"]:.6f}/{t["p95"]:.6f}/{t["p99"]:.6f}.',
                  f'Whole-request arithmetic mean TPOT: {a["whole_request_TPOT_mean_ms_per_Mock_unit"]:.6f} ms/Mock unit. Output totals: {a["output_counts"]}.',
                  f'Native RPS {a["native_request_throughput"]}; output delivery units/s {a["native_output_delivery_throughput"]}; output length {a["output_length_Mock_units"]}.',
                  f'Native duration including drain {a["native_business_duration"]}; controller wall {a["controller_native_wall_seconds"]}; configured C {a["configured_concurrency"]}; observed reader interval {a["observed_read_marker_concurrency"]}.',
                  f'True REPEAT L3: {a["real_REPEAT_L3_hit_rate"]}; semantic outcomes {a["semantic_reasons"]}.', '',
                  '| Group | Requests | TTFT mean/P50/P90/P95/P99 ms (nearest-rank) | TPOT mean ms/Mock unit | Units |',
                  '|---|---:|---|---:|---:|']
        for group, value in a['groups'].items():
            tt = value['ttft_ms']; means = '/'.join(str(tt[k]) for k in ('mean','p50','p90','p95','p99'))
            lines.append(f'| {group} | {value["requests"]} | {means} | {value["delivery_TPOT_ms_per_Mock_unit"]["mean"]} | {value["output_units"]} |')
        lines += ['', 'Resources, stage distributions, coverage, raw native metrics and all evidence references are retained in pair-summary.json and linked original exports.',
                  'Resources: `' + json.dumps(a['resources'], ensure_ascii=False) + '`',
                  'Observed stage ms: `' + json.dumps(a['stage_ms'], ensure_ascii=False) + '`']
    lines += ['', 'All unmet targets remain failed. Cache replay accelerates delivery, not backend token generation. No formal pair is added.',
              'Unmeasured HTTP release, precise backend arrival and waiter occupancy remain null; stage quantiles are not subtracted or summed.',
              'Every tier stays in the initial matrix even when performance fails. A later code change requires a new candidate/build and independent correctness validation.']
    (output / 'DETAILS.md').write_text('\n'.join(lines) + '\n', encoding='utf-8')
    return report


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    for role in ('direct', 'gateway'):
        parser.add_argument('--' + role, nargs=3, required=True, metavar=('BATCH', 'VERIFICATION', 'MARKER'))
    parser.add_argument('--output', required=True); parser.add_argument('--concurrency', type=int, required=True)
    args = parser.parse_args()
    result = pair(args.direct, args.gateway, args.output, args.concurrency)
    print(json.dumps({'C': result['C'], 'comparisons': result['comparisons'], 'formal_pairs_added': 0}))
