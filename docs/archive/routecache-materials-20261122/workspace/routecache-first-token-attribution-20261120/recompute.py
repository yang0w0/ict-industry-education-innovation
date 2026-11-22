"""Reconcile archived RouteCache evidence without touching benchmark inputs or services."""

import gzip
import hashlib
import json
import math
from collections import Counter
from pathlib import Path
from statistics import mean


OUT = Path(__file__).resolve().parent
ROOT = OUT.parent
PHASE = ROOT / 'routecache-prefill-phase-ab-20261120' / 'verified'
REWRITE = ROOT / 'routecache-exact-rewrite-ab-20261120' / 'verified'
ASYNC = ROOT / 'routecache-prefill-async-ab-20261120' / 'verified'
NATIVE = ROOT / 'routecache-prefill-deadline-20261120'
SHORT = ROOT / 'routecache-native-tpot-routing-20261119'
WORKLOAD = 'eba62c87b649341a34b95b36eb777a56253849b6e9cb698d4c8234dc63969326'
LABELS = '77fa050d044cb07015a8d1521acd12987f54452aa1271b85005d126286ab9b88'
BUCKETS = ((1, 128), (129, 256), (257, 512), (513, 1024), (1025, 1599), (1600, math.inf))
PHASE_FIELDS = (
    'scheduled_to_worker_ms', 'worker_to_stream_ms', 'stream_to_forward_ms',
    'gpu_forward_ms', 'forward_to_engine_token_ms',
)
NATIVE_FIELDS = (
    'client_ttft_ms', 'native_frontend_ttft_ms', 'native_waiting_ms', 'native_prefill_ms',
    'native_decode_ms', 'frontend_and_ipc_residual_ms', 'client_minus_native_ms',
    'unexplained_client_ms',
)
ASYNC_FIELDS = (*NATIVE_FIELDS, *PHASE_FIELDS, 'prefill_closure_ms', 'native_tpot_ms')
SOURCES = {}


def audited_bytes(path):
    raw = path.read_bytes()
    SOURCES[path.relative_to(ROOT).as_posix()] = hashlib.sha256(raw).hexdigest()
    return raw


def read(path):
    raw = audited_bytes(path)
    if path.suffix == '.gz':
        raw = gzip.decompress(raw)
    if path.name.endswith(('.jsonl', '.jsonl.gz')):
        return [json.loads(line) for line in raw.splitlines()]
    return json.loads(raw)


def digest(path):
    return SOURCES[path.relative_to(ROOT).as_posix()]


def index(rows, key):
    result = {row[key]: row for row in rows}
    assert len(result) == len(rows), f'duplicate {key}'
    return result


def stats(values):
    ordered = sorted(values)
    n = len(ordered)
    if not n:
        return {'n': 0}
    return {'n': n, 'mean': mean(ordered), 'min': ordered[0], 'max': ordered[-1],
            **{f'p{p}': ordered[(n * p + 99) // 100 - 1] for p in (50, 95, 99)}}


def stages(rows, keys):
    return {key: stats(r[key] for r in rows if r.get(key) is not None) for key in keys}


def tail(rows, key):
    return sorted(rows, key=lambda r: (-r[key], r['session']))[:math.ceil(len(rows) / 100)]


def compare_recorded(actual, expected, keys):
    for key in keys:
        assert math.isclose(actual[key], expected[key], rel_tol=1e-9, abs_tol=1e-6), (
            key, actual[key], expected[key])


def c64_arm(rows, archived):
    n = len(rows)
    by_seq = index(rows, 'seq')
    assert set(by_seq) == set(range(n))
    assert n == archived['started'] == archived['completed'] and archived['missing_request_clock'] == 0
    assert all(r['session'].startswith(r['cohort'] + '-') for r in rows)
    endpoint = min(r['start'] for r in rows)
    issue_span = (max(r['start'] for r in rows) - endpoint) / 1e9
    duration = (max(r['end'] for r in rows) - endpoint) / 1e9
    events = sorted((stamp, delta) for r in rows
                    for stamp, delta in ((r['start'], 1), (r['end'], -1)))
    active = 0
    peak = 0
    for _, delta in events:
        active += delta
        peak = max(peak, active)
    quality = {
        'correct': sum(r['correct'] for r in rows),
        'completed': sum(r['complete'] for r in rows),
        'http_error': sum(r['http'] != 200 for r in rows),
        'wrong': sum(r['complete'] and not r['correct'] for r in rows),
        'cancelled': sum(r['cancelled'] for r in rows),
        'new_false_reuse': sum(r['cohort'] == 'NEW' and r['cached'] for r in rows),
        'cohorts': dict(Counter(r['cohort'] for r in rows)),
        'duplicate_id': 0, 'missing_issued': archived['started'] - n,
        'invalid_clock': sum(not 0 < r['ttft_ms'] <= (r['end'] - r['start']) / 1e6 + 1e-5
                             for r in rows),
    }
    compare_recorded(quality, archived, ('correct', 'completed', 'wrong', 'cancelled', 'new_false_reuse'))
    assert active == 0 and peak == archived['observed_peak_concurrency'] == 64
    assert quality['invalid_clock'] == quality['http_error'] == archived['failed'] == 0
    assert archived['scheduled_seconds'] == 600 and issue_span <= 600 < duration
    assert archived['validated'] and archived['evidence_complete']
    origin = [r for r in rows if r['origin']]
    assert all(math.isfinite(r['tpot_ms']) and 0 <= r['tpot_ms'] for r in origin)
    all_ttft = stats(r['ttft_ms'] for r in rows)
    origin_tpot = stats(r['tpot_ms'] for r in origin)
    compare_recorded(all_ttft, archived['ttft_ms'], ('n', 'mean', 'p99'))
    compare_recorded(origin_tpot, archived['origin_tpot_ms'], ('n', 'mean', 'p99'))
    summary = {'quality': quality, 'paths': dict(Counter(r['path'] for r in rows)),
               'issue_span_s': issue_span, 'including_drain_s': duration, 'rps': n / duration,
               'archived_native_rps': archived['native_rps'],
               'archived_native_duration_including_drain_s': archived['native_duration_including_drain_s'],
               'peak_client_concurrency': peak, 'ttft_ms': all_ttft, 'origin_tpot_ms': origin_tpot,
               'origin_zero_tpot': dict(Counter(r['tokens'] for r in origin if r['tpot_ms'] == 0)),
               'ttft_excluding_first_500_ms': stats(r['ttft_ms'] for r in rows if r['seq'] >= 500),
               'first_500_in_top_1_pct': sum(r['seq'] < 500 for r in tail(rows, 'ttft_ms'))}
    assert math.isclose(issue_span, archived['issue_span_s'], abs_tol=1e-9)
    return summary


def c64_pair(left, right):
    common = left.keys() & right.keys()
    assert all((left[k]['seq'], left[k]['cohort']) == (right[k]['seq'], right[k]['cohort']) for k in common)
    valid = [k for k in common if left[k]['complete'] and right[k]['complete']]
    origin = [k for k in valid if left[k]['origin'] and right[k]['origin']]
    positive = [k for k in origin if min(left[k]['tpot_ms'], right[k]['tpot_ms']) > 0]
    return {
        'shared': len(common), 'left_only': len(left) - len(common), 'right_only': len(right) - len(common),
        'shared_completed': len(valid), 'shared_cohorts': dict(Counter(left[k]['cohort'] for k in common)),
        'common_origins': len(origin),
        'common_origin_cohorts': dict(Counter(left[k]['cohort'] for k in origin)),
        'common_origin_token_mismatch': sum(left[k]['tokens'] != right[k]['tokens'] for k in origin),
        'ttft_ms': [stats(arm[k]['ttft_ms'] for k in valid) for arm in (left, right)],
        'common_origin_ttft_ms': [stats(arm[k]['ttft_ms'] for k in origin) for arm in (left, right)],
        'common_origin_tpot_ms': [stats(arm[k]['tpot_ms'] for k in origin) for arm in (left, right)],
        'positive_tpot_ms': [stats(arm[k]['tpot_ms'] for k in positive) for arm in (left, right)],
    }


def c64():
    execution, rewrite = (read(p / 'execution.safe.json') for p in (PHASE, REWRITE))
    a, b = (read(p / 'results.safe.json') for p in (PHASE, REWRITE))
    assert execution['workload'] == rewrite['workload'] and execution['origin_start'] == rewrite['origin_start']
    assert execution['workload']['workload_sha256'] == WORKLOAD and execution['workload']['labels_sha256'] == LABELS
    jobs = {job['name']: job for receipt in (execution, rewrite) for job in receipt['arms']}
    assert len({job['config_sha256'] for job in jobs.values()}) == 1
    for receipt in (execution, rewrite):
        assert receipt['status'] == 'finished' and receipt['engine_identity_preserved'] and receipt['loopback_ports_clean']
        for job in receipt['arms']:
            assert job['concurrency'] == 64 and job['seconds'] == 600 and job['exit_code'] == 0
    d_file = REWRITE / 'direct-requests.safe.jsonl.gz'
    g_file = REWRITE / 'gateway-requests.safe.jsonl.gz'
    phase_file = PHASE / 'candidate-requests.safe.jsonl.gz'
    data = {name: index(read(path), 'session') for name, path in
            (('direct', d_file), ('gateway', g_file), ('candidate', phase_file))}
    assert digest(d_file) == execution['reference'][d_file.name] == rewrite['direct_reference']['ledger_sha256']
    assert digest(g_file) == execution['reference'][g_file.name]
    assert digest(REWRITE / 'execution.safe.json') == execution['reference']['receipt_sha256']
    archived = b['arms'] | a['arms']
    arms = {name: c64_arm(list(rows.values()), archived[name]) for name, rows in data.items()}
    pairs = {name: c64_pair(data[left], data[right]) for name, left, right in (
        ('d_g_phase', 'direct', 'candidate'), ('d_g_rewrite', 'direct', 'gateway'),
        ('g_rewrite_g_phase', 'gateway', 'candidate'))}
    for key, saved in (('d_g_phase', a['against_direct']), ('d_g_rewrite', b['paired'])):
        pair = pairs[key]
        compare_recorded(pair, saved, ('shared', 'shared_completed', 'common_origins', 'common_origin_token_mismatch'))
        for i in (0, 1):
            assert pair['ttft_ms'][i]['p99'] == saved['ttft_p99_ms'][i]
            assert math.isclose(pair['common_origin_tpot_ms'][i]['mean'], saved['common_origin_tpot_mean_ms'][i])

    requested = list(data['candidate'].values())
    origin = [r for r in requested if r['origin']]
    for r in origin:
        upstream = r['upstream_first_visible_ttft_ms']
        dispatch = r['gateway_dispatch_started_elapsed_ms']
        assert 0 < upstream and 0 <= dispatch
        r['outside_upstream_ms'] = r['ttft_ms'] - upstream
        r['unexplained_client_ms'] = r['outside_upstream_ms'] - dispatch
    slow = tail(requested, 'ttft_ms')
    keys = ('ttft_ms', 'upstream_first_visible_ttft_ms', 'gateway_dispatch_started_elapsed_ms',
            'outside_upstream_ms', 'unexplained_client_ms', 'queue_wait_ms')
    for r in slow:
        r['full_window_tail'] = True
    attribution = {
        'origin_all': stages(origin, keys), 'full_window_tail': stages(slow, keys),
        'tail_paths': dict(Counter(r['path'] for r in slow)),
        'tail_sessions': [r['session'] for r in slow],
        'tail_origin': stages([r for r in slow if r['origin']], keys),
        'negative_client_residual': sum(r['unexplained_client_ms'] < 0 for r in origin),
        'zero_hit_ttft': stats(r['ttft_ms'] if r['origin'] else 0 for r in requested),
        'zero_hit_and_outside_upstream': stats(r['upstream_first_visible_ttft_ms'] if r['origin'] else 0
                                               for r in requested),
        'native_engine_phase_histograms': a['arms']['candidate']['engine_phases'],
        'routing': a['prefill_phase_route'],
        'rewrite_archived_canary': b['paired']['rewrite'],
    }
    config = {'workload': execution['workload'], 'engine_receipts': execution['origin_start'],
              'archived_jobs': jobs, 'baseline_receipt_sha256': execution['baseline_receipt_sha256'],
              'patch_sha256': execution['patch_sha256'],
              'prefill_phase_env_verified': execution['prefill_phase_env_verified'],
              'gateway_builds': {'candidate': execution['experiment_gateway_sha256'],
                                 'gateway': rewrite['experiment_gateway_sha256']},
              'engine_identity_preserved': True, 'loopback_ports_clean': True}
    return {'arms': arms, 'pairs': pairs, 'attribution': attribution, 'config': config}, data


def with_native_residuals(row):
    row['frontend_and_ipc_residual_ms'] = (
        row['native_frontend_ttft_ms'] - row['native_waiting_ms'] - row['native_prefill_ms'])
    row['client_minus_native_ms'] = row['client_ttft_ms'] - row['native_frontend_ttft_ms']
    row['unexplained_client_ms'] = row['client_ttft_ms'] - row['native_waiting_ms'] - row['native_prefill_ms']
    return row


def join_cuda(rows, raw):
    anchors = index([r for r in raw if 'anchor' in r], 'anchor')
    assert set(anchors) == {'anchor_start', 'anchor_end'}
    start, end = anchors['anchor_start'], anchors['anchor_end']
    assert start['gpu_ms'] == 0 and end['gpu_ms'] > 0
    lo = (start['cpu_lo_ns'] + start['cpu_hi_ns']) / 2
    hi = (end['cpu_lo_ns'] + end['cpu_hi_ns']) / 2
    scale = (hi - lo) / (end['gpu_ms'] * 1e6)
    bracket = max((r['cpu_hi_ns'] - r['cpu_lo_ns']) / 1e6 for r in anchors.values())
    assert 0 <= bracket < 1 and abs(scale - 1) < .002
    batches = index([r for r in raw if 'batch' in r], 'batch')
    stamps = index([s | {'batch': r['batch']} for r in batches.values() for s in r['requests']], 'internal_id')
    assert set(stamps) == {r['internal_id'] for r in rows} and len(stamps) == len(rows)
    prompts = Counter()
    for r in rows:
        batch, stamp = batches[r['batch']], stamps[r['internal_id']]
        assert all(r[key] == stamp[key] for key in ('batch', 'scheduled_ns', 'engine_token_ns'))
        entry, begin, finish = (batch[key] for key in ('entry_gpu_ms', 'forward_start_gpu_ms', 'forward_end_gpu_ms'))
        assert 0 < entry <= begin < finish < end['gpu_ms']
        r['batch_tokens'] = batch['batch_tokens']
        entry_cpu, begin_cpu, finish_cpu = (lo + ms * scale * 1e6 for ms in (entry, begin, finish))
        times = {
            'scheduled_to_worker_ms': (batch['worker_entry_ns'] - stamp['scheduled_ns']) / 1e6,
            'worker_to_stream_ms': (entry_cpu - batch['worker_entry_ns']) / 1e6,
            'stream_to_forward_ms': (begin_cpu - entry_cpu) / 1e6,
            'gpu_forward_ms': batch['forward_elapsed_gpu_ms'],
            'forward_to_engine_token_ms': (stamp['engine_token_ns'] - finish_cpu) / 1e6,
        }
        assert math.isclose(times['gpu_forward_ms'], finish - begin, abs_tol=.012)
        assert r['completion_tokens'] > 1
        times['native_tpot_ms'] = r['native_decode_ms'] / (r['completion_tokens'] - 1)
        compare_recorded(times, r, (*PHASE_FIELDS, 'native_tpot_ms'))
        r.update(times)
        r['prefill_closure_ms'] = r['native_prefill_ms'] - sum(times[k] for k in PHASE_FIELDS)
        assert abs(r['prefill_closure_ms']) < .75 and min(times.values()) > -.75
        prompts[r['batch']] += r['prompt_tokens']
        with_native_residuals(r)
    for key, batch in batches.items():
        assert batch['prefill_requests'] == len(batch['requests'])
        assert prompts[key] == batch['prefill_tokens']
        assert batch['batch_tokens'] == batch['prefill_tokens'] + batch['decode_requests']
    return batches, {'batches': len(batches), 'clock_scale': scale, 'max_anchor_bracket_ms': bracket,
                     'anchor_span_seconds': (hi - lo) / 1e9,
                     'negative_gpu_entry_intervals': sum(r['worker_to_stream_ms'] < 0 for r in rows)}


def raw_scope(rows, batches):
    unique = [batches[key] for key in sorted({r['batch'] for r in rows})]
    return {
        'requests': len(rows), 'correct': sum(r['correct'] for r in rows), 'batches': len(unique),
        'batch_prefill_tokens_total': sum(b['prefill_tokens'] for b in unique),
        'batch_decode_requests_total': sum(b['decode_requests'] for b in unique),
        'batch_prefill_tokens': stats(b['prefill_tokens'] for b in unique),
        'batch_decode_requests': stats(b['decode_requests'] for b in unique),
        'batch_tokens': stats(b['batch_tokens'] for b in unique),
        'prompt_tokens': stats(r['prompt_tokens'] for r in rows),
        'phases': stages(rows, ASYNC_FIELDS),
    }


def band(rows, low, high):
    return [r for r in rows if low <= r['prompt_tokens'] <= high]


def async_arm(name):
    directory = ASYNC / name
    saved = read(directory / 'arm.safe.json')
    rows = read(directory / 'requests.safe.jsonl')
    by_session = index(rows, 'session')
    batches, coverage = join_cuda(rows, read(directory / 'batches.safe.jsonl'))
    blocks = {block: sorted((r for r in rows if r['block'] == block), key=lambda r: r['index'])
              for block in ('sample_a', 'sample_b')}
    assert all([r['index'] for r in b] == list(range(640)) for b in blocks.values())
    assert saved['mode'] == name and saved['requests'] == saved['correct'] == len(rows) == 1280
    assert all(r['correct'] for r in rows) and saved['gpu4_released']
    compare_recorded(coverage, saved['coverage'], coverage)
    steady = [r for r in rows if r['index'] >= 32]
    scopes = {'all': rows, 'steady': steady}
    result = {'coverage': coverage, 'gpu4_released': saved['gpu4_released'],
              'seconds_by_block': saved['seconds_by_block']}
    for label, selection in scopes.items():
        summary = raw_scope(selection, batches)
        for key in saved[label]:
            compare_recorded(summary['phases'][key], saved[label][key], ('n', 'mean', 'p50', 'p99'))
        summary['per_prompt'] = {name: raw_scope(band(selection, lo, hi), batches) for name, lo, hi in (
            ('80–120', 80, 120), ('<80', 0, 79), ('>120', 121, math.inf))}
        summary['per_batch_size'] = {
            label: raw_scope([r for r in selection if lo <= r['batch_tokens'] <= hi], batches)
            for label, (lo, hi) in zip(('≤128', '129–256', '257–512', '513–1024', '1025–1599', '≥1600'), BUCKETS)
        }
        slow = tail(selection, 'client_ttft_ms')
        summary['tail'] = raw_scope(slow, batches) | {'sessions': [r['session'] for r in slow]}
        result[label] = summary
    result['blocks'] = {name: {key: raw_scope(subset, batches) for key, subset in (
        ('all', block), ('opening', block[:32]), ('steady', block[32:]))} for name, block in blocks.items()}
    result['rps'] = len(rows) / sum(saved['seconds_by_block'].values())
    compare_recorded(result, {'rps': saved['requests_per_s']}, ('rps',))
    result['batch_budget_exposure'] = {str(limit): {
        'batches': sum(b['batch_tokens'] > limit for b in batches.values()),
        'requests': sum(r['batch_tokens'] > limit for r in rows),
        'steady_tail_requests': sum(r['batch_tokens'] > limit for r in tail(steady, 'client_ttft_ms')),
    } for limit in (256, 512, 2048)}
    result['steady_ttft_minus_entire_post_forward_ms'] = stats(
        r['client_ttft_ms'] - r['forward_to_engine_token_ms'] for r in steady)
    return result, by_session, batches


def async_ab():
    configs = read(ASYNC / 'comparison.safe.json')
    assert configs['archived_origin_receipt_sha256'] == digest(PHASE / 'execution.safe.json')
    assert configs['original_engines_preserved'] and configs['gpu4_released']
    on, ids_on, b_on = async_arm('async_on')
    off, ids_off, b_off = async_arm('async_off')
    assert ids_on.keys() == ids_off.keys()
    assert all(all(ids_on[s][k] == ids_off[s][k] for k in ('block', 'index', 'prompt_tokens')) for s in ids_on)
    on_tail = {}
    for key in ('all', 'steady'):
        ids = on[key]['tail']['sessions']
        on_tail[key] = {'async_on': raw_scope([ids_on[s] for s in ids], b_on),
                        'async_off': raw_scope([ids_off[s] for s in ids], b_off),
                        'sessions': ids}
    for arm in ('async_on', 'async_off'):
        for key, expected in configs['same_async_on_tail'][arm].items():
            compare_recorded(on_tail['steady'][arm]['phases'][key], expected, ('n', 'mean', 'p99'))
    config = {k: v for k, v in configs.items() if k != 'same_async_on_tail'}
    config['instrumentation_sha256'] = {}
    for name in ('run_async_ab.py', 'batch_clock.py'):
        path = ASYNC.parent / name
        audited_bytes(path)
        config['instrumentation_sha256'][name] = digest(path)
    return {'config': config, 'async_on': on, 'async_off': off, 'same_async_on_tail': on_tail,
            'missing_on': 0, 'missing_off': 0, 'duplicate_ids': 0,
            'completion_token_mismatch': sum(ids_on[s]['completion_tokens'] != ids_off[s]['completion_tokens']
                                             for s in ids_on)}, (ids_on, ids_off, b_on, b_off)


def native_only():
    saved = read(NATIVE / 'native-clock-results.safe.json')
    rows = read(NATIVE / 'native-clock-requests.safe.jsonl')
    assert saved['gpu4_released'] and saved['original_engines_preserved']
    assert saved['original_receipt_sha256'] == digest(PHASE / 'execution.safe.json')
    result = {key: saved[key] for key in ('gpu4_released', 'original_engines_preserved', 'archive_batches',
                                         'original_receipt_sha256')}
    for r in rows:
        prior = r['frontend_and_ipc_residual_ms']
        with_native_residuals(r)
        assert math.isclose(prior, r['frontend_and_ipc_residual_ms'], rel_tol=1e-8, abs_tol=1e-6)
    for concurrency in (1, 16):
        all_rows = [r for r in rows if r['concurrency'] == concurrency]
        index(all_rows, 'session')
        name = f'c{concurrency}'
        assert len(all_rows) == saved['clock_samples'][name]['requests']
        ranges = {'all': all_rows}
        if concurrency == 16:
            ranges['steady'] = all_rows[32:]
        result[name] = {label: {'correct': sum(r['correct'] for r in subset),
                                'phases': stages(subset, NATIVE_FIELDS),
                                'prompt_80_120': stages(band(subset, 80, 120), NATIVE_FIELDS),
                                'gpu_forward_ms': None, 'batch_scope': None} for label, subset in ranges.items()}
    return result


def short_window():
    result = read(SHORT / 'blend-confirm-verified.safe.json')
    for pair in result['pairs']:
        path = SHORT / pair['receipt']
        read(path)
        assert digest(path) == pair['receipt_sha256']
    opening = read(SHORT / 'native-blend-time-tail.safe.json')['direct_tail_above_own_p95']
    return result | {'direct_opening_tail_above_p95': opening}


def write_joined(c64_data, async_data):
    allowed = ('seq', 'cohort', 'start', 'end', 'http', 'complete', 'correct', 'cancelled', 'origin',
               'cached', 'path', 'tokens', 'ttft_ms', 'tpot_ms', 'gateway_dispatch_started_elapsed_ms',
               'upstream_first_visible_ttft_ms', 'outside_upstream_ms', 'unexplained_client_ms',
               'queue_wait_ms', 'full_window_tail')
    ids_on, ids_off, b_on, b_off = async_data
    with (OUT / 'joined-requests.safe.jsonl.gz').open('wb') as target:
        with gzip.GzipFile(filename='', mode='wb', fileobj=target, mtime=0) as file:
            def emit(row):
                file.write((json.dumps(row, ensure_ascii=True, separators=(',', ':')) + '\n').encode('utf-8'))

            for sid in sorted(set().union(*(arm.keys() for arm in c64_data.values()))):
                arms = {name: {field: arm[sid][field] for field in allowed if field in arm[sid]}
                        for name, arm in c64_data.items() if sid in arm}
                emit({'dataset': 'c64', 'session': sid, 'arms': arms})
            for sid, on in ids_on.items():
                off = ids_off[sid]
                arms = {}
                for mode, row, batch in (('async_on', on, b_on[on['batch']]), ('async_off', off, b_off[off['batch']])):
                    arms[mode] = row | {k: batch[k] for k in ('prefill_requests', 'prefill_tokens', 'decode_requests')}
                emit({'dataset': 'c16', 'session': sid, 'arms': arms})


def main():
    c64_result, c64_data = c64()
    async_result, async_data = async_ab()
    result = {'ttft_primary': '600-second whole window with opening and drain',
              'ttft_threshold_ratio': .70, 'common_origin_tpot_threshold_ratio': .80,
              'quantile': 'nearest rank', 'c64': c64_result, 'c16_async': async_result,
              'native_only': native_only(), 'short_window': short_window(), 'source_sha256': SOURCES}
    write_joined(c64_data, async_data)
    (OUT / 'results.safe.json').write_text(json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(f"OK: {', '.join(f'{k}={len(v)}' for k, v in c64_data.items())}; C16={len(async_data[0])} aligned")


if __name__ == '__main__':
    main()
