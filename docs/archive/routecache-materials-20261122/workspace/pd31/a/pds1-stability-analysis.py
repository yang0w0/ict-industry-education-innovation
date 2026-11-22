"""Read-only 100s screening time series; no services or HTTP."""
import collections
import csv
from importlib.util import module_from_spec, spec_from_file_location
import json
from pathlib import Path
import time

OUT = Path(__file__).resolve().parent
spec = spec_from_file_location('joint480', OUT / 'joint480-analysis.py')
m = module_from_spec(spec)
spec.loader.exec_module(m)
RUN = OUT.parent.parent / 'pds1/run'


def describe(rows):
    repeat = [r for r in rows if r['kind'] != 'novel']
    new = [r for r in rows if r['kind'] == 'novel']
    origin = [r for r in rows if r['status'] != 'HIT']
    return {'n': len(rows), 'NEW_n': len(new), 'REPEAT_n': len(repeat),
            'HIT_n': sum(r['status'] == 'HIT' for r in rows),
            'repeat_hit_fraction': sum(r['status'] == 'HIT' for r in repeat)/len(repeat) if repeat else None,
            'low_margin_n': sum(r['reason'] == 'low_margin' for r in rows),
            'ttft_ms': m.stat([r['ttft_ms'] for r in rows]),
            'NEW_window_tpot_ms': m.stat([r['window_tpot_ms'] for r in new]),
            'origin_queue_ms': m.stat([r['queue_ms'] for r in origin]),
            'origin_decode_wall_per_unit_ms': m.stat([r['decode_per_unit_ms'] for r in origin]),
            'semantic_query_ms': m.stat([r['query_ms'] for r in rows]),
            'candidate_count': m.stat([r['candidates'] for r in rows]),
            'lateness_ms': m.stat([r['lateness_ms'] for r in rows]),
            'reasons': dict(collections.Counter(r['reason'] for r in rows))}


def main():
    start = time.monotonic()
    summary = json.loads((RUN/'summary.json').read_text(encoding='utf-8'))
    plan = json.loads((RUN/'frozen-plan.json').read_text(encoding='utf-8'))
    assert summary['complete'] and summary['first_failure'] is None and summary['source_audit']['evidence_valid']
    phase = next(p for p in plan['phases'] if p['name'] == 'formal')
    tracep = Path(phase['trace_path'])
    assert m.ident(tracep)['sha256'] == phase['trace_sha256']
    trace = {r['i']: r for r in map(json.loads, tracep.read_text(encoding='utf-8').splitlines())}
    lp = RUN/'runtime/logs/gateway-business.log'
    logs = {}
    for line in lp.read_text(encoding='utf-8').splitlines():
        if line.startswith('{'):
            log = json.loads(line)
            if log.get('request_id'):
                assert log['request_id'] not in logs
                logs[log['request_id']] = log
    with (RUN/'formal/requests.csv').open(encoding='utf-8-sig', newline='') as f:
        cs = list(csv.DictReader(f))
    assert len(cs) == len(trace) == phase['count'] == 2400
    rows = []
    for c in cs:
        assert c['terminal_class'] == 'success' and c['response_complete'] == 'true' and c['status_code'] == '200'
        t, log = trace[int(c['trace_index'])], logs[c['request_id']]
        assert c['kind'] == t['kind'] and c['intent_id'] == t['intent_id']
        assert c['cache_status'] == log['cache_status']
        stages = log['l3_diagnostic']['stages']
        local = next((s for s in stages if s['stage'] == 'stage1'), {})
        score = next((s for s in stages if s['stage'] == 'scoring'), {})
        r = {'trace_index': int(c['trace_index']), 'planned_ms': t['at_ms'], 'intent': c['intent_id'],
             'kind': c['kind'], 'status': c['cache_status'], 'layer': c['cache_layer'], 'N': int(c['completion_tokens']),
             'ttft_ms': int(c['first_content_elapsed_ns'])/1e6,
             'window_tpot_ms': float(c['client_tpot_valid_ms']) if c['client_tpot_valid_ms'] else None,
             'queue_ms': log.get('stage_queue_wait_ms'), 'decode_per_unit_ms': log.get('service_curve_tpot_ms') if log.get('service_curve_tpot_valid') else None,
             'query_ms': log['semantic_query_ms'], 'reason': log['semantic_reason'],
             'candidates': local.get('candidate_count'), 'margin': score.get('margin'),
             'lateness_ms': int(c['dispatch_lag_ns'])/1e6}
        if c['kind'] == 'novel':
            assert c['cache_status'] in ['MISS', 'BYPASS']
        if c['cache_status'] == 'HIT':
            assert c['cache_layer'] == 'L3' and log['semantic_reason'] == 'accepted'
        rows.append(r)
    rows.sort(key=lambda r: r['planned_ms'])
    buckets = []
    for start_ms in range(0, 100000, 10000):
        rs = [r for r in rows if start_ms <= r['planned_ms'] < start_ms+10000]
        assert len(rs) == 240
        byintent = {s: describe([r for r in rs if r['intent'] == s and r['kind'] != 'novel']) for s in ['S1', 'S2', 'S3', 'S4']}
        buckets.append({'start_ms': start_ms, 'end_ms': start_ms+10000, 'statistics': describe(rs), 'REPEAT_by_intent': byintent})
    intents = {s: describe([r for r in rows if r['intent'] == s and r['kind'] != 'novel']) for s in ['S1', 'S2', 'S3', 'S4']}
    baseline = json.loads((OUT/'joint480-review.json').read_text(encoding='utf-8'))
    first = {r['trace_index']: r for r in rows if r['planned_ms'] < 20000}
    prior = next(f for f in baseline['faces'] if f['name'] == 'pdo3')
    changes = [{'trace_index': r['trace_index'], 'old_reason': r['semantic_reason'], 'new_reason': first[r['trace_index']]['reason']} for r in prior['rows'] if r['semantic_reason'] != first[r['trace_index']]['reason']]
    capture = summary['stack_close']['native_capture']
    result = {'schema': 'pds1_100second_stability_review_v1', 'created_unix_ns': time.time_ns(),
              'aggregate': describe(rows), 'REPEAT_by_intent': intents, 'ten_second_arrival_cohorts': buckets,
              'same_first480_reason_changes_vs_pdo3': changes, 'capture': capture, 'resources': summary['resources'],
              'source_audit': summary['source_audit'], 'formal_admission': False,
              'inputs': [m.ident(p) for p in [RUN/'summary.json', RUN/'frozen-plan.json', RUN/'formal/requests.csv', lp, tracep, OUT/'joint480-review.json']],
              'limits': ['CSV/access-log stage decomposition; source/raw validity is referenced to immutable actual audit, not independently replayed by this script.',
                         '10s buckets use frozen scheduled arrival time, not event-time queue gauges.',
                         'Changing semantic surfaces and within-run profile learning are confounded with time; no causal drift inference from cohort quantiles alone.',
                         '100s only; no 600s stability/performance qualification; actual per-request N retained.',
                         'retired/refresh count not instrumented; no zero inferred.'],
              'rows': rows, 'analysis_elapsed_seconds': time.monotonic()-start}
    p = OUT/'pds1-stability-review.json'
    assert not p.exists()
    p.write_text(json.dumps(result, ensure_ascii=False, indent=2)+'\n', encoding='utf-8')
    print(json.dumps({'artifact': m.ident(p), 'aggregate': result['aggregate'], 'intents': {k:{a:b for a,b in v.items() if a in ['n','HIT_n','low_margin_n','repeat_hit_fraction']} for k,v in intents.items()},
                      'buckets': [{'start_s': b['start_ms']//1000, 'TTFTP99': b['statistics']['ttft_ms']['p99'], 'NEWp99': b['statistics']['NEW_window_tpot_ms']['p99'],
                                   'HIT': b['statistics']['HIT_n'], 'lowmargin': b['statistics']['low_margin_n'],
                                   'intents': {k:[v['HIT_n'],v['low_margin_n']] for k,v in b['REPEAT_by_intent'].items()}} for b in buckets],
                      'first480_reason_changes': len(changes)}, ensure_ascii=False))


if __name__ == '__main__':
    main()
