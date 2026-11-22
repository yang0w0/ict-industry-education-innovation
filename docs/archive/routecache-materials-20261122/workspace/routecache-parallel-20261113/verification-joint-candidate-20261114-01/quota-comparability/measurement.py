"""Offline arithmetic only. No execution, financial, or formal-admission authority."""
import argparse
import collections
import json
import math
from pathlib import Path

TERMINALS = ('success', 'error', 'timeout', 'cancelled', 'not_dispatched')
ORDER = ['c32-p1-d', 'c32-p1-g', 'c32-p2-g', 'c32-p2-d', 'c32-p3-d', 'c32-p3-g']
PAIRS = [('c32-p1-d', 'c32-p1-g'), ('c32-p2-d', 'c32-p2-g'), ('c32-p3-d', 'c32-p3-g')]


def number(value):
    return type(value) in (int, float) and math.isfinite(value) and value >= 0


def linear_quantile(values, probability):
    if not values:
        return None
    ordered = sorted(values)
    position = (len(ordered) - 1) * probability
    left = math.floor(position)
    fraction = position - left
    return ordered[left] * (1 - fraction) + ordered[min(left + 1, len(ordered) - 1)] * fraction


def summarize(rows, population):
    """A declared complete request population is mandatory; never drop bad rows."""
    if not isinstance(population, int) or isinstance(population, bool) or population < 1:
        raise ValueError('Complete native population must be a positive integer')
    if len(rows) != population:
        raise ValueError('Population mismatch: keep all errors and terminal rows')
    if len({r['request_id'] for r in rows}) != population:
        raise ValueError('Duplicate request identity')
    if any(r.get('terminal') not in TERMINALS for r in rows):
        raise ValueError('Unknown request terminal')
    if any(r.get('scope') != 'measured' for r in rows):
        raise ValueError('Prime/control requests must have separate accounting')
    counts = {k: sum(r['terminal'] == k for r in rows) for k in TERMINALS}
    ttft = [r['ttft_ms'] for r in rows if number(r.get('ttft_ms'))]
    tpot = [r['tpot_ms_per_mock_unit'] for r in rows if number(r.get('tpot_ms_per_mock_unit'))]
    eligible = counts['success'] == population and len(ttft) == len(tpot) == population
    origin = [r['tpot_ms_per_mock_unit'] for r in rows if r.get('replay') is False
              and r['terminal'] == 'success' and number(r.get('tpot_ms_per_mock_unit'))]
    return {'all_rows': population, 'dispatched': population - counts['not_dispatched'],
            'denominators': counts, 'ttft_qualified_rows': len(ttft), 'tpot_qualified_rows': len(tpot),
            'ttft_ms': {'p99': linear_quantile(ttft, .99)} if eligible else {'p99': None},
            'tpot_ms_per_mock_unit': {'mean': sum(tpot) / population if eligible else None},
            'qualified_only_descriptive_tpot_mean_not_primary': sum(tpot) / len(tpot) if tpot else None,
            'replay_rows': sum(r.get('replay') is True for r in rows),
            'replay_zero_tpot_rows': sum(r.get('replay') is True and r.get('tpot_ms_per_mock_unit') == 0 for r in rows),
            'origin_only_qualified_rows': len(origin),
            'origin_only_tpot_mean_not_primary': sum(origin) / len(origin) if origin else None,
            'observed_request_classes': dict(collections.Counter(r.get('request_class', 'UNCLASSIFIED') for r in rows)),
            'metric_coverage_pass': eligible}


def compare_pair(direct, gateway):
    if not direct['metric_coverage_pass'] or not gateway['metric_coverage_pass']:
        return {'numeric_gate': 'NOT_EVALUATED', 'reason': 'Incomplete/failing full request denominator'}
    dp = direct['ttft_ms']['p99']
    dt = direct['tpot_ms_per_mock_unit']['mean']
    if dp <= 0 or dt <= 0:
        return {'numeric_gate': 'NOT_EVALUATED', 'reason': 'Nonpositive direct reference metric'}
    p = 1 - gateway['ttft_ms']['p99'] / dp
    t = 1 - gateway['tpot_ms_per_mock_unit']['mean'] / dt
    # Compare values directly at the registered boundaries to avoid percentage cancellation.
    minimum = gateway['ttft_ms']['p99'] <= .6 * dp and gateway['tpot_ms_per_mock_unit']['mean'] <= .7 * dt
    stretch = gateway['ttft_ms']['p99'] <= .5 * dp and gateway['tpot_ms_per_mock_unit']['mean'] <= .6 * dt
    return {'D_TTFT_P99': dp, 'G_TTFT_P99': gateway['ttft_ms']['p99'],
            'D_all_request_mean_TPOT': dt, 'G_all_request_mean_TPOT': gateway['tpot_ms_per_mock_unit']['mean'],
            'TTFT_P99_reduction': p, 'all_request_mean_TPOT_reduction': t,
            'numeric_gate': 'PASS' if minimum else 'FAIL', 'stretch_50_40': 'PASS' if stretch else 'FAIL',
            'formal_admission': 'NOT_GRANTED_BY_THIS_ARITHMETIC_HELPER'}


def required_hit_share(miss_to_direct_ratio, hit_to_direct_ratio, target_reduction):
    """Conditional mean-TPOT mixture, never an observed performance forecast."""
    a, b, t = miss_to_direct_ratio, hit_to_direct_ratio, target_reduction
    if not number(a) or not number(b) or not 0 <= t < 1 or a <= b:
        raise ValueError('Require finite ratios with miss ratio > hit ratio and target in [0,1)')
    threshold = (a - (1 - t)) / (a - b)
    return {'required_hit_share': max(0.0, threshold), 'feasible_under_assumptions': threshold <= 1,
            'assumption': 'Same request/output distribution; weighted TPOT means; miss/hit ratios supplied, not measured here',
            'TTFT_P99_prediction': 'UNKNOWN; a mean mixture cannot establish a tail quantile'}


def evaluate_document(document):
    """Optional future normalized-file audit. Hash/source witnessing belongs to the owning controller."""
    if document.get('data_kind') not in ['OBSERVED_NORMALIZED_NATIVE_DATA', 'SYNTHETIC_TEST_ONLY']:
        raise ValueError('Explicit data_kind required')
    arms = document['arms']
    if [a['phase_id'] for a in arms] != ORDER:
        raise ValueError('All six original arms in DGGDDG order required; no replacement')
    results = {}
    blockers = []
    for arm in arms:
        if arm.get('issue_seconds') != 600:
            blockers.append(arm['phase_id'] + ': issue length is not 600 seconds')
        if arm.get('native_export_complete') is not True:
            blockers.append(arm['phase_id'] + ': incomplete native export')
        if arm.get('comparability_evidence_accepted_by_owner') is not True:
            blockers.append(arm['phase_id'] + ': comparability remains unproven')
        results[arm['phase_id']] = summarize(arm['rows'], arm['native_all_rows'])
    pair_results = [{'D': d, 'G': g, **compare_pair(results[d], results[g])} for d, g in PAIRS]
    return {'data_kind': document['data_kind'], 'arms': results, 'pairs': pair_results,
            'all_three_numeric_pass': not blockers and all(p['numeric_gate'] == 'PASS' for p in pair_results),
            'comparability_blockers': blockers,
            'source_and_closure_integrity': 'NOT_VERIFIED_BY_THIS_HELPER',
            'formal_admission': 'NOT_GRANTED_BY_THIS_HELPER; owning source, clocks, witnesses, resources and authorization remain separate',
            'performance_claim_allowed_from_synthetic': False}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--normalized-data', type=Path, required=True)
    args = parser.parse_args()
    document = json.loads(args.normalized_data.read_text(encoding='utf-8'))
    print(json.dumps(evaluate_document(document), ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
