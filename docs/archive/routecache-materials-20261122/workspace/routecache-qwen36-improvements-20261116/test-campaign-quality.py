import ast
import concurrent.futures
import json
from pathlib import Path
import tempfile
import unittest
from unittest import mock

from seed_quality import require_seed_quality


class CampaignQualityTests(unittest.TestCase):
    def run_prime(self, result, finish):
        # Exercise the actual warmup/parser without importing server-only tools.
        tree = ast.parse(Path(__file__).with_name('campaign.py').read_text(encoding='utf-8'))
        prime = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == 'prime')
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            (root/'inputs').mkdir()
            (root/'inputs/seed.jsonl').write_text('{}\n')
            (root/'inputs/seed.labels.jsonl').write_text('{"answer":12,"intent_id":"fixture"}\n')
            answer = json.dumps({'result':result,'reason':'3 * 4 = 12'})
            event = {'choices':[{'delta':{'content':answer},'finish_reason':finish}]}
            raw = ('data: '+json.dumps(event)+'\n\ndata: [DONE]\n\n').encode()
            saved, timer = mock.Mock(), mock.Mock()
            scope = {'ROOT':root,'json':json,'concurrent':concurrent,
                     'request':lambda *a,**k:(200,raw),'save':saved,'time':timer,
                     'require_seed_quality':require_seed_quality}
            exec(compile(ast.Module(body=[prime],type_ignores=[]), 'campaign.py','exec'),scope)
            if result != 12 or finish != 'stop':
                with self.assertRaises(ValueError):
                    scope['prime']('unused',root)
                timer.sleep.assert_not_called()
            else:
                rows = scope['prime']('unused',root)
                self.assertEqual(rows[0]['finish_reasons'],['stop'])
                timer.sleep.assert_called_once_with(6)
            saved.assert_called_once()  # Failing evidence is retained too.

    def test_wrong_answer_aborts_after_recording_evidence(self):
        self.run_prime(13,'stop')

    def test_correct_but_truncated_answer_aborts(self):
        self.run_prime(12,'length')

    def test_good_warmup_proceeds(self):
        self.run_prime(12,'stop')
