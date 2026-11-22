"""Decision-boundary fixtures, no services or load."""
import copy
import importlib.util
from pathlib import Path
import unittest

spec = importlib.util.spec_from_file_location('factorial_evaluate', Path(__file__).with_name('evaluate.py'))
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)


def fixture():
    required = ('all_requests_successful', 'no_errors_timeouts_cancellations',
                'no_missing_records', 'no_backend_leak', 'actual_C30_w4_RP2',
                'resource_gates', 'initialization_actual_four_origins',
                'HIT_Do_zero', 'HIT_answer_provenance_correct',
                'DG22_training_real_successful_origins_only')
    values = {'A': (1000., 20.), 'B': (800., 18.), 'C': (450., 16.), 'D': (400., 12.)}
    arms = []
    for i, kind in enumerate(module.ORDER, 1):
        p99, tpot = values[kind]
        arms.append({'index': i, 'native_TTFT_ms': {'p99': p99, 'p50': p99/2, 'p95': p99*.9},
            'groups': {'ALL': {'delivery_TPOT_ms_per_Mock_unit': {'avg': tpot}}},
            'native_request_throughput': {'avg': 30.}, 'work_units_throughput': 1200.,
            'gateway_cpu_seconds_per_success': .002, 'gateway_peak_rss_bytes': 100000000,
            'acceptance_checks': dict.fromkeys(required, True)})
    return {'arms': arms}


def comparison(summary, name):
    return next(c for c in module.evaluate(summary)['comparisons'] if c['comparison'] == name)


class DecisionTests(unittest.TestCase):
    def test_expected_success(self):
        s = fixture()
        for name in ('D/A', 'D/B', 'D/C'):
            self.assertTrue(comparison(s, name)['both_pairs_passed'])

    def test_noise_blocks_apparent_gain(self):
        s = fixture()
        s['arms'][7]['native_TTFT_ms']['p99'] = 900.
        c = comparison(s, 'D/A')
        self.assertFalse(c['both_pairs_passed'])
        self.assertTrue(c['pairs'][0]['target_values']['TTFT_P99_at_least_30pct'])
        self.assertFalse(c['pairs'][0]['baseline_noise_passed'])

    def test_no_pair_average_rescue(self):
        s = fixture()
        s['arms'][4]['groups']['ALL']['delivery_TPOT_ms_per_Mock_unit']['avg'] = 17.
        c = comparison(s, 'D/A')
        self.assertTrue(c['pairs'][0]['overall_passed'])
        self.assertFalse(c['pairs'][1]['overall_passed'])
        self.assertFalse(c['both_pairs_passed'])

    def test_479_cap_does_not_replace_same_round_protection(self):
        s = fixture()
        s['arms'][3]['native_TTFT_ms']['p99'] = 451.
        p = comparison(s, 'D/C')['pairs'][0]
        self.assertTrue(p['primary_gates']['P99_at_most_479ms'])
        self.assertFalse(p['primary_gates']['P99_no_worse_than_same_round_C'])
        self.assertFalse(p['overall_passed'])

    def test_unknown_correctness_is_not_success(self):
        s = fixture()
        s['arms'][3]['acceptance_checks'].pop('HIT_answer_provenance_correct')
        self.assertFalse(comparison(s, 'D/A')['pairs'][0]['overall_passed'])

    def test_incomplete_population_not_scored(self):
        s = fixture()
        s['arms'] = s['arms'][:4]
        c = comparison(s, 'D/A')
        self.assertIsNone(c['baseline_P99_noise_fraction'])
        self.assertEqual(c['pairs'][1]['status'], 'NOT_MEASURED')


if __name__ == '__main__':
    unittest.main()
