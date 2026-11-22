"""Full-population audit of prior native Picks; never starts traffic or services."""
import collections
import json
import math
from pathlib import Path
import sys
import time

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
LEDGER = HERE.parents[1]
sys.path.insert(0, str(LEDGER))
import handoff_control as hc

OWNER = '01a1e21b-d13c-7d71-a12d-5de4cd1b8301'
ROOT = LEDGER.parent.parent / 'rc4030-perf/c64-r014'


def finite(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)


def close(a, b):
    return finite(a) and finite(b) and math.isclose(a, b, rel_tol=0, abs_tol=1e-12)


def main():
    state = hc.read(LEDGER / 'STATE.json')
    assert state['owner_chat']['thread_id'] == OWNER and state['phase'] == 'ACTIVE'
    assert state['runtime'] is None and state['handoff']['handoff_complete'] is True
    started = time.time()
    manifest = hc.read(ROOT / 'manifest.json')
    design = dict(schema='c64-r015-audit-design-v1', frozen_unix=started,
        route='PUBLIC_EVIDENCE_INSUFFICIENT_BOUNDED_EXCLUSION',
        selected_unqualified_variable='routing.weights.concurrency0.25_vs0.40',
        preliminary_evidence_already_seen=True,
        preliminary_scope='Read-only R014 logs before takeover; observed scale6 with effective_inflight7 and unbound final-cost adjustments. This is not a prospective blind test.',
        population='Every measured R014 request in all8 original windows; both old EWMA arms remain separate. No request sampling or removal.',
        proposed_weights={'A': .25, 'B': .40}, new_gateway_business_attempts=0,
        new_adapter_attempts=0, new_performance_windows=0, combined_business_upper_bound=0,
        public_rules=dict(source='local_ledger', valid=True, fallback_used=False,
            effective_count='finite nonnegative integer', scale='common max(1,max(complete-model effective counts))',
            contribution='configured_weight * clamp(effective_inflight / concurrency_scale,0,1)',
            score='sum(logged contributions)/positive weight sum; retain any additional unbound adjustment',
            dispatch='one actual request-bound Pick,selected flag and actual backend agree'),
        decision='If shared snapshot or final-score reconstruction lacks complete public binding, do not qualify0.40 or run performance; register M7 public-contract requirement.',
        controls='No production/default/config/binary change. Retain0.25. Do not infer remote utilization,remaining decode work or performance of0.40.',
        manifest_path=str(ROOT / 'manifest.json'), manifest_sha256=hc.sha(ROOT / 'manifest.json'),
        audit_script_sha256=hc.sha(Path(__file__)), task_complete=False)
    hc.write_new(HERE / 'design-predeclared.json', design)
    folder = HERE / 'prior-r014-concurrency'
    folder.mkdir(exist_ok=False)
    summaries = []
    for arm in manifest['arms']:
        run = ROOT / 'runs' / arm['name']
        ids = {r['request_id'] for r in hc.read(run / 'requests-audited.json')}
        cfg = hc.read(ROOT / 'configs' / (arm['name'] + '.json'))
        weights = cfg['routing']['weights']
        weight = weights['concurrency']
        assert weight == .25
        positive_sum = sum(v for k, v in weights.items() if k != 'prefix_affinity')
        counts, seen, sources, fallbacks = [collections.Counter() for _ in range(4)]
        effective_values, scale_values, residuals = [], [], []
        bad_scale, bad_cost = [], []
        output = folder / (arm['name'] + '.jsonl')
        with output.open('x', encoding='utf-8') as out:
            for line_number, line in enumerate((run / 'gateway.log').open(encoding='utf-8'), 1):
                try:
                    row = json.loads(line)
                except ValueError:
                    counts['non_json_lines'] += 1
                    continue
                rid = row.get('request_id')
                if rid not in ids:
                    continue
                seen[rid] += 1
                counts['requests'] += 1
                counts['http_errors'] += row.get('status') != 200
                for decision in row.get('route_decision_evidence', []):
                    counts['actual_picks'] += 1
                    fields = {(f['candidate_backend_id'], f['field']): f for f in decision['fields']}
                    candidates = decision['candidate_scores']
                    backend_ids = {c['backend_id'] for c in candidates}
                    complete_four = backend_ids == {'mock-1', 'mock-2', 'mock-3', 'mock-4'}
                    counts['all_four_candidates'] += complete_four
                    dispatch = (decision['request_id'] == rid and decision['decision_backend_matches_scheduler_choice'] is True
                                and row.get('backend_id') == decision['selected_backend'])
                    counts['dispatch_match'] += dispatch
                    values = {b: {name: fields.get((b, name)) for name in
                                  ['gateway_concurrency', 'effective_inflight', 'concurrency_scale']} for b in backend_ids}
                    local_values = [v['effective_inflight']['value'] for v in values.values() if v['effective_inflight'] is not None]
                    common_scales = [v['concurrency_scale']['value'] for v in values.values() if v['concurrency_scale'] is not None]
                    count_values_valid = len(local_values) == 4 and all(finite(v) and v >= 0 and float(v).is_integer() for v in local_values)
                    expected_scale = max(1, max(local_values)) if count_values_valid else None
                    shared_scale = (complete_four and count_values_valid and len(common_scales) == 4
                                    and all(close(v, expected_scale) for v in common_scales))
                    counts['shared_max_scale_match'] += shared_scale
                    counts['shared_max_scale_mismatch'] += complete_four and not shared_scale
                    counts['constant_count_decisions'] += count_values_valid and max(local_values) == min(local_values)
                    counts['nonconstant_count_decisions'] += count_values_valid and max(local_values) > min(local_values)
                    if complete_four and not shared_scale and len(bad_scale) < 8:
                        bad_scale.append(dict(request_id=rid, log_line=line_number, decision_timestamp=decision['decision_timestamp'],
                            values=values, expected_scale_from_all_four=expected_scale, observed_scales=common_scales))
                    for candidate in candidates:
                        counts['candidates'] += 1
                        backend = candidate['backend_id']
                        vf = values[backend]
                        effective, scale = vf['effective_inflight'], vf['concurrency_scale']
                        local = (effective is not None and scale is not None and all(f.get('valid') is True
                            and f.get('source') == 'local_ledger' and f.get('fallback_used') is False for f in [effective, scale]))
                        ev = effective.get('value') if effective else None
                        sv = scale.get('value') if scale else None
                        valid = local and finite(ev) and ev >= 0 and float(ev).is_integer() and finite(sv) and sv >= 1
                        normalized = min(1, max(0, ev / sv)) if valid else None
                        expected = weight * normalized if valid else None
                        actual = candidate['contributions']['concurrency']
                        arithmetic = close(actual, expected)
                        flag = candidate['selected_by_scheduler'] == (backend == decision['selected_backend'])
                        contribution_sum = sum(candidate['contributions'].values())
                        normalized_total = contribution_sum / positive_sum
                        residual = candidate['cost'] - normalized_total
                        cost_direct = close(candidate['cost'], normalized_total)
                        counts['valid_local_candidate'] += valid
                        counts['arithmetic_match'] += arithmetic
                        counts['selected_flag_match'] += flag
                        counts['final_cost_directly_reconstructed'] += cost_direct
                        counts['final_cost_adjustment_unbound'] += not cost_direct
                        counts['effective_greater_than_scale'] += valid and ev > sv
                        for name, f in vf.items():
                            sources[name + ':' + (f.get('source', 'MISSING') if f else 'MISSING')] += 1
                            fallbacks[name + ':' + (f.get('fallback_reason', '') if f else 'MISSING')] += 1
                        if valid:
                            effective_values.append(ev)
                            scale_values.append(sv)
                        residuals.append(residual)
                        binding = dict(window=arm['name'], original_ewma_arm=arm['arm'], log_line=line_number,
                            request_id=rid, decision_timestamp=decision['decision_timestamp'], backend_id=backend,
                            fields=vf, all_candidate_effective_counts=local_values, common_scales=common_scales,
                            expected_shared_scale=expected_scale, shared_max_scale_match=shared_scale,
                            configured_concurrency_weight=weight, positive_weight_sum=positive_sum,
                            normalized_concurrency=normalized, expected_contribution=expected,
                            actual_contribution=actual, arithmetic_match=arithmetic,
                            contributions=candidate['contributions'], normalized_total=normalized_total,
                            actual_cost=candidate['cost'], unbound_cost_adjustment=residual,
                            final_cost_directly_reconstructed=cost_direct, selected_by_scheduler=candidate['selected_by_scheduler'],
                            selected_flag_match=flag, selected_backend=decision['selected_backend'], dispatch_match=dispatch)
                        out.write(json.dumps(binding, ensure_ascii=False, separators=(',', ':'), allow_nan=False) + '\n')
                        if not cost_direct and len(bad_cost) < 4:
                            bad_cost.append(binding)
        assert set(seen) == ids and all(n == 1 for n in seen.values())
        assert counts['actual_picks'] == counts['requests'] == counts['dispatch_match']
        assert counts['candidates'] == counts['valid_local_candidate'] == counts['arithmetic_match'] == counts['selected_flag_match']
        summary = dict(window=arm['name'], original_ewma_arm=arm['arm'], counts=dict(counts), unique_request_logs=True,
            positive_weight_sum=positive_sum, effective_count_range=[min(effective_values), max(effective_values)],
            scale_range=[min(scale_values), max(scale_values)], cost_adjustment_range=[min(residuals), max(residuals)],
            sources=dict(sources), fallbacks=dict(fallbacks), scale_mismatch_examples=bad_scale,
            cost_adjustment_examples=bad_cost, log_path=str(run / 'gateway.log'), log_sha256=hc.sha(run / 'gateway.log'),
            request_audit_sha256=hc.sha(run / 'requests-audited.json'), bindings_path=str(output), bindings_sha256=hc.sha(output))
        summaries.append(summary)
        print(json.dumps(dict(window=arm['name'], counts=dict(counts))), flush=True)
    total = collections.Counter()
    for summary in summaries:
        total.update(summary['counts'])
    assert total['requests'] == 12210 and total['candidates'] == 48840
    assert total['shared_max_scale_mismatch'] > 0 and total['final_cost_adjustment_unbound'] > 0
    report = dict(schema='c64-r015-prior-concurrency-audit-v1', status='COMPLETE_PUBLIC_BINDING_INSUFFICIENT',
        started_unix=started, ended_unix=time.time(), windows=summaries, counts=dict(total),
        scope='All12210 previously measured R014 requests; not new samples,not0.40 qualification,not a new performance comparison.',
        explanation='Every logged local numerator/denominator reproduces the concurrency contribution and actual dispatch. Some common denominators differ from max of the four same-decision effective counts; no consistent complete snapshot identity proves their relationship. Logged contribution sums also do not fully reconstruct some final costs; additional adjustments lack complete public binding here.',
        inference_limits=['No claim about implementation root cause or remote backend load.',
            'Mismatched records and additional score adjustments retained verbatim; no repaired counts or promoted sources.',
            'Separate historical EWMA arms remain separate; no new cross-arm causal claim.',
            'Independent full quality NOT_ACCEPTED; fixed-Mock factual FAIL and native cache source UNKNOWN retained.'],
        new_gateway_business_attempts=0, new_adapter_attempts=0, new_performance_windows=0, task_complete=False)
    hc.write_new(HERE / 'prior-r014-concurrency-audit.json', report)
    print(json.dumps(dict(status=report['status'], counts=dict(total))), flush=True)


if __name__ == '__main__':
    main()
