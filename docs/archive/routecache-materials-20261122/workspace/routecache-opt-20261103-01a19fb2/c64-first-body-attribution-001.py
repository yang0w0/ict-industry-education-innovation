"""Closed C64 population attribution only. No service, build or load is started."""
from pathlib import Path
from collections import Counter
import csv, gzip, hashlib, json, math, statistics

BASE = Path(__file__).resolve().parent
BATCH = BASE / 'matrix-w8-001/batches/c064-gateway'
PREFIX = BASE / 'c64-first-body-attribution-001'


def sha(path):
    with Path(path).open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def read(path):
    return json.loads(Path(path).read_text('utf-8'))


def lines(path):
    with gzip.open(path, 'rt', encoding='utf-8') as stream:
        for line in stream:
            yield json.loads(line)


def scalar(metric):
    if not metric or type(metric.get('value')) not in (float, int):
        return None
    factor = {'ms': 1, 's': 1000, 'us': .001, 'ns': .000001}.get(metric.get('unit'))
    value = metric['value']
    return value * factor if factor is not None and math.isfinite(value) else None


def stats(values):
    values = sorted(v for v in values if v is not None)
    if not values:
        return {'count': 0, 'mean': None, 'p99': None}
    return {'count': len(values), 'mean': statistics.fmean(values),
            'p50': values[math.ceil(.5 * len(values)) - 1],
            'p95': values[math.ceil(.95 * len(values)) - 1],
            'p99': values[math.ceil(.99 * len(values)) - 1],
            'min': values[0], 'max': values[-1]}


def linear99(values):
    values = sorted(values)
    index = .99 * (len(values) - 1)
    lower = math.floor(index)
    return values[lower] + (index - lower) * (values[math.ceil(index)] - values[lower])


def elapsed(event):
    value = event.get('elapsed_ns') if isinstance(event, dict) else None
    return value / 1e6 if type(value) is int else None


def run():
    paths = [BATCH / 'matrix-integrity-verification.json',
             BATCH / 'artifacts/profile_export.jsonl.gz',
             BATCH / 'artifacts/profile_export_aiperf.json',
             BATCH / 'native/mock.stderr.log.gz',
             BASE / 'matrix-w8-001/report-c064/O-requests.csv',
             BASE / 'matrix-w8-001/c064-pair-independent-review-v1.json',
             BASE / 'execution-scope-c64-only-v1.json', BASE / 'load-ledger.jsonl',
             Path(__file__)]
    before = {str(p): sha(p) for p in paths}
    gate = read(paths[0])
    assert gate['passed'] is True and read(paths[5])['accepted_integrity'] is True
    with paths[4].open(encoding='utf-8-sig', newline='') as stream:
        requests = list(csv.DictReader(stream))
    processed = {r['metadata']['x_request_id']: r for r in lines(paths[1])}
    observations = {r['request_id']: r for r in gate['gateway_scalar_observations']['scalar_records']}
    mock = {}
    with gzip.open(paths[3], 'rt', encoding='utf-8') as stream:
        for line in stream:
            if '{' not in line:
                continue
            try:
                event = json.loads(line[line.index('{'):])
            except json.JSONDecodeError:
                continue
            if event.get('event') != 'mock_request_stages':
                continue
            identity = event['request_id']
            assert identity not in mock
            mock[identity] = event
    assert len(requests) == len(processed) == len(observations) == gate['issued_count'] == 1981
    rows, coverage = [], Counter()
    counterfactual = []
    for request in requests:
        metrics = processed[request['client_uuid']]['metrics']
        ttft = scalar(metrics.get('time_to_first_token'))
        assert ttft is not None
        observation = observations[request['response_request_id']]
        row = {'label_id': request['label_id'], 'request_id': request['response_request_id'],
               'cohort': request['cohort'], 'path': request['path'],
               'semantic_reason': observation['semantic_reason'], 'native_TTFT_ms': ttft,
               'native_connecting_ms': scalar(metrics.get('http_req_connecting')),
               'native_blocked_ms': scalar(metrics.get('http_req_blocked')),
               'native_waiting_first_HTTP_byte_ms': scalar(metrics.get('http_req_waiting'))}
        if request['path'] == 'MISS':
            gw = observation['gateway_observation']
            attempts = gw['attempts']
            assert len(attempts) == 1
            stamps = [elapsed(attempts[0].get('adapter_dispatch')),
                      elapsed(attempts[0].get('wrote_request_last')),
                      elapsed(gw.get('upstream_first_visible')),
                      elapsed(gw.get('downstream_first_visible_flush_return'))]
            if any(v is None for v in stamps):
                coverage['missing_gateway_stamp'] += 1
                counterfactual.append(None)
            else:
                a, b, c, d = stamps
                row.update(gateway_pre_dispatch_ms=a, dispatch_to_write_ms=b-a,
                           written_to_upstream_body_ms=c-b, upstream_body_to_flush_ms=d-c,
                           client_signed_residual_ms=ttft-d,
                           zero_gateway_overhead_fixed_upstream_TTFT_ms=ttft-a-(b-a)-(d-c))
                counterfactual.append(row['zero_gateway_overhead_fixed_upstream_TTFT_ms'])
                coverage['gateway_partition_complete'] += 1
            stage = mock[request['response_request_id']]
            assert stage['stream'] is True and stage['status'] == 'completed'
            assert stage['output_work_units'] == int(request['output_Mock_units'])
            row.update(mock_queue_ms=stage['queue_wall_ms'], mock_prefill_ms=stage['prefill_wall_ms'],
                       mock_prefill_end_to_first_content_ms=stage['first_content_elapsed_ms']-stage['prefill_end_elapsed_ms'],
                       mock_first_content_elapsed_ms=stage['first_content_elapsed_ms'])
            if 'written_to_upstream_body_ms' in row:
                row['upstream_signed_residual_ms'] = row['written_to_upstream_body_ms']-stage['first_content_elapsed_ms']
            coverage['mock_streaming_generation_matched'] += 1
        else:
            counterfactual.append(ttft)
        rows.append(row)
    fields = sorted(set().union(*(row.keys() for row in rows)))
    groups = {}
    duration_fields = [f for f in fields if f.endswith('_ms')]
    for name, selected in [('ALL', rows), ('NEW', [r for r in rows if r['cohort']=='NEW']),
                           ('MISS', [r for r in rows if r['path']=='MISS']),
                           ('REPEAT/MISS', [r for r in rows if r['cohort']=='REPEAT' and r['path']=='MISS'])]:
        groups[name] = {'requests': len(selected), 'metrics_ms': {f: stats([r.get(f) for r in selected]) for f in duration_fields}}
    original = read(paths[2])['time_to_first_token']['p99']
    reconstructed = linear99([r['native_TTFT_ms'] for r in rows])
    assert abs(original-reconstructed) < 1e-6
    assert coverage['mock_streaming_generation_matched'] == 1530
    assert sum(r['cohort']=='NEW' for r in rows) == 991
    result = {'scope': 'Closed singleMock C64 population, no new test or candidate',
              'previous_goal_turn_classification': 'progress: independent paired evidence and C64-only authorization persisted',
              'source_sha256': before, 'coverage': dict(coverage), 'groups': groups,
              'semantic_reason_requests': dict(Counter(r['semantic_reason'] for r in rows if r['path']=='MISS')),
              'original_native_TTFT_P99_ms': original, 'linear_reconstruction_ms': reconstructed,
              'conditional_zero_observed_gateway_overhead_P99_ms': None if None in counterfactual else linear99(counterfactual),
              'conditions': ['Upstream work, arrival and service trajectory held fixed; no universal bound on legal gateway strategies.',
                             'Gateway four intervals are a same-request same-clock partition. Separate native connecting/blocked metrics are not added to it.',
                             'Signed client/upstream residuals retain negative values and include boundary/scheduling/clock-rate effects; they are not pure network delays.',
                             'HTTP first byte differs from first content; full HTTP resource release remains unmeasured.',
                             'Duration distribution quantiles are nearest-rank; primary nativeTTFTP99 reconstruction uses linear(n-1).99.',
                             'Missing stamps remain missing. No missing time is filled with0.'],
              'new_load_or_build': False, 'charged_seconds': 37512, 'protected_hold_seconds': 14640,
              'performance_acceptance': False}
    assert before == {str(p): sha(p) for p in paths}
    with PREFIX.with_suffix('.csv').open('x', encoding='utf-8-sig', newline='') as stream:
        writer = csv.DictWriter(stream, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)
    with PREFIX.with_suffix('.json').open('x', encoding='utf-8') as stream:
        json.dump(result, stream, ensure_ascii=False, indent=2)
        stream.write('\n')
    return result


if __name__ == '__main__':
    value = run()
    print(json.dumps({'coverage': value['coverage'], 'NEW': value['groups']['NEW'],
                      'original_P99': value['original_native_TTFT_P99_ms'],
                      'zero_observed_overhead_P99': value['conditional_zero_observed_gateway_overhead_P99_ms']}))
