"""Offline pre-dispatch evidence vs same-request outcomes; no replayed P99 claim."""
import ast
import collections
from datetime import datetime
import hashlib
import json
import math
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
BATCH = ROOT / 'runs/routing-v12-cap16-screen-02'
OUT = Path(__file__).resolve().parent / 'phase02-sixarm-v03'
OUT.mkdir(exist_ok=False)
read = lambda p: json.loads(p.read_text(encoding='utf-8-sig'))
startup_tree = ast.parse((ROOT / 'analysis/routing06-results/build_appendix.py').read_text(encoding='utf-8'))
plain = ast.literal_eval(next(n.value for n in startup_tree.body if isinstance(n, ast.Assign) and any(isinstance(t, ast.Name) and t.id == 'plain_startup' for t in n.targets)))

def percentile(values, q):
    values = sorted(values)
    if not values:
        return None
    position = (len(values)-1)*q
    i = int(position)
    return values[i] if i+1 == len(values) else values[i]+(values[i+1]-values[i])*(position-i)

def describe(values):
    good = [x for x in values if isinstance(x, (int, float)) and not isinstance(x, bool) and math.isfinite(x)]
    return dict(n=len(values), known=len(good), unknown=len(values)-len(good),
                min=min(good) if good else None, max=max(good) if good else None,
                p50=percentile(good, .5), p99=percentile(good, .99))

result, examples = {}, []
for arm in sorted(BATCH.glob('[0-9][0-9]-*')):
    if not (arm / 'RESULT.json').exists():
        continue
    audited = read(arm / 'gateway/requests-audited.json')
    byid = {x['gateway_request_id']: x for x in audited}
    stages = read(arm / 'gateway/backend-work-audited.json')['records']
    visible = {x['request_id']: x for x in stages if x['classification'] == 'visible_origin'}
    cfg = read(arm / 'gateway/instance/config.json')['routing']
    weights = dict(gpu=.22, concurrency=.22, ewma_ttft=.2, queue=.13,
                   context_mismatch=.13, tpot=.05, decode_queue=.05, decode_tokens=0, long_request=0)
    weights.update(cfg.get('output_pools', {}).get('weights', {}).get('medium', {}))
    weights.pop('prefix_affinity', None)
    weight_sum = sum(weights.values())
    norm = cfg['ttft_normalize_ms']
    counts, phase = collections.Counter(), collections.defaultdict(collections.Counter)
    ratios, cost_residuals, ttft_ages, queue_ages, queued = [], [], [], [], []
    # Request logs are emitted in completion order. Find the earliest recorded
    # decision in the entire profiled arm, then iterate without assuming order.
    recorded = []
    for line in (arm / 'gateway/instance/gateway.log').read_text(encoding='utf-8-sig').splitlines():
        line = line.strip()
        if not line or line.startswith('[startup]') or line in plain:
            continue
        obj = json.loads(line)
        if obj.get('request_id') in byid:
            recorded.extend(obj.get('route_decision_evidence', []))
    stamps = [datetime.fromisoformat(e['decision_timestamp']).timestamp() for e in recorded]
    assert stamps
    first, completion_order_first = min(stamps), stamps[0]
    log_hash = hashlib.sha256()
    with (arm / 'gateway/instance/gateway.log').open('rb') as stream:
        for raw in stream:
            log_hash.update(raw)
            line = raw.decode('utf-8-sig').strip()
            line = line.strip()
        if not line or line.startswith('[startup]') or line in plain:
                continue
            log = json.loads(line)
            rid = log.get('request_id')
            if rid not in byid:
                continue
            for evidence in log.get('route_decision_evidence', []):
                stamp = datetime.fromisoformat(evidence['decision_timestamp']).timestamp()
                elapsed = stamp-first
                assert elapsed >= 0
                band = '0-2s' if elapsed < 2 else '2-5s' if elapsed < 5 else '5-15s' if elapsed < 15 else '15s+'
                fields = {(x['candidate_backend_id'], x['field']): x for x in evidence['fields']}
                counts['decisions'] += 1
                phase[band]['decisions'] += 1
                selected = evidence['selected_backend']
                for score in evidence['candidate_scores']:
                    backend = score['backend_id']
                    ttft = fields.get((backend, 'ewma_ttft_ms'), {})
                    queue = fields.get((backend, 'queue_depth'), {})
                    counts['eligible_candidate_scores'] += 1
                    counts['score_output_'+score['output_class']] += 1
                    for field_name in ['ewma_ttft_ms', 'effective_tpot_ms', 'queue_depth', 'service_curve_predicted_tpot_ms']:
                        field = fields.get((backend, field_name), {})
                        phase[band][field_name+('_valid' if field.get('valid') else '_invalid_or_missing')] += 1
                        phase[band][field_name+('_participated' if field.get('participated') else '_not_participated')] += 1
                    ttft_ages.append(ttft.get('age_at_decision_ms'))
                    queue_ages.append(queue.get('age_at_decision_ms'))
                    contribution = score['contributions']
                    counts['affinity_contribution_nonzero'] += contribution.get('affinity', 0) != 0
                    age = ttft.get('age_at_decision_ms')
                    value = ttft.get('value')
                    if ttft.get('valid') and isinstance(age, (int, float)) and age <= 4900 and isinstance(value, (int, float)) and value > 0:
                        ratios.append(contribution['ewma_ttft']/min(1, value/norm))
                    before_sum = sum(v for k, v in contribution.items() if k != 'error_penalty')
                    reconstructed = before_sum/weight_sum + contribution.get('error_penalty', 0)
                    if isinstance(age, (int, float)) and ttft.get('valid') and age > 5000:
                        reconstructed -= .02*min(1, (age-5000)/15000)
                    cost_residuals.append(score['cost']-reconstructed)
                    counts['dedicated_predicted_ttft_zero_or_unfilled'] += score.get('predicted_ttft_ms') == 0
                    counts['queue_model_invalid_or_unfilled'] += not score.get('queue_model_valid')
                    if len(examples) < 18 and ttft.get('valid'):
                        examples.append(dict(arm=arm.name, request_id=rid, backend=backend,
                            weight_sum=weight_sum, normalize_ms=norm, expected_weight=weights['ewma_ttft'],
                            recorded_ewma=ttft, contributions=contribution, reconstructed_cost=reconstructed,
                            actual_cost=score['cost'], timing_scope='recorded composite update age, NOT first-content observed age'))
                stage = visible.get(rid)
                if stage and isinstance(stage.get('queue_wall_ms'), (int, float)) and stage['queue_wall_ms'] > 0:
                    chosen = {name: fields.get((selected, name)) for name in ['effective_inflight', 'gateway_concurrency', 'backend_running', 'queue_depth', 'ewma_ttft_ms', 'concurrency_scale']}
                    queued.append(dict(request_id=rid, client_id=byid[rid]['client_request_id'],
                        cohort_offline_only=byid[rid]['cohort'], selected=selected,
                        native_ttft_ms=byid[rid]['native_ttft_ms'], decision_timestamp=evidence['decision_timestamp'],
                        pre_dispatch_fields=chosen, same_request_later_mock_stage=stage,
                        attribution='Later queue validates prediction residual, not information available before dispatch. No inferred physical capacity.'))
    assert counts['decisions'] == len(audited)
    result[arm.name] = dict(n=len(audited), request_and_score_bucket='medium', counts=dict(counts),
        phase_anchor=dict(earliest_profiled_decision_unix=first, first_in_completion_order_unix=completion_order_first, completion_order_offset_ms=(completion_order_first-first)*1000, rule='minimum of ALL recorded decision timestamps in profiled arm, not first completed request'),
        routing_config=cfg,
        cold_start_bands={k: dict(v) for k, v in phase.items()}, weight_sum=weight_sum,
        expected_medium_ttft_weight=weights['ewma_ttft'], observed_fresh_ttft_weight=describe(ratios),
        reconstructed_cost_residual=describe(cost_residuals), recorded_composite_ttft_age_ms=describe(ttft_ages),
        recorded_metrics_queue_age_ms=describe(queue_ages),
        independent_TTFT_observed_age='UNKNOWN: no independent O/observedAt in frozen888',
        actual_visible_queued_requests=len(queued), gateway_log_sha256=log_hash.hexdigest())
    (OUT / (arm.name+'-queued-same-id.json')).write_text(json.dumps(queued, indent=2), encoding='utf-8')

(OUT / 'SIGNAL-AND-COST.json').write_text(json.dumps(result, indent=2), encoding='utf-8')
(OUT / 'COST-EXAMPLES.json').write_text(json.dumps(examples, indent=2), encoding='utf-8')
print(json.dumps({k:dict(weight_sum=v['weight_sum'], weight_fit=v['observed_fresh_ttft_weight'],
                       residual=v['reconstructed_cost_residual'], queued=v['actual_visible_queued_requests']) for k, v in result.items()}))
