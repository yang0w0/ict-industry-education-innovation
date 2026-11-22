import hashlib
import json
import math
from collections import Counter
from fractions import Fraction
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RUN = ROOT / 'members/D-audit/s11-runs/S11-20261115-01'


def quantile(values, p):
    return sorted(values)[math.ceil(len(values) * p) - 1]


out = {}
for arm in ('RR', 'service_curve'):
    directory = RUN / arm
    raw_path = directory / 'aiperf/profile_export_raw.jsonl'
    raw = [json.loads(line) for line in raw_path.open(encoding='utf-8')]
    audit = json.loads((directory / 'audit.json').read_text(encoding='utf-8'))
    records = audit['records']
    assert len(raw) == len(records) and not audit['summary']['issues']
    ns = []
    phases = {}
    for record in records:
        row = raw[record['raw_index']]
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
        assert first is not None and not record['issues'] and row['status'] == 200
        ttft = first - row['start_perf_ns']
        assert ttft == record['ttft_ns']
        ns.append(ttft)
        origin = record['origin']
        backend = record['backend']
        bucket = phases.setdefault(backend, {'queue': [], 'prefill': [], 'first_generation': [], 'client_gap': []})
        bucket['queue'].append(origin['queue_wall_ms'])
        bucket['prefill'].append(origin['prefill_wall_ms'])
        bucket['first_generation'].append(origin['first_content_elapsed_ms'] - origin['prefill_end_elapsed_ms'])
        bucket['client_gap'].append(ttft / 1e6 - origin['first_content_elapsed_ms'])
    out[arm] = {
        'n': len(ns), 'p50_ns': quantile(ns, .5), 'p99_ns': quantile(ns, .99),
        'raw_sha256': hashlib.sha256(raw_path.read_bytes()).hexdigest(),
        'backend_phases_ms': {backend: {key: {'mean': sum(v) / len(v), 'p50': quantile(v, .5), 'p95': quantile(v, .95), 'n': len(v)} for key, v in buckets.items()} for backend, buckets in phases.items()},
        'initial128_backend_counts': dict(Counter(record['backend'] for record in records if record['sequence'] < 128)),
    }
rr, sc = out['RR'], out['service_curve']
out['paired'] = {
    'p99_improvement_exact_percent': str(Fraction((rr['p99_ns'] - sc['p99_ns']) * 100, rr['p99_ns'])),
    'p99_improvement_percent': (rr['p99_ns'] - sc['p99_ns']) * 100 / rr['p99_ns'],
    'p50_regression_percent': (sc['p50_ns'] - rr['p50_ns']) * 100 / rr['p50_ns'],
    'P99_30_pass': sc['p99_ns'] * 10 <= rr['p99_ns'] * 7,
    'P50_pass': sc['p50_ns'] <= rr['p50_ns'],
    'decision': 'SCREEN_JOINT_PASS' if sc['p99_ns'] * 10 <= rr['p99_ns'] * 7 and sc['p50_ns'] <= rr['p50_ns'] else 'REJECT_JOINT_GATES', 'stable': 'NOT_ESTABLISHED',
}
bound = Fraction(rr['p99_ns'] * 7, 10)
out['candidate_above_30pct_target'] = dict(Counter(record['backend'] for record in records if record['ttft_ns'] > bound))
out['limits'] = 'Independent full raw TTFT recomputation; same-request phase subtraction only; backend cohorts are descriptive, not causal; no new native run.'
target = ROOT / 'reference/S11-root-review.json'
target.write_bytes((json.dumps(out, ensure_ascii=False, indent=2) + '\n').encode('utf-8'))
print(json.dumps({'output': str(target), 'paired': out['paired'], 'n': rr['n'] + sc['n']}, ensure_ascii=False))
