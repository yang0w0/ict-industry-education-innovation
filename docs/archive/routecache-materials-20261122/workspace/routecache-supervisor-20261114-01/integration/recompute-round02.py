import hashlib
import json
import math
import statistics
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RUN = ROOT / 'member-validation' / 'routing-normalize-round02'

def p99(values):
    ordered = sorted(values)
    rank = (len(ordered) - 1) * .99
    lower = math.floor(rank)
    return ordered[lower] + (ordered[math.ceil(rank)] - ordered[lower]) * (rank - lower)

arms = {}
for name in ('A1', 'B1', 'B2', 'A2'):
    raw = (RUN / name / 'raw' / 'G.jsonl').read_bytes()
    rows = [json.loads(line) for line in raw.splitlines()]
    summary = json.loads((RUN / name / 'summary.json').read_text(encoding='utf-8'))
    assert hashlib.sha256(raw).hexdigest() == summary['raw_sha256']
    assert len(rows) == summary['n']
    for row in rows:
        assert row['http_status'] == 200 and row['done'] and row['finish'] and not row.get('error')
        if row.get('cache_status') in ('HIT', 'MERGED'):
            assert row['cohort'] == 'REPEAT' and row['answer'] == str(row['expected_answer'])
    measured = {'n': len(rows), 'p99_ms': p99([r['ttft_ms'] for r in rows]),
                'mean_tpot_ms': statistics.mean(r['tpot_ms'] for r in rows)}
    assert abs(measured['p99_ms'] - summary['all_request_TTFT_ms']['p99']) < 1e-6
    assert abs(measured['mean_tpot_ms'] - summary['all_request_TPOT_ms']['mean']) < 1e-6
    arms[name] = measured
result = {'scope': 'Independent raw recomputation; no new runtime test', 'arms': arms,
          'p99_reductions': [1 - arms['B1']['p99_ms'] / arms['A1']['p99_ms'],
                             1 - arms['B2']['p99_ms'] / arms['A2']['p99_ms']]}
result['both_directions_exceed_two_percent'] = all(r > .02 for r in result['p99_reductions'])
(ROOT / 'integration' / 'round02-independent.json').write_text(json.dumps(result, indent=2), encoding='utf-8')
print(json.dumps(result))
