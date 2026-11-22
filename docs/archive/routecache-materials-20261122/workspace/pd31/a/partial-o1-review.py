"""Offline partial diagnostic; the original14400 denominator remains failed."""
import collections
import csv
from importlib.util import module_from_spec, spec_from_file_location
import json
from pathlib import Path
import time

OUT = Path(__file__).resolve().parent
RUN = OUT.parent.parent/'pdv1/run'
spec = spec_from_file_location('joint480', OUT/'joint480-analysis.py')
m = module_from_spec(spec)
spec.loader.exec_module(m)


def describe(rows):
    new = [r for r in rows if r['kind'] == 'novel']
    origin = [r for r in rows if r['cache_status'] != 'HIT']
    return {'observed': len(rows), 'NEW_observed': len(new), 'statuses': dict(collections.Counter(r['cache_status'] for r in rows)),
            'ttft_ms': m.stat([r['ttft_ms'] for r in rows]), 'NEW_window_tpot_ms': m.stat([r['window_tpot_ms'] for r in new]),
            'client_outstanding_at_grant': m.stat([r['client_live_at_grant'] for r in rows]),
            'lateness_ms': m.stat([r['lateness_ms'] for r in rows]),
            'origin_N': m.stat([r['N'] for r in origin]),
            'origin_queue_rule_ms': m.stat([r['queue_rule_ms'] for r in origin]),
            'origin_queue_wall_ms': m.stat([r['queue_wall_ms'] for r in origin]),
            'origin_decode_wall_per_unit_ms': m.stat([r['decode_per_unit_ms'] for r in origin]),
            'paired_client_minus_mock_firstcontent_ms': m.stat([r['paired_residual_ms'] for r in origin]),
            'semantic_query_ms': m.stat([r['query_ms'] for r in rows]),
            'origin_positive_queue_rule': sum(r['queue_rule_ms'] > 0 for r in origin),
            'origin_queue_rule_capped800': sum(r['queue_rule_ms'] == 800 for r in origin),
            'reasons': dict(collections.Counter(r['reason'] for r in rows))}


def main():
    summary = json.loads((RUN/'summary.json').read_text(encoding='utf-8'))
    assert not summary['complete'] and summary['first_failure'] is not None
    plan = json.loads((RUN/'frozen-plan.json').read_text(encoding='utf-8'))
    phase = next(p for p in plan['phases'] if p['name'] == 'formal')
    tp = Path(phase['trace_path'])
    assert m.ident(tp)['sha256'] == phase['trace_sha256']
    trace = {r['i']: r for r in map(json.loads, tp.read_text(encoding='utf-8').splitlines())}
    with (RUN/'formal/requests.csv').open(encoding='utf-8-sig', newline='') as f:
        all_csv = list(csv.DictReader(f))
    cs = [r for r in all_csv if r['dispatch_granted'] == 'true']
    assert len(trace) == phase['count'] == len(all_csv) == 14400 and len(cs) == 3489
    assert all(r['terminal_class'] == 'not_dispatched' for r in all_csv if r['dispatch_granted'] == 'false')
    assert all(r['terminal_class'] == 'success' and r['response_complete'] == 'true' and r['status_code'] == '200' for r in cs)
    wanted = {r['request_id'] for r in cs}
    lp = RUN/'runtime/logs/gateway-business.log'
    access = {}
    with lp.open(encoding='utf-8') as f:
        for line in f:
            if not line.startswith('{'):
                continue
            a = json.loads(line)
            if a.get('request_id') in wanted:
                assert a['request_id'] not in access
                access[a['request_id']] = {k:a.get(k) for k in ['cache_status','semantic_query_ms','semantic_reason','stage_queue_wait_ms','stage_prefill_ms']}
    mp = RUN/'runtime/logs/mock.log'
    mock = {}
    with mp.open(encoding='utf-8') as f:
        for line in f:
            at = line.find('{"event":"mock_request_stages"')
            if at < 0:
                continue
            a = json.loads(line[at:])
            if a.get('request_id') in wanted:
                assert a['request_id'] not in mock and a['status'] == 'completed'
                mock[a['request_id']] = a
    client_live = {}
    live = 0
    edges = []
    for r in cs:
        edges.extend([(int(r['dispatch_granted_elapsed_ns']), 1, r['request_id']), (int(r['terminal_elapsed_ns']), -1, r['request_id'])])
    for _, change, rid in sorted(edges):
        live += change
        if change == 1:
            client_live[rid] = live
        assert live >= 0
    assert live == 0
    rows = []
    for c in cs:
        rid = c['request_id']; a = access[rid]; t = trace[int(c['trace_index'])]
        assert c['kind'] == t['kind'] and c['intent_id'] == t['intent_id'] and c['cache_status'] == a['cache_status']
        r = {'trace_index': int(c['trace_index']), 'planned_ms': t['at_ms'], 'kind': c['kind'], 'intent': c['intent_id'],
             'cache_status': c['cache_status'], 'N': int(c['completion_tokens']), 'ttft_ms': int(c['first_content_elapsed_ns'])/1e6,
             'window_tpot_ms': float(c['client_tpot_valid_ms']) if c['client_tpot_valid_ms'] else None,
             'client_live_at_grant': client_live[rid], 'lateness_ms': int(c['dispatch_lag_ns'])/1e6,
             'query_ms': a['semantic_query_ms'], 'reason': a['semantic_reason'],
             'queue_rule_ms': None, 'queue_wall_ms': None, 'decode_per_unit_ms': None, 'paired_residual_ms': None}
        if c['cache_status'] != 'HIT':
            b = mock[rid]
            assert b['output_work_units'] == r['N'] and abs(b['queue_wall_ms']-a['stage_queue_wait_ms']) < .0001
            r.update(queue_rule_ms=b['queue_rule_ms'], queue_wall_ms=b['queue_wall_ms'], decode_per_unit_ms=b['decode_wall_ms']/r['N'], paired_residual_ms=r['ttft_ms']-b['first_content_elapsed_ms'])
        else:
            assert rid not in mock
        rows.append(r)
    assert len(access) == len(cs) and len(mock) == sum(r['cache_status'] != 'HIT' for r in rows)
    buckets = []
    for start in range(0,600000,20000):
        rs = [r for r in rows if start <= r['planned_ms'] < start+20000]
        planned = sum(start <= t['at_ms'] < start+20000 for t in trace.values())
        assert planned == 480
        buckets.append({'planned_start_s': start//1000,'planned_end_s':(start+20000)//1000,'planned':planned,'not_dispatched':planned-len(rs),'observed_statistics':describe(rs)})
    result = {'schema':'partial_O1_20second_diagnostic_v1','created_unix_ns':time.time_ns(),
              'qualification':False,'source_valid':False,'planned':14400,'csv_full_ledger_rows':len(all_csv),'granted':3489,'not_dispatched':10911,
              'analysis_initial_attempt':{'status':'failed_before_output','error':'AssertionError at initial CSV length assumption','reason':'CSV contains all14400 including10911 explicit not_dispatched rows, not just3489 grants. Corrected to retain full planned ledger and describe only explicit dispatch_granted=true observations.'},
              'aggregate_observed':describe(rows),'arrival_cohorts':buckets,'exact_request_id_mock_join_count':len(mock),
              'D1_reference':m.ident(OUT/'formal-D1-light-series.json'),
              'limits':['Only dispatched3489 are described. All10911 undispatched retain missing metrics, never0; full O1 stays failed.',
                        'NEW uses frozen trace labels; actual partial NEW count is explicit; no posthoc selection.',
                        'Mock stages join exact request_id emitted by Gateway; no order or output-length matching.',
                        'Client outstanding-at-grant is a lifecycle count, not backend inflight gauge.',
                        'Paired residual uses same request durations and includes client/Gateway/transport; not isolated production or proxy overhead.',
                        'D1 full600s vs O1 partial145s are different populations; no50/30 calculation or quantile subtraction attribution.',
                        'C independently verified3557raw; this script reads CSV/access/Mock only, no large native decompression. Source audit remains invalid.'],
              'inputs':[m.ident(p) for p in [RUN/'summary.json',RUN/'frozen-plan.json',RUN/'formal/requests.csv',RUN/'formal/requests_control.json',lp,mp,tp]]}
    dest=OUT/'partial-O1-diagnostic-v1.json';assert not dest.exists()
    text=json.dumps(result,ensure_ascii=False,indent=2)+'\n';assert len(text.encode('utf-8'))<=1048576;dest.write_text(text,encoding='utf-8')
    print(json.dumps({'artifact':m.ident(dest),'aggregate':result['aggregate_observed'],'observed_buckets':[{'start_s':b['planned_start_s'],'n':b['observed_statistics']['observed'],'NEW':b['observed_statistics']['NEW_observed'],'TTFTP99':b['observed_statistics']['ttft_ms']['p99'],'NEWp99':b['observed_statistics']['NEW_window_tpot_ms']['p99'],'statuses':b['observed_statistics']['statuses'],'lateP99':b['observed_statistics']['lateness_ms']['p99'],'queueP99':b['observed_statistics']['origin_queue_wall_ms']['p99']} for b in buckets if b['observed_statistics']['observed']]},ensure_ascii=False))


if __name__ == '__main__':
    main()
