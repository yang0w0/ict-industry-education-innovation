"""Small CSV/access-log-independent formal arrival series; no HTTP or tests."""
import csv
from importlib.util import module_from_spec, spec_from_file_location
import json
from pathlib import Path
import sys
import time

OUT = Path(__file__).resolve().parent
spec = spec_from_file_location('joint480', OUT/'joint480-analysis.py')
m = module_from_spec(spec)
spec.loader.exec_module(m)


def describe(rows):
    new = [r for r in rows if r['kind'] == 'novel']
    return {'n': len(rows), 'NEW_n': len(new), 'HIT_n': sum(r['cache_status'] == 'HIT' for r in rows),
            'ttft_ms': m.stat([int(r['first_content_elapsed_ns'])/1e6 for r in rows]),
            'NEW_window_tpot_ms': m.stat([float(r['client_tpot_valid_ms']) for r in new]),
            'lateness_ms': m.stat([int(r['dispatch_lag_ns'])/1e6 for r in rows]),
            'N': m.stat([int(r['completion_tokens']) for r in rows])}


def main():
    face = sys.argv[1]
    receiptp = OUT.parent/'main'/('formal-runtime-'+face+'.json')
    receipt = json.loads(receiptp.read_text(encoding='utf-8'))
    assert receipt['runtime_valid'] and receipt['all_original_instances_exited'] and receipt['first_failure'] is None
    summaryp = Path(receipt['summary_path'])
    assert m.ident(summaryp)['sha256'] == receipt['summary_sha256']
    summary = json.loads(summaryp.read_text(encoding='utf-8'))
    run = summaryp.parent
    csvp = run/'formal/requests.csv'
    with csvp.open(encoding='utf-8-sig', newline='') as f:
        rows = list(csv.DictReader(f))
    assert len(rows) == receipt['formal_planned'] == 14400
    assert all(r['terminal_class'] == 'success' and r['status_code'] == '200' and r['response_complete'] == 'true' for r in rows)
    tp = run/'formal-trace.jsonl'
    if not tp.exists():
        plan = json.loads((run/'frozen-plan.json').read_text(encoding='utf-8'))
        tp = Path(next(p for p in plan['phases'] if p['name'] == 'formal')['trace_path'])
    trace = {r['i']: r for r in map(json.loads, tp.read_text(encoding='utf-8').splitlines())}
    assert len(trace) == 14400
    buckets = []
    for at_ms in range(0, 600000, 60000):
        rs = [r for r in rows if at_ms <= trace[int(r['trace_index'])]['at_ms'] < at_ms+60000]
        assert len(rs) == 1440
        buckets.append({'planned_start_s': at_ms//1000, 'planned_end_s': (at_ms+60000)//1000, 'statistics': describe(rs)})
    result = {'schema': 'formal_absolute_60s_arrival_series_v1', 'created_unix_ns': time.time_ns(),
              'face': face, 'run_id': receipt['run_id'], 'aggregate': describe(rows), 'buckets': buckets,
              'resources': receipt['resources'], 'runtime_valid': True,
              'independent_raw_and_source_qualification': 'pending; CSV-only absolute series never substitutes independent audit',
              'quantile': 'nearest rank ceil(p*n)-1', 'window_basis': 'frozen planned arrivals, not event-time queue gauge',
              'inputs': [m.ident(p) for p in [receiptp, summaryp, csvp, tp]],
              'production_changed': False, 'http_or_go_executed': False}
    dest = OUT/('formal-'+face+'-light-series.json')
    assert not dest.exists()
    dest.write_text(json.dumps(result, ensure_ascii=False, indent=2)+'\n', encoding='utf-8')
    print(json.dumps({'artifact': m.ident(dest), 'aggregate': result['aggregate'],
                      'buckets': [{'start_s': b['planned_start_s'], 'TTFTP99': b['statistics']['ttft_ms']['p99'], 'NEWp99': b['statistics']['NEW_window_tpot_ms']['p99']} for b in buckets]}, ensure_ascii=False))


if __name__ == '__main__':
    main()
