"""Hand-calculated synthetic unit cases; no product/backend execution or performance evidence."""
import copy
import unittest

import measurement as m
import verify_preparation as v


def row(i, ttft=100, tpot=10, **changes):
    return {'request_id': str(i), 'scope': 'measured', 'terminal': 'success',
            'ttft_ms': ttft, 'tpot_ms_per_mock_unit': tpot, 'replay': False,
            'request_class': 'REPEAT', **changes}


class ArithmeticTests(unittest.TestCase):
    def test_linear_quantile_hand_calculation(self):
        self.assertEqual(m.linear_quantile([0, 100], .99), 99)
        self.assertAlmostEqual(m.linear_quantile(list(range(100)), .99), 98.01)

    def test_replay_zero_retained_in_full_population(self):
        r = m.summarize([row(1), row(2, tpot=0, replay=True)], 2)
        self.assertEqual(r['tpot_ms_per_mock_unit']['mean'], 5)
        self.assertEqual(r['tpot_qualified_rows'], 2)
        self.assertEqual(r['replay_zero_tpot_rows'], 1)
        self.assertEqual(r['origin_only_tpot_mean_not_primary'], 10)

    def test_missing_tpot_not_zero_or_filtered_primary(self):
        r = m.summarize([row(1), row(2, tpot=None)], 2)
        self.assertEqual(r['all_rows'], 2)
        self.assertEqual(r['tpot_qualified_rows'], 1)
        self.assertIsNone(r['tpot_ms_per_mock_unit']['mean'])
        self.assertFalse(r['metric_coverage_pass'])

    def test_nonfinite_and_negative_metric_cannot_pass(self):
        for value in [float('nan'), float('inf'), -1, True]:
            self.assertFalse(m.summarize([row(1, tpot=value)], 1)['metric_coverage_pass'])

    def test_every_bad_terminal_retained(self):
        for terminal in m.TERMINALS[1:]:
            r = m.summarize([row(1), row(2, terminal=terminal)], 2)
            self.assertEqual(r['denominators'][terminal], 1)
            self.assertEqual(sum(r['denominators'].values()), 2)
            self.assertFalse(r['metric_coverage_pass'])

    def test_drop_failure_duplicate_and_prime_rejected(self):
        for rows, n in [([row(1)], 2), ([row(1), row(1)], 2), ([row(1, scope='prime')], 1)]:
            with self.assertRaises(ValueError):
                m.summarize(rows, n)

    def test_exact_minimum_and_stretch_boundaries(self):
        d = m.summarize([row(1)], 1)
        self.assertEqual(m.compare_pair(d, m.summarize([row(1, 60, 7)], 1))['numeric_gate'], 'PASS')
        self.assertEqual(m.compare_pair(d, m.summarize([row(1, 50, 6)], 1))['stretch_50_40'], 'PASS')
        self.assertEqual(m.compare_pair(d, m.summarize([row(1, 60.01, 7)], 1))['numeric_gate'], 'FAIL')

    def test_high_hit_share_mean_gain_does_not_pass_tail(self):
        d = m.summarize([row(i) for i in range(100)], 100)
        g = m.summarize([row(i, 20, 0, replay=True) for i in range(90)] + [row(i) for i in range(90, 100)], 100)
        result = m.compare_pair(d, g)
        self.assertGreater(result['all_request_mean_TPOT_reduction'], .8)
        self.assertEqual(result['TTFT_P99_reduction'], 0)
        self.assertEqual(result['numeric_gate'], 'FAIL')

    def test_zero_direct_and_failed_population_not_evaluated(self):
        for d in [m.summarize([row(1, 0, 0)], 1), m.summarize([row(1, terminal='error')], 1)]:
            self.assertEqual(m.compare_pair(d, m.summarize([row(1)], 1))['numeric_gate'], 'NOT_EVALUATED')

    def test_pairs_do_not_pool_away_one_failure(self):
        arms = []
        for phase in m.ORDER:
            good_gateway = phase.endswith('g') and phase != 'c32-p3-g'
            arms.append({'phase_id': phase, 'issue_seconds': 600, 'native_export_complete': True,
                         'comparability_evidence_accepted_by_owner': False, 'native_all_rows': 1,
                         'rows': [row(1, 50 if good_gateway else 100, 5 if good_gateway else 10)]})
        result = m.evaluate_document({'data_kind': 'SYNTHETIC_TEST_ONLY', 'arms': arms})
        self.assertEqual([p['numeric_gate'] for p in result['pairs']], ['PASS', 'PASS', 'FAIL'])
        self.assertFalse(result['all_three_numeric_pass'])
        self.assertEqual(len(result['comparability_blockers']), 6)
        self.assertIn('NOT_GRANTED', result['formal_admission'])

    def test_missing_arm_and_non600_preserved(self):
        with self.assertRaises(ValueError):
            m.evaluate_document({'data_kind': 'SYNTHETIC_TEST_ONLY', 'arms': []})
        arms = [{'phase_id': phase, 'issue_seconds': 60 if phase == m.ORDER[0] else 600,
                 'native_export_complete': True, 'comparability_evidence_accepted_by_owner': True,
                 'native_all_rows': 1, 'rows': [row(1, 50, 5) if phase.endswith('g') else row(1)]}
                for phase in m.ORDER]
        result = m.evaluate_document({'data_kind': 'SYNTHETIC_TEST_ONLY', 'arms': arms})
        self.assertFalse(result['all_three_numeric_pass'])
        self.assertIn('not 600', result['comparability_blockers'][0])

    def test_conditional_mean_feasibility_is_not_p99_prediction(self):
        self.assertAlmostEqual(m.required_hit_share(1, 0, .3)['required_hit_share'], .3)
        self.assertFalse(m.required_hit_share(1, .8, .3)['feasible_under_assumptions'])
        self.assertIn('UNKNOWN', m.required_hit_share(1, 0, .3)['TTFT_P99_prediction'])


class PreparationTests(unittest.TestCase):
    def test_positive_invariants(self):
        v.check(v.documents())

    def test_negative_preparation_controls(self):
        controls = [
            ('issue_is_fee', lambda d: d['budget'].update(issue_lower_bound_is_full_lifecycle_or_charge=True)),
            ('old_balance_available', lambda d: d['budget'].update(current_proven_available_quota_seconds=8540)),
            ('old9800_new_charge', lambda d: d['budget'].update(current_required_quota_seconds=9800)),
            ('C64_to_C32', lambda d: d['budget']['C64_conditional_historical_lifecycle'].update(may_fund_C32=True)),
            ('600s_C64', lambda d: d['freeze']['arms'][-1].update(issue_seconds=600)),
            ('old_cfg_inherit', lambda d: d['matrix'].update(final_candidate_G_CFG_inherited_from_e657=True)),
            ('engineering_bank_formal', lambda d: d['routing'].update(old_public65536_C32x60_OFFONONOFF_is_current_formal_workload=True)),
            ('guess_current_hard_cap', lambda d: d['freeze']['arms'][0].update(final_effective_request_cap=48000)),
            ('money_block_prepare', lambda d: d['budget'].update(currency_unknown_blocks_authorized_engineering_preparation=True)),
            ('invent_joint_pass', lambda d: d['candidate'].update(formal_performance='PASS')),
            ('cross_subtract_handler', lambda d: d['routing'].update(handler8_draft_and_G0_different_full_CFG_may_cross_subtract_cost=True)),
            ('equal_closed_loop_counts', lambda d: d['matrix'].update(closed_loop_count_equality_required=True)),
        ]
        for name, mutate in controls:
            with self.subTest(name=name):
                d = copy.deepcopy(v.documents())
                mutate(d)
                with self.assertRaises(AssertionError):
                    v.check(d)


if __name__ == '__main__':
    unittest.main(verbosity=2)
