"""Offline adapters against retained evidence, never service/load startup."""
from pathlib import Path
import gzip
import importlib.util
import json
import sys
import unittest

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location('dg22_runner', HERE/'run.py')
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)


class AdapterTests(unittest.TestCase):
    def test_native_cli_keeps_C64_w8_RP4_60s(self):
        argv = m.run.c.timed_command({'endpoint':'http://127.0.0.1:1/v1/chat/completions',
                    'api_key':'fixture', 'model':'DeepSeek33BV3'}, HERE/'fixture-not-created',
                    m.BASE/'sc64i2/data/requests.jsonl', 6000, 64, 8)
        self.assertTrue(m.run.c.validate_cli(argv, 64)['passed'])
        self.assertEqual(argv[argv.index('--record-processors')+1], '4')
        self.assertEqual(argv[argv.index('--benchmark-duration')+1], '60')

    def test_only_new_routing_section_is_normalized(self):
        import copy
        config = m.run.read(m.BASE/'sc64i2/a02/batches/c064-gateway/native/gateway-config-redacted.json')
        ports = {'gateway': int(config['server']['listen'].rsplit(':',1)[1])}
        for i, ep in enumerate(config['models'][0]['endpoints']):
            ports['mock' if i == 0 else 'mock-slow'] = int(ep['url'].rsplit(':',1)[1])
        expected = m.normalized(config, ports)
        guarded = copy.deepcopy(config)
        guarded['routing']['decode_guard'] = copy.deepcopy(m.CONFIG)
        self.assertEqual(expected, m.normalized(guarded, ports))
        guarded['routing']['log_decisions'] = not guarded['routing']['log_decisions']
        self.assertNotEqual(expected, m.normalized(guarded, ports))

    def test_actual_dual_v3_recovers_existing_final_B24_data(self):
        root = m.BASE/'sc64i2/a04'
        with gzip.open(root/'revalidation-v3/matrix-integrity-verification-v3.json.gz','rt',encoding='utf-8') as f:
            original = json.load(f)
        value = m.run.engine.cost.verify(root/'batches/c064-gateway', original, 'gateway')
        self.assertTrue(value['passed'])
        self.assertTrue(value['count_complete'])
        q = value['actual_dual_quiescence_v2']
        self.assertTrue(q['passed'])
        self.assertEqual(q['initialization_completed'], 4)
        self.assertEqual(q['total_completed_including_initialization'], 1567+4)

    def test_import_did_not_prepare_or_charge(self):
        self.assertFalse(m.CAMPAIGN.exists())
        self.assertFalse((HERE/'plan.json').exists())
        self.assertEqual(m.ORDER, ('B24','DG22','DG22','B24'))


if __name__ == '__main__':
    ledger = m.BASE/'load-ledger.jsonl'
    before = m.run.sha(ledger)
    program = unittest.main(exit=False, verbosity=2)
    assert m.run.sha(ledger) == before, 'Offline adapter check changed charge ledger'
    if not program.result.wasSuccessful():
        raise SystemExit(1)
