"""Frozen C30 factorial comparisons; read-only, no traffic entry point."""
import argparse
import json
from pathlib import Path

ORDER = ('A', 'B', 'C', 'D', 'D', 'C', 'B', 'A')
PAIRS = {'D/A': ((1, 4), (8, 5)), 'D/B': ((2, 4), (7, 5)),
         'D/C': ((3, 4), (6, 5)), 'B/A': ((1, 2), (8, 7)),
         'C/A': ((1, 3), (8, 6))}
LIMITS = {'TTFT_P50': .05, 'TTFT_P95': .03, 'TPOT': .03,
          'RPS': .03, 'work_per_second': .03, 'CPU_per_success': .10,
          'gateway_RSS': .15}


def metrics(a):
    return {'TTFT_P99': a['native_TTFT_ms']['p99'],
            'TTFT_P50': a['native_TTFT_ms']['p50'],
            'TTFT_P95': a['native_TTFT_ms']['p95'],
            'TPOT': a['groups']['ALL']['delivery_TPOT_ms_per_Mock_unit']['avg'],
            'RPS': a['native_request_throughput']['avg'],
            'work_per_second': a['work_units_throughput'],
            'CPU_per_success': a['gateway_cpu_seconds_per_success'],
            'gateway_RSS': a['gateway_peak_rss_bytes']}


def quality(a):
    """UNKNOWN is not a pass. Proofs must be populated from actual artifacts."""
    checks = a.get('acceptance_checks', {})
    required = ('all_requests_successful', 'no_errors_timeouts_cancellations',
                'no_missing_records', 'no_backend_leak', 'actual_C30_w4_RP2',
                'resource_gates', 'initialization_actual_four_origins',
                'HIT_Do_zero', 'HIT_answer_provenance_correct',
                'DG22_training_real_successful_origins_only')
    return {k: checks.get(k) is True for k in required}


def evaluate(summary):
    arms = {a['index']: a for a in summary['arms']}
    results = []
    for name, pairs in PAIRS.items():
        control_ids = [p[0] for p in pairs]
        if all(i in arms for i in control_ids):
            values = [metrics(arms[i])['TTFT_P99'] for i in control_ids]
            noise = abs(values[0]-values[1]) / ((values[0]+values[1])/2)
        else:
            noise = None
        repetitions = []
        for repetition, (control_id, treatment_id) in enumerate(pairs, 1):
            if control_id not in arms or treatment_id not in arms:
                repetitions.append({'pair': repetition, 'control_arm': control_id,
                                    'treatment_arm': treatment_id, 'status': 'NOT_MEASURED',
                                    'overall_passed': False})
                continue
            x, y = metrics(arms[control_id]), metrics(arms[treatment_id])
            gain = {k: (x[k]-y[k])/x[k] if x[k] else None for k in x}
            protections = {k: (y[k] >= x[k]*(1-limit) if k in ('RPS', 'work_per_second')
                              else y[k] <= x[k]*(1+limit)) for k, limit in LIMITS.items()}
            targets = {'TTFT_P99_at_least_30pct': gain['TTFT_P99'] >= .30,
                       'all_request_mean_TPOT_at_least_20pct': gain['TPOT'] >= .20}
            if name == 'D/C':
                primary = {'P99_no_worse_than_same_round_C': y['TTFT_P99'] <= x['TTFT_P99'],
                           'P99_at_most_479ms': y['TTFT_P99'] <= 479.0}
            elif name in ('D/A', 'D/B'):
                primary = targets
            else:
                primary = {'descriptive_only': True}
            qx, qy = quality(arms[control_id]), quality(arms[treatment_id])
            valid = noise is not None and noise <= .05 and all(qx.values()) and all(qy.values())
            passed = valid and all(primary.values()) and all(protections.values())
            repetitions.append({'pair': repetition, 'control_arm': control_id,
                'treatment_arm': treatment_id, 'control': x, 'treatment': y,
                'reduction_fraction': gain, 'target_values': targets,
                'primary_gates': primary, 'protection_gates': protections,
                'control_quality': qx, 'treatment_quality': qy,
                'baseline_noise_passed': noise is not None and noise <= .05,
                'valid_for_decision': valid, 'overall_passed': passed,
                'status': 'PASS_PRIMARY_ONLY_PENDING_INDEPENDENT_CONFIRMATION' if passed else 'FAIL_OR_UNKNOWN'})
        results.append({'comparison': name, 'baseline': name.split('/')[1],
            'baseline_P99_noise_fraction': noise, 'noise_limit_fraction': .05,
            'pairs': repetitions, 'both_pairs_passed': all(p['overall_passed'] for p in repetitions)})
    return {'schema': 'C30_cache_DG22_factorial_verdict_v1', 'order': ORDER,
            'comparisons': results, 'independent_new_order_confirmation': 'NOT_IN_THIS_PRIMARY_VERDICT',
            'baseline_scope': 'A/B are B24 gateways; neither is competition direct backend',
            'historical_B24_9_0187pct_noise_ruling_retained': True,
            'C64_direct_real_model': 'NOT_MEASURED'}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('summary', type=Path)
    parser.add_argument('--output', type=Path)
    args = parser.parse_args()
    value = evaluate(json.loads(args.summary.read_text('utf-8')))
    output = args.output or args.summary.parent/'verdict.json'
    if output.exists():
        raise FileExistsError('Preserve existing verdict; choose a new output')
    output.write_text(json.dumps(value, ensure_ascii=False, indent=2)+'\n', 'utf-8')
    print(json.dumps({'output': str(output), 'comparisons': {v['comparison']: v['both_pairs_passed'] for v in value['comparisons']}}))


if __name__ == '__main__':
    main()
