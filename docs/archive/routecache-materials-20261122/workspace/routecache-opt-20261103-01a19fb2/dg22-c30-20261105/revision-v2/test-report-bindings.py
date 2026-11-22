"""Narrow proof that only the infra2 binding/budget context changed."""
import copy
import importlib.util
from pathlib import Path
import tempfile
import unittest

HERE=Path(__file__).resolve().parent


def load(path,name):
    spec=importlib.util.spec_from_file_location(name,path);m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m);return m


r=load(HERE/'report.py','r2_report')
e=load(HERE/'evaluate.py','r2_evaluate')
fixtures=load(HERE.parent/'test-report.py','r1_frozen_fixture')


class BindingTests(unittest.TestCase):
    def test_only_new_population_and_scope_are_accepted(self):
        r.validate_binding({'campaign_root':str(r.CAMPAIGN),'scope':r.SCOPE})
        with self.assertRaises(ValueError):r.validate_binding({'campaign_root':str(r.BASE/'dg30n'),'scope':r.SCOPE})
        with self.assertRaises(ValueError):r.validate_binding({'campaign_root':str(r.CAMPAIGN),'scope':'native_C30_w4_RP2_DG22_ABBA_v1'})

    def test_bound_module_uses_new_HERE_and_original_shared_BASE(self):
        m=r.load_bound_report()
        self.assertEqual(m.HERE,HERE);self.assertEqual(m.BASE,r.BASE)
        with tempfile.TemporaryDirectory() as directory:
            table=m.report_module(Path(directory),{'campaign_root':str(r.CAMPAIGN)})
            self.assertEqual(table.CAMPAIGN,r.CAMPAIGN);self.assertEqual(table.INPUT_HERE,HERE)
            self.assertEqual(table.ORDER,('B24','DG22','DG22','B24'))

    def test_numerical_pair_gates_unchanged_and_no_old_failure_population(self):
        summary=fixtures.summary();summary['phase']=r.SCOPE
        m=e.load_bound_evaluator();actual=m.evaluate(summary,fixtures.reg(),True,fixtures.PLAN)
        expected=fixtures.e.evaluate(summary,fixtures.reg(),True,fixtures.PLAN)
        self.assertEqual(actual['comparisons'],expected['comparisons']);self.assertEqual(actual['failed_gates'],expected['failed_gates'])
        self.assertFalse(actual['prior_failed_setup_in_performance_populations'])
        summary['phase']='old'
        with self.assertRaises(ValueError):m.evaluate(summary,fixtures.reg(),True,fixtures.PLAN)

    def test_prior250_is_already_in_global_charge_not_subtracted_twice(self):
        m=r.load_bound_report()
        for total,phase in [(49762,0),(50012,250),(50762,1000)]:
            self.assertEqual(m.budget_display(total,phase)['unreserved_seconds'],19998)
        self.assertEqual(m.budget_display(50012,250,True)['C30_unactivated_reservation_released_seconds'],750)


if __name__=='__main__':unittest.main(verbosity=2)
