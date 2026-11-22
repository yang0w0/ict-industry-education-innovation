"""Identical no-network saved-review fixtures against frozen v1 or prospective v2."""
import importlib
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

HERE=Path(__file__).resolve().parent
VERSION=os.environ.get('OO_FIXTURE_VERSION','v2')
suffix='' if VERSION=='v1' else '_v2'
cost=importlib.import_module('overlap_cost_gate'+suffix)
controller=importlib.import_module('overlap_oo_controller'+suffix)


class IndependentRegressions(unittest.TestCase):
    def test_saved_prime_actual_attempts_not_assumed_one(self):
        case=json.loads((HERE/'OO-COST-RED-v1.json').read_text('utf-8'))['cases'][0]
        value=cost.analyze(case['access'],case['stages'],case['units'],case['prime_ids'],case['role'],case['quiescent'])
        self.assertFalse(value['passed']);self.assertFalse(value['count_complete'])
        self.assertIsNone(value['all_executed_Mock_work_units'])
        self.assertEqual(value['total_known_Do_calls_including_four_primes'],2)

    def test_saved_invalid_emitter_cannot_claim_full_zero_cost(self):
        case=json.loads((HERE/'OO-COST-RED-v1.json').read_text('utf-8'))['cases'][1]
        value=cost.analyze(case['access'],case['stages'],case['units'],case['prime_ids'],case['role'],case['quiescent'])
        self.assertFalse(value['passed']);self.assertFalse(value['count_complete'])
        self.assertIsNone(value['all_executed_Mock_work_units'])
        self.assertEqual(sum(value['observed_work_units_by_delivery'].values()),value['all_observed_Mock_work_units'])

    def test_quiescence_deadline_rechecked_after_return(self):
        for initial,returned in ((0,11),(235,241)):
            with self.subTest(initial=initial,returned=returned):
                class Clock:
                    value=initial
                    def read(self):return self.value
                clock=Clock()
                class Stack:
                    _ports={'mock':1}
                    _overlap_load_start=0
                    def _request(self,*args,**kwargs):
                        clock.value=returned
                        return 200,{},b'{"inflight":0,"waiting":0,"decoding_tokens":0}'
                with tempfile.TemporaryDirectory(prefix='oo-independent-deadline-') as tmp:
                    with patch.object(controller.time,'monotonic',clock.read):
                        try:controller.quiescence(Stack(),Path(tmp))
                        except RuntimeError:pass
                    receipt=json.loads((Path(tmp)/'backend-quiescence.json').read_text())
                    self.assertFalse(receipt['passed'])
                    self.assertTrue(receipt['forced_or_unverified_terminal_cost'])
                    poll=json.loads((Path(tmp)/'backend-quiescence-polls.jsonl').read_text().splitlines()[-1])
                    self.assertEqual(poll['status']['inflight'],0)
                    self.assertFalse(poll['within_frozen_deadlines'])

    def test_original_prime_header_and_usage_witness(self):
        self.assertTrue(hasattr(controller,'prime_source'),'Original prime path has no response-request-ID capture')
        source=controller.prime_source()
        self.assertIn('response_request_id',source)
        self.assertIn('for index, source in enumerate(self.sources, 1):',source)
        self.assertEqual(source.count('self._request('),1)
        raw=b'data: {"usage":{"completion_tokens":20,"prompt_tokens":3,"total_tokens":23}}\n\ndata: [DONE]\n\n'
        self.assertEqual(cost.prime_completion_units(raw),20)
        with self.assertRaises(ValueError):cost.prime_completion_units(b'data: [DONE]\n\n')


if __name__=='__main__':unittest.main(verbosity=2)
