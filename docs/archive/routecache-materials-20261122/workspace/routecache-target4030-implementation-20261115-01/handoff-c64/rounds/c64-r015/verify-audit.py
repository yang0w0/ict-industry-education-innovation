"""Independent Decimal reconstruction and full binding-count check."""
import collections
from decimal import Decimal
import json
from pathlib import Path
import sys
import time

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]))
import handoff_control as hc


def main():
    started = time.time()
    report = hc.read(HERE / 'prior-r014-concurrency-audit.json')
    totals = collections.Counter()
    for window in report['windows']:
        assert hc.sha(window['log_path']) == window['log_sha256']
        assert hc.sha(window['bindings_path']) == window['bindings_sha256']
        groups = collections.defaultdict(list)
        count = collections.Counter()
        for text in Path(window['bindings_path']).open(encoding='utf-8'):
            row = json.loads(text)
            groups[row['request_id']].append(row)
            e = Decimal(str(row['fields']['effective_inflight']['value']))
            s = Decimal(str(row['fields']['concurrency_scale']['value']))
            expected = Decimal('0.25') * min(Decimal(1), max(Decimal(0), e / s))
            assert abs(expected - Decimal(str(row['actual_contribution']))) < Decimal('1e-12')
            assert row['dispatch_match'] is True and row['selected_flag_match'] is True
            normalized = sum(Decimal(str(v)) for v in row['contributions'].values()) / Decimal(str(row['positive_weight_sum']))
            direct = abs(Decimal(str(row['actual_cost'])) - normalized) <= Decimal('1e-12')
            assert direct == row['final_cost_directly_reconstructed']
            count['candidates'] += 1
            count['effective_greater_than_scale'] += e > s
            count['final_cost_adjustment_unbound'] += not direct
        for rid, rows in groups.items():
            assert len(rows) == 4 and {r['backend_id'] for r in rows} == {'mock-1', 'mock-2', 'mock-3', 'mock-4'}
            assert sum(r['selected_by_scheduler'] for r in rows) == 1
            expected = max(1, max(r['fields']['effective_inflight']['value'] for r in rows))
            consistent = all(r['fields']['concurrency_scale']['value'] == expected for r in rows)
            assert all(r['shared_max_scale_match'] == consistent for r in rows)
            count['requests'] += 1
            count['shared_max_scale_mismatch'] += not consistent
        for key, value in count.items():
            assert window['counts'][key] == value, (window['window'], key)
        totals.update(count)
    for key, value in totals.items():
        assert report['counts'][key] == value, key
    assert totals['requests'] == 12210 and totals['candidates'] == 48840
    assert totals['shared_max_scale_mismatch'] == 30
    assert totals['effective_greater_than_scale'] == 47
    assert totals['final_cost_adjustment_unbound'] == 2142
    validation = dict(schema='c64-r015-independent-audit-check-v1', status='PASS',
        method='Decimal recomputation from all48840 candidate bindings; group by request; exactly4backends/one selected; original log/binding hashes checked.',
        totals=dict(totals), started_unix=started, ended_unix=time.time(), new_business_requests=0,
        audit_sha256=hc.sha(HERE / 'prior-r014-concurrency-audit.json'), task_complete=False)
    hc.write_new(HERE / 'audit-validation.json', validation)
    requirement = dict(schema='c64-r015-public-contract-requirement-v1', status='OPEN_NOT_IMPLEMENTED',
        owner_module='M7 routing', public_contract='docs/interfaces/routing.md',
        owning_source_scope='internal/routing/; configuration defaults remain owned by their existing modules',
        observations=dict(requests=12210, candidates=48840, denominator_inconsistent_decisions=30,
            effective_count_greater_than_scale_candidates=47, unbound_final_cost_adjustments=2142),
        requirement=['Bind complete-model effective_inflight and common concurrency_scale to one immutable decision snapshot, including pending reservations; expose sufficient identity/time/provenance to verify max(1,max(effective counts)).',
            'Bind every final-score adjustment after positive-weight-sum normalization, including any active default bonus, to the same decision. Equal timestamps alone do not prove equal snapshots.',
            'Retain actual dispatch and all candidate selected flags, which already bind successfully. Preserve missing/fallback/inconsistent cases as ineligible rather than repairing evidence.',
            'Investigate within M7 first. If M4 or M11 changes are necessary, register the exact cross-module interface requirement and stop before editing them.'],
        not_claimed=['No implementation root cause proven.', 'No remote utilization or remaining-work inference.',
            'No performance or correctness result for concurrency0.40.', 'No production/default/binary change in R015.'],
        evidence=[dict(path=str(HERE / f), sha256=hc.sha(HERE / f)) for f in
                  ['prior-r014-concurrency-audit.json', 'audit-validation.json']], task_complete=False)
    hc.write_new(HERE / 'public-contract-requirement.json', requirement)
    hc.write_new(HERE / 'eligibility-result.json', dict(schema='c64-r015-concurrency-eligibility-v1',
        status='EXCLUDE_UNQUALIFIED_CONCURRENCY040_RETAIN025', eligibility_pass=False,
        reason='Public evidence cannot certify complete shared-max snapshot and every final-score adjustment; excluded before prospective new-weight traffic.',
        selected_variable='routing.weights.concurrency0.25_vs0.40', prospective_contrast='NOT_RUN',
        prior_observed_config='concurrency0.25 in distinct old EWMA0.20/0.40 windows; not a new matched comparison',
        full_prior_population_audited=dict(requests=12210, candidates=48840),
        new_gateway_business_attempts=0, new_adapter_attempts=0, conservative_combined_attempt_upper_bound=0,
        allowed_maximum_combined_attempts=256, performance_windows=0,
        deployed_or_adopted=False, retained_concurrency=.25,
        prior_factual_failures='RETAINED', prior_native_cache_sources='UNKNOWN_RETAINED',
        independent_full_quality='NOT_ACCEPTED', real_generation_model='NOT_RUN',
        evidence=requirement['evidence'] + [dict(path=str(HERE / 'public-contract-requirement.json'),
                                                sha256=hc.sha(HERE / 'public-contract-requirement.json'))], task_complete=False))
    print(json.dumps(dict(status='PASS_DECIMAL_AUDIT_BOUNDED_EXCLUSION', totals=dict(totals), new_business_attempts=0)))


if __name__ == '__main__':
    main()
