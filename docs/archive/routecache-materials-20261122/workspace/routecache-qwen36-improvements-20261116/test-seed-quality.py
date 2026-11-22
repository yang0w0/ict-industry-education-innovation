import unittest

from seed_quality import require_seed_quality


class SeedQualityTests(unittest.TestCase):
    def good(self):
        return {'intent_id': 'fixture', 'status': 200, 'done': True, 'oracle_ok': True,
                'finish_reasons': ['stop'],
                'answer': '{"result":12,"reason":"3 * 4 = 12"}'}

    def test_complete_correct_seed_passes(self):
        self.assertEqual(require_seed_quality([self.good()]), {'passed': True, 'seeds': 1})

    def test_one_bad_seed_aborts_whole_warmup(self):
        for change in [{'oracle_ok': False}, {'done': False}, {'status': 500},
                       {'finish_reasons': ['length']}, {'finish_reasons': []},
                       {'answer': '{"result":true,"reason":"x"}'},
                       {'answer': '{"result":5,"result":12,"reason":"x"}'},
                       {'answer': '{"result":12,"reason":"x","extra":1}'},
                       {'answer': '{"result":12'}, {'answer': '[]'}]:
            with self.subTest(change=change), self.assertRaises(ValueError):
                require_seed_quality([self.good(), dict(self.good(), **change)])
        with self.assertRaises(ValueError):
            require_seed_quality([])
