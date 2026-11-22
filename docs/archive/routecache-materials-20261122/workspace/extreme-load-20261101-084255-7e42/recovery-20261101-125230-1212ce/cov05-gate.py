"""Fail-closed, window-specific adapter; original frozen runner owns execution."""
import datetime
import hashlib
import json
from pathlib import Path

NAME = 'f1-l1-cov-05-r1-o'
def sha(path):
    h = hashlib.sha256()
    with path.open('rb') as f:
        for block in iter(lambda: f.read(1024 * 1024), b''):
            h.update(block)
    return h.hexdigest()

def read(path):
    return json.loads(path.read_text(encoding='utf-8-sig'))

def require(ok, message):
    if not ok:
        raise ValueError(message)

def verify(root, decision_path, gate_path, now=None):
    d = read(decision_path)
    require(d.get('schema') == 'cov05_o_independent_admission_v1' and d.get('approved') is True,
            'independent admission missing')
    now = now or datetime.datetime.now(datetime.timezone.utc)
    expiry = datetime.datetime.fromisoformat(d['expires_at'])
    require(expiry.tzinfo is not None and now < expiry, 'admission expired')
    paths = {'gate': gate_path, 'window': root/'main/finite-windows'/f'{NAME}.json',
             'protocol': root/'protocol.json', 'bindings': root/'frozen-input-bindings.json',
             'policy': root/'main/finite-policy.json', 'manifest': root/'main/finite-execution-manifest.json',
             'workload': root/'main/finite-inputs/l1-cov-05/manifest.json',
             'growth': root/'main/growth-budget.json', 'growth_review': root/'c/growth-budget-review.json',
             'baseline_review': root/'batches/f1-l1-cov-05-r1-d/independent-review.json'}
    for key, path in paths.items():
        require(path.is_file() and d.get('sha256', {}).get(key) == sha(path), 'binding mismatch: '+key)
    w, policy, growth, review = (read(paths[k]) for k in ('window', 'policy', 'growth', 'growth_review'))
    expected = {'name': NAME, 'execution_id': 'l1-cov-05-r1-o', 'candidate_id': 'candidate-1',
                'arm': 'O', 'scenario': 'miss', 'seconds': 60, 'seed': 2026110101,
                'stage': 'screen', 'order': ['D', 'O'], 'peak_rps': '24'}
    require(all(w.get(k) == v for k, v in expected.items()), 'window identity mismatch')
    require(d.get('candidate_fingerprint') == policy.get('candidate_fingerprint'), 'candidate mismatch')
    require(w.get('workload_manifest_sha256') == sha(paths['workload']), 'workload mismatch')
    workload = read(paths['workload'])
    for entry in workload['files'].values():
        require(sha(Path(entry['path'])) == entry['sha256'], 'workload file mismatch')
    require(workload['planned_denominators']['all_business'] == 1508 and
            workload['planned_denominators']['formal'] == 1440 and
            workload['planned_denominators']['formal_NEW'] == 1440, 'denominator mismatch')
    require(growth.get('protocol_sha256') == sha(paths['protocol']) and review.get('approved') is True and
            review.get('budget_sha256') == sha(paths['growth']), 'growth approval mismatch')
    for k in ('fixed_bytes', 'per_request_bytes', 'decoded_per_request_bytes'):
        require(type(growth['arms']['O'].get(k)) is int and growth['arms']['O'][k] > 0, 'invalid growth field')
    require(d.get('execution_id') == 'l1-cov-05-r1-o' and d.get('scope') == '24rps-60s-warm-short-steady-miss',
            'approval scope mismatch')
    require(d.get('covers_all_resource_components') is True and d.get('prediction_pass') is True,
            'resource prediction not approved')
    g = growth['arms']['O']
    prediction = g['fixed_bytes'] + 1508*g['per_request_bytes'] + 20*1048576 + 112*1048576 + 64*1048576
    require(prediction == d.get('predicted_batch_bytes') and prediction < 768*1048576, 'resource prediction mismatch')
    require(g['decoded_per_request_bytes']*1508 < 805306368, 'decoded cap exceeded')
    require(not (root/'batches'/NAME).exists(), 'execution identity already used')
    events = [json.loads(x) for x in (root/'main/execution-ledger.jsonl').read_text(encoding='utf-8-sig').splitlines()]
    require(any(x.get('event') == 'CELL_CLOSED' and x.get('name') == 'f1-l1-cov-05-r1-d' for x in events), 'D not closed')
    require(not any(x.get('event') == 'CELL_ACTIVATED' and x.get('name') == NAME for x in events), 'O already activated')
    return d

def main():
    raise SystemExit('DISABLED: independent review found unresolved trust, identity and execution-race defects; do not dispatch')

if __name__ == '__main__':
    main()
