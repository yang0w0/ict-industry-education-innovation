import unittest
from audit import residual_lower_bound, stats, unique


class EvidenceTests(unittest.TestCase):
    def test_causal_bound_uses_durations_not_cross_process_origins(self):
        self.assertAlmostEqual(residual_lower_bound(120., 100_000_000, 109_000_000), 111.)
        self.assertEqual(residual_lower_bound(120., 0, 150_000_000), 0.)

    def test_missing_or_invalid_is_unknown(self):
        for data in [(None, 0, 1), (0, 0, 1), (120, None, 1), (120, 0, None), (120, 20, 10)]:
            self.assertIsNone(residual_lower_bound(*data))
        self.assertEqual(stats([None])['n'], 0)
        self.assertIsNone(stats([None])['p99'])
        self.assertEqual(stats([0, None])['mean'], 0)

    def test_duplicate_identity_fails(self):
        with self.assertRaises(ValueError):
            unique([{'id':'a'}, {'id':'a'}], 'id')


if __name__ == '__main__':
    unittest.main()
