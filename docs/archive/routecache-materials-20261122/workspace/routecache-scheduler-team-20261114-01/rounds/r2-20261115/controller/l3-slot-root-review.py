import hashlib
import json
import math
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RUN = ROOT / 'members/B-L3-cache/native-runs/L3-MODEL-SLOT-C32-20261115-01'
summary = json.loads((RUN / 'summary.json').read_text(encoding='utf-8'))
result = json.loads((RUN / 'result.json').read_text(encoding='utf-8'))
assert result['status'] == 'C32_PAIR_COMPLETE_AUDIT_PASS'
cleanup = result['cleanup']
assert not cleanup['job_forced'] and cleanup['before_close']['active_processes'] == 0
assert cleanup['job_handle_closed'] and result['ports_released']
assert all(p['exit_code'] == 0 and not p['forced'] for p in cleanup['processes'])


def quantile(values, p):
    return sorted(values)[math.ceil(len(values) * p) - 1]


out = {}
for arm in ('P0', 'P1'):
    directory = RUN / 'runs' / arm
    records = json.loads((directory / 'requests-audited.json').read_text(encoding='utf-8'))
    by_session = {row['session_id']: row for row in records}
    assert len(by_session) == len(records)
    raw_path = directory / 'aiperf/profile_export_raw.jsonl'
    rows = [json.loads(line) for line in raw_path.open(encoding='utf-8')]
    assert len(rows) == len(records)
    ns = []
    for row in rows:
        record = by_session[row['metadata']['conversation_id']]
        assert row['status'] == 200 and record['success'] and not record['cancelled']
        first = None
        for response in row['responses']:
            for packet in response.get('packets', []):
                try:
                    event = json.loads(packet.get('value', ''))
                except (ValueError, TypeError):
                    continue
                if any(choice.get('delta', {}).get('content') for choice in event.get('choices', [])):
                    first = response['perf_ns']
                    break
            if first is not None:
                break
        assert first is not None and record['output_units'] == 128
        ns.append(first - row['start_perf_ns'])
    assert sorted(record['sequence'] for record in records) == list(range(len(rows)))
    arm_summary = next(a for a in summary['arms'] if a['name'] == arm)
    out[arm] = {
        'n': len(ns), 'p50_ns': quantile(ns, .5), 'p99_ns': quantile(ns, .99),
        'raw_sha256': hashlib.sha256(raw_path.read_bytes()).hexdigest(),
        'cache_paths': dict(Counter(record['cache_status'] + '/' + record['cache_layer'] for record in records)),
        'native_request_rps': arm_summary['native_request_rps'],
        'TPOT_mean_ms': arm_summary['all']['tpot_ms']['mean'],
        'max_ttft_ms': max(ns) / 1e6,
    }
p0, p1 = out['P0'], out['P1']
out['paired'] = {
    'p99_improvement_percent': (p0['p99_ns'] - p1['p99_ns']) * 100 / p0['p99_ns'],
    'p50_regression_percent': (p1['p50_ns'] - p0['p50_ns']) * 100 / p0['p50_ns'],
    'native_RPS_improvement_percent': (p1['native_request_rps'] - p0['native_request_rps']) * 100 / p0['native_request_rps'],
    'decision': 'HOLD_NO_PERFORMANCE_PROMOTION_P50_RPS_WORSE',
}
out['qualification'] = 'Old behavior reproduced; new33unit/subtests PASS; functional slot fix only, not accepted latency optimization.'
out['scope'] = 'Fresh complete1982 C32 rows; both batch4; P03b63/P1c346. No cross-run pooled controls or HIT-drop causal claim.'
out['resources'] = {'active': 0, 'forced': False, 'Job_closed': True, 'ports_free': True}
out['limits'] = 'Single pair only; C128/FINAL/stable acceptance, realGPU and semanticGT NOT_ESTABLISHED.'
target = ROOT / 'reference/L3-MODEL-SLOT-C32-01-root-review.json'
target.write_bytes((json.dumps(out, ensure_ascii=False, indent=2) + '\n').encode('utf-8'))
print(json.dumps({'path': str(target), 'paired': out['paired'], 'n': len(rows) + p0['n']}, ensure_ascii=False))
