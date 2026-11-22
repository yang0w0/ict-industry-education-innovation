"""Offline joint screening analysis. No HTTP, services, or production edits."""
import base64
from collections import Counter, defaultdict
import csv
import gzip
import hashlib
import json
import math
from pathlib import Path
import statistics
import time

OUT = Path(__file__).resolve().parent
ROOT = OUT.parent.parent


def ident(p):
    h = hashlib.sha256()
    with p.open('rb') as f:
        for b in iter(lambda: f.read(1024 * 1024), b''):
            h.update(b)
    return {'path': str(p), 'bytes': p.stat().st_size, 'sha256': h.hexdigest()}


def stat(values):
    a = sorted(v for v in values if v is not None)
    if not a:
        return {'n': 0, 'p50': None, 'p95': None, 'p99': None, 'max': None, 'mean': None}
    return {'n': len(a), 'min': a[0], 'p50': a[math.ceil(.5*len(a))-1],
            'p95': a[math.ceil(.95*len(a))-1], 'p99': a[math.ceil(.99*len(a))-1],
            'max': a[-1], 'mean': statistics.mean(a)}


def read_face(name, role):
    run = ROOT / name / 'run'
    summary = json.loads((run / 'summary.json').read_text(encoding='utf-8-sig'))
    assert summary.get('complete', summary.get('exploration_complete')) and summary['first_failure'] is None
    with (run / 'formal/requests.csv').open(encoding='utf-8-sig', newline='') as f:
        cs = list(csv.DictReader(f))
    assert len(cs) == 480
    by = {(x['run_id'], int(x['trace_index']), int(x['index'])): x for x in cs}
    access = {}
    lp = run / 'runtime/logs/gateway-business.log'
    if lp.exists():
        for line in lp.read_text(encoding='utf-8').splitlines():
            if not line.startswith('{'):
                continue
            v = json.loads(line)
            if v.get('request_id'):
                assert v['request_id'] not in access
                access[v['request_id']] = v
    rows = []
    seen = set()
    with gzip.open(run / 'formal/responses.jsonl.gz', 'rt', encoding='utf-8') as f:
        for line in f:
            raw = json.loads(line)
            key = (raw['run_id'], raw['trace_index'], raw['index'])
            assert key in by and key not in seen
            seen.add(key)
            c = by[key]
            assert c['terminal_class'] == 'success' and c['status_code'] == '200' and c['response_complete'] == 'true'
            entity = base64.b64decode(raw['response_entity_base64'], validate=True)
            request = base64.b64decode(raw['request_body_base64'], validate=True)
            assert hashlib.sha256(entity).hexdigest() == raw['response_entity_sha256']
            assert hashlib.sha256(request).hexdigest() == raw['request_body_sha256']
            req = json.loads(request)
            assert req['stream'] and req['max_tokens'] == 512 and req['temperature'] == 0
            data = [s[5:].strip() for s in entity.decode('utf-8').replace('\r\n', '\n').splitlines() if s.startswith('data:')]
            assert data[-1] == '[DONE]' and data.count('[DONE]') == 1
            events = [json.loads(s) for s in data[:-1]]
            usages = [e['usage'] for e in events if e.get('usage')]
            assert usages and usages[-1]['completion_tokens'] == int(c['completion_tokens'])
            diagnostics = [e['mock_diagnostic'] for e in events if 'mock_diagnostic' in e]
            n = int(c['completion_tokens'])
            log = access.get(c['request_id'], {})
            headers = {k.lower(): v for k, v in raw['response_headers_redacted'].items()}
            row = {'trace_index': int(c['trace_index']), 'kind': c['kind'], 'request_id': c['request_id'],
                   'cache_status': c['cache_status'], 'cache_layer': c['cache_layer'], 'N': n,
                   'ttft_ms': int(c['first_content_elapsed_ns'])/1e6,
                   'first_frame_ms': int(c['first_frame_elapsed_ns'])/1e6,
                   'frame_to_content_ms': (int(c['first_content_elapsed_ns'])-int(c['first_frame_elapsed_ns']))/1e6,
                   'window_tpot_ms': float(c['client_tpot_valid_ms']) if c['client_tpot_valid_ms'] else None,
                   'lateness_ms': int(c['dispatch_lag_ns'])/1e6,
                   'prep_ms': int(c['request_prep_elapsed_ns'])/1e6,
                   'connection_wait_ms': int(c['connection_wait_ns'])/1e6,
                   'first_response_byte_ms': int(c['first_response_byte_elapsed_ns'])/1e6,
                   'single_user': len(req['messages']) == 1 and req['messages'][0]['role'] == 'user',
                   'queue_ms': None, 'prefill_ms': None, 'decode_wall_per_unit_ms': None,
                   'semantic_query_ms': log.get('semantic_query_ms'), 'semantic_reason': log.get('semantic_reason'),
                   'stages_ms': {}, 'candidate_count': None}
            if role == 'D':
                stage = dict(s.split('=', 1) for s in headers['x-mock-stage-timing'][0].split(';'))
                assert stage['contract'] == 'mock_stage_v1'
                row['queue_ms'] = float(stage['queue_ms'])
                row['prefill_ms'] = float(stage['prefill_ms'])
                assert c['cache_status'] == ''
            else:
                assert log and log['cache_status'] == c['cache_status']
                if role == 'G':
                    assert c['cache_status'] == 'DISABLED' and not c['cache_layer']
                row['queue_ms'] = log.get('stage_queue_wait_ms')
                row['prefill_ms'] = log.get('stage_prefill_ms')
                for st in log.get('l3_diagnostic', {}).get('stages', []):
                    if 'elapsed_ms' in st:
                        row['stages_ms'].setdefault(st['stage'], []).append(st['elapsed_ms'])
                    if st['stage'] == 'stage1':
                        row['candidate_count'] = st.get('candidate_count')
            if c['cache_status'] != 'HIT':
                assert len(diagnostics) == 1
                d = diagnostics[0]
                assert d['generation_complete'] and d['output_work_units'] == n
                assert d['output_work_unit'] == 'mock_output_work_unit'
                row['decode_wall_per_unit_ms'] = d['decode_wall_ms']/n
                assert abs(row['decode_wall_per_unit_ms']-float(c['mock_decode_valid_ms_per_work_unit'])) < 1e-8
                assert row['queue_ms'] is not None and row['prefill_ms'] is not None
                row['same_request_precontent_residual_ms'] = row['ttft_ms']-row['queue_ms']-row['prefill_ms']
            else:
                assert c['cache_layer'] == 'L3' and not diagnostics
                row['same_request_precontent_residual_ms'] = None
            rows.append(row)
    assert len(seen) == 480
    rows.sort(key=lambda r: r['trace_index'])
    keys = ['ttft_ms', 'window_tpot_ms', 'frame_to_content_ms', 'queue_ms', 'prefill_ms',
            'decode_wall_per_unit_ms', 'same_request_precontent_residual_ms', 'semantic_query_ms',
            'lateness_ms', 'prep_ms', 'connection_wait_ms', 'first_response_byte_ms', 'N']
    subsets = {'all': rows, 'NEW': [r for r in rows if r['kind'] == 'novel'],
               'REPEAT': [r for r in rows if r['kind'] != 'novel'],
               'origin': [r for r in rows if r['cache_status'] != 'HIT'],
               'HIT': [r for r in rows if r['cache_status'] == 'HIT']}
    assert len(subsets['NEW']) == 240
    subsets_stats = {k: {'count': len(v), 'statistics': {m: stat([x[m] for x in v]) for m in keys}} for k, v in subsets.items()}
    stages = defaultdict(list)
    for r in rows:
        for k, values in r['stages_ms'].items():
            stages[k].extend(values)
    capture = summary.get('stack_close', {}).get('native_capture')
    if capture:
        assert capture['capture_valid'] and capture['closed'] and capture['events_dropped'] == 0
    files = [run / s for s in ['summary.json', 'frozen-plan.json', 'formal/requests.csv', 'formal/responses.jsonl.gz', 'formal/requests_control.json', 'mock-status-before.json']]
    if lp.exists():
        files.append(lp)
    return {'name': name, 'role': role, 'formal_count': 480, 'subsets': subsets_stats,
            'cache_statuses': dict(Counter((r['cache_status'] or '<absent>') for r in rows)),
            'semantic_reasons': dict(Counter(r['semantic_reason'] for r in rows if r['semantic_reason'] is not None)),
            'stages_ms': {k: stat(v) for k, v in stages.items()}, 'retired_count_or_refresh_count': None,
            'retired_observability': 'No per-request retired/refresh counter in emitted evidence; absence is not zero.',
            'observer': capture, 'resources': summary['resources'], 'all_single_user': all(r['single_user'] for r in rows),
            'inputs': [ident(p) for p in files], 'rows': rows}


def main():
    started = time.monotonic()
    faces = [read_face(n, role) for n, role in [('pdd1', 'D'), ('pdg1', 'G'), ('pdo2', 'Ooff'), ('pdo3', 'Oon')]]
    base = faces[0]['subsets']
    comparisons = []
    for f in faces[1:]:
        comparisons.append({'face': f['name'], 'ttft_p99_reduction_vs_D': 1-f['subsets']['all']['statistics']['ttft_ms']['p99']/base['all']['statistics']['ttft_ms']['p99'],
                            'NEW_window_p99_reduction_vs_D': 1-f['subsets']['NEW']['statistics']['window_tpot_ms']['p99']/base['NEW']['statistics']['window_tpot_ms']['p99']})
    result = {'schema': 'joint_480_screening_offline_review_v1', 'created_unix_ns': time.time_ns(),
              'quantiles': 'nearest-rank, ceil(p*n)-1; TTFT first nonempty; NEW client first-to-last/(N-1)',
              'faces': faces, 'comparisons': comparisons,
              'limits': ['All four groups are independent 480-prefix screenings, not three alternating 600-second formal rounds.',
                         'Same seed does not pair each request N across cache-skipping/concurrency changes; retain actual N.',
                         'Client precontent residual is same-request TTFT minus queue and prefill, not pure Gateway/observer overhead; it includes first output batch and transport.',
                         'No subtraction of unrelated population quantiles is used as stage attribution.',
                         'Off and on both complete; these runs do not prove graceful caused success or removed cancellation.',
                         'Whole-runner process CPU in observer summary is not isolated proxy CPU.'],
              'offline_analysis_elapsed_seconds': time.monotonic()-started}
    dest = OUT / 'joint480-review.json'
    dest.write_text(json.dumps(result, ensure_ascii=False, indent=2)+'\n', encoding='utf-8')
    print(json.dumps({'path': str(dest), 'sha256': ident(dest)['sha256'], 'comparisons': comparisons,
                      'faces': [{'name': f['name'], 'TTFTp99': f['subsets']['all']['statistics']['ttft_ms']['p99'],
                                 'NEWp99': f['subsets']['NEW']['statistics']['window_tpot_ms']['p99'],
                                 'origin_queue_p99': f['subsets']['origin']['statistics']['queue_ms']['p99'],
                                 'origin_decode_p99': f['subsets']['origin']['statistics']['decode_wall_per_unit_ms']['p99'],
                                 'statuses': f['cache_statuses']} for f in faces]}, ensure_ascii=False))


if __name__ == '__main__':
    main()
