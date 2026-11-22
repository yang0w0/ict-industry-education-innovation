"""Narrow offline C30 layout/scope/clock adaptation checks; no preparation."""
from pathlib import Path
import ast
import copy
import importlib.util
import json
import sys
import unittest

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location('C30_runner_under_test', HERE/'run.py')
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)


class C30Tests(unittest.TestCase):
    def argv(self):
        return m.timed_command({'endpoint':'http://127.0.0.1:1/v1/chat/completions',
                                'api_key':'fixture','model':'DeepSeek33BV3'},HERE/'not-created',
                               m.BASE/'dg22n/data/requests.jsonl',6000,30,4)

    def test_real_AIPerf_config_is_exactly_C30_w4_RP2_60s(self):
        self.assertEqual(m.validate_cli(self.argv()), {'passed':True,'concurrency':30,'workers':4,'record_processors':2,'duration':60,'offline_only':True})

    def test_old_C64_worker8_and_RP4_are_each_rejected(self):
        for flag,value in (('--concurrency','64'),('--workers-max','8'),('--record-processors','4')):
            argv=self.argv();argv[argv.index(flag)+1]=value
            with self.assertRaises((ValueError,RuntimeError)):m.validate_cli(argv)
        for count,concurrency,workers in ((6000,64,4),(6000,30,8),(600,30,4)):
            with self.assertRaises(ValueError):m.timed_command({},HERE/'not-created',HERE/'input',count,concurrency,workers)

    def test_generated_runner_and_window_are_exclusively_C30(self):
        source=m.runner_source(30);ast.parse(source)
        self.assertNotIn('c064',source)
        self.assertIn('count, concurrency, workers = (6000, 30, 4)',source)
        self.assertIn("'workers': workers, 'record_processors': 2",source)
        self.assertIn("'--record-processors', '2'",source)
        self.assertIn(m.SCOPE,source)
        for c in (1,64):
            with self.assertRaises(ValueError):m.runner_source(c)

    def test_full_verifier_uses_worker4_RP2_not_old_expectations(self):
        source=m.checks.adapted_worker_source()
        self.assertIn("('--workers-max','4')",source)
        self.assertIn("('--record-processors','2')",source)
        self.assertNotIn("('--record-processors','4')",source)
        with self.assertRaises(ValueError):m.checks.verify(HERE/'c064-gateway',HERE/'labels',concurrency=64)

    def test_window_C64_worker8_RP4_are_each_rejected(self):
        good={'case':'c030-gateway','scope':m.SCOPE,'concurrency':30,'workers':4,'record_processors':2,'planned_requests':6000}
        self.assertTrue(m.checks.validate_window_values(good))
        for key,value in (('case','c064-gateway'),('concurrency',64),('workers',8),('record_processors',4),('scope','old_C64')):
            bad=dict(good);bad[key]=value
            with self.assertRaises(ValueError):m.checks.validate_window_values(bad)

    def test_new_memory_rules_are_scoped_and_take_stricter_general_floor(self):
        self.assertEqual(m.required_memory('prearm'),14495514624)
        self.assertEqual(m.required_memory('fresh'),14495514624)
        self.assertEqual(m.required_memory('native_start'),12884901888)
        self.assertEqual(m.required_memory('runtime'),8053063680)
        from admission import LIMITS
        previous=LIMITS['memory_floor_bytes']
        try:
            LIMITS['memory_floor_bytes']=10*1024**3
            self.assertEqual(m.required_memory('runtime'),int(10.5*1024**3))
        finally:LIMITS['memory_floor_bytes']=previous
        with self.assertRaises(ValueError):m.required_memory('prearm','native_C64_S1_DG22_disabled_ABBA_v1')
        self.assertTrue(m.validate_gate_location(m.CAMPAIGN/'a01',m.CAMPAIGN/'a01/batches/c030-gateway/native-start-headroom.json'))
        with self.assertRaises(ValueError):m.validate_gate_location(m.BASE/'dg22n/a01')
        with self.assertRaises(ValueError):m.validate_gate_location(m.CAMPAIGN/'a01',m.CAMPAIGN/'a01/batches/c064-gateway/native-start-headroom.json')

    def test_actual_original_dual_v3_data_remains_recoverable(self):
        # A pure path-mapping fixture uses the actual retained final B24 arm.
        # It never creates a C30 arm or presents these C64 data as C30 results.
        virtual=HERE/'virtual-not-created/a04'
        actual=m.BASE/'sc64i2/a04'
        def bind(path):
            path=Path(path)
            if path == virtual.parent.parent/'heterogeneous-c30-20261105/run.py':
                return m.BASE/'heterogeneous-c30-20261105/run.py'
            rel=path.relative_to(virtual)
            text=rel.as_posix()
            if text.startswith('c064/'):
                raise AssertionError('Old C64 stack hardcode survived C30 validator adaptation')
            text=text.replace('c030/nt','c064/nt').replace('c030-gateway','c064-gateway')
            result=actual/text
            return result if result.exists() else Path(str(result)+'.gz')
        value=m.checks.validate_dual_v3(virtual/'batches/c030-gateway',bind)
        self.assertTrue(value['passed'])
        self.assertEqual(value['initialization_completed'],4)
        self.assertEqual(value['total_completed_including_initialization'],1571)

    def test_no_campaign_or_load_is_created_by_tests(self):
        self.assertFalse(m.CAMPAIGN.exists())
        self.assertFalse((HERE/'plan.json').exists())
        self.assertEqual(m.run.SCOPE,m.SCOPE)
        self.assertEqual(m.run.c.LEVELS,(30,))


if __name__=='__main__':
    ledger=m.BASE/'load-ledger.jsonl';before=m.run.sha(ledger)
    program=unittest.main(exit=False,verbosity=2)
    assert m.run.sha(ledger)==before,'Offline checks changed ledger'
    if not program.result.wasSuccessful():raise SystemExit(1)
