"""Offline slow-origin tail decisions; correlate no future outcome to inputs."""
import ast
import collections
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
HERE = Path(__file__).resolve().parent
read = lambda p: json.loads(p.read_text(encoding='utf-8-sig'))
tails = read(HERE / 'tail-phase-01/TAIL-101-SAME-ID.json')
wanted = {(r['arm'], r['request_id']) for r in tails if not r['timeout_ID_from_shared_review'] and r['outcome_offline_only']['origin_node'] in ('mock-3', 'mock-4')}
assert len(wanted) == 60
tree = ast.parse((ROOT / 'analysis/routing06-results/build_appendix.py').read_text(encoding='utf-8'))
plain = ast.literal_eval(next(n.value for n in tree.body if isinstance(n, ast.Assign) and any(isinstance(t, ast.Name) and t.id == 'plain_startup' for t in n.targets)))
rows, counts = [], collections.Counter()
for arm in sorted((ROOT / 'runs/routing-v12-cap16-screen-02').glob('[0-9][0-9]-*')):
    if not (arm / 'RESULT.json').exists():
        continue
    for line in (arm / 'gateway/instance/gateway.log').read_text(encoding='utf-8-sig').splitlines():
        line = line.strip()
        if not line or line.startswith('[startup]') or line in plain:
            continue
        log = json.loads(line)
        rid = log.get('request_id')
        if (arm.name, rid) not in wanted:
            continue
        d = log['route_decision_evidence'][0]
        selected = d['selected_backend']
        fields = {(f['candidate_backend_id'], f['field']): f for f in d['fields']}
        scores = {s['backend_id']: s for s in d['candidate_scores']}
        fast = [b for b in ('bench-0-1', 'bench-0-2') if b in scores]
        counts['decisions'] += 1
        counts['fast_eligible'] += bool(fast)
        prior = fields[(selected, 'ewma_ttft_ms')]
        known_fast = [b for b in fast if fields[(b, 'ewma_ttft_ms')]['valid']]
        known = prior['valid'] and bool(known_fast)
        slower = known and prior['value'] > min(fields[(b, 'ewma_ttft_ms')]['value'] for b in known_fast)
        counts['selected_prior_ttft_known_slower'] += slower
        counts['prior_ttft_unknown'] += not known
        best = min(fast, key=lambda b: scores[b]['cost']) if fast else None
        if best:
            counts['selected_cost_le_best_fast'] += scores[selected]['cost'] <= scores[best]['cost']
            counts['selected_cost_gt_best_fast'] += scores[selected]['cost'] > scores[best]['cost']
        counts['tie_break_weighted_random'] += log.get('route_strategy') == 'tie_break_weighted_random'
        names = ['effective_inflight', 'gateway_concurrency', 'backend_running', 'queue_depth', 'ewma_ttft_ms', 'effective_tpot_ms']
        rows.append(dict(arm=arm.name, request_id=rid, decision_timestamp=d['decision_timestamp'],
            selected=selected, fast_eligible=fast, selected_prior_ttft_known_slower=slower,
            best_fast_cost_backend=best,
            cost_difference_selected_minus_best_fast=scores[selected]['cost']-scores[best]['cost'] if best else None,
            pre_dispatch_fields={b: {name: fields.get((b, name)) for name in names} for b in scores},
            pre_dispatch_scores=d['candidate_scores'], rejected_candidates=d.get('rejected_candidates'),
            interpretation='Fast identity is frozen Mock offline grouping, not proposed candidate input. Eligible/local occupancy does not establish remote spare capacity.'))
assert len(rows) == 60
out = HERE / 'tail-phase-01'
(out / 'SLOW-60-PREDISPATCH.json').write_text(json.dumps(rows, indent=2), encoding='utf-8')
(out / 'SLOW-60-COUNTS.json').write_text(json.dumps(dict(counts), indent=2), encoding='utf-8')
print(json.dumps(counts))
