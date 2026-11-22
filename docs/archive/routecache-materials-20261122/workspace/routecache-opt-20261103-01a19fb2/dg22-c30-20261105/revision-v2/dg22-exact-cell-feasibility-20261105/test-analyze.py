from decimal import Decimal
import importlib.util
from pathlib import Path
import unittest

spec=importlib.util.spec_from_file_location('exact',Path(__file__).with_name('analyze.py'))
s=importlib.util.module_from_spec(spec);spec.loader.exec_module(s)


def sample(i,selected,observed,t='10',d='5'):
    return dict(request_id=str(i),selected_ns=selected,observed_ns=observed,TMS=Decimal(t),DMS=Decimal(d))


def samples():
    return [sample(f'f{i}',i,10+i) for i in range(8)]+[sample(f'c{i}',20+i,30+i) for i in range(8)]+[sample(f'h{i}',40+i,50+i) for i in range(8)]


class SingleTemporalRefresh(unittest.TestCase):
    def test_first8_fixed_mean(self):
        r=samples()+[sample('later',100,101,'999','999')];m=s.make_model(('n',1,0,2,3),r)
        self.assertEqual((len(m['fit']),len(m['cal']),len(m['hold']),m['TMS'],m['ready_ns']),(8,8,8,Decimal(10),57))

    def test_inflight_at_readiness_excluded(self):
        r=samples()+[sample('earlier_inflight',16,19,'999','999')]
        m=s.make_model(('n',1,0,2,3),r)
        self.assertNotIn('earlier_inflight',[r['request_id'] for r in m['cal']])

    def test_phase_selection_strictly_after_ready(self):
        r=samples()+[sample('same_fit_clock',17,18),sample('same_cal_clock',37,38)]
        m=s.make_model(('n',1,0,2,3),r)
        self.assertNotIn('same_fit_clock',[r['request_id'] for r in m['cal']])
        self.assertNotIn('same_cal_clock',[r['request_id'] for r in m['hold']])

    def test_holdout_failure_does_not_retry(self):
        r=samples();r[-1]['TMS']=Decimal(11)
        r += [sample('new'+str(i),100+i,110+i) for i in range(8)]
        m=s.make_model(('n',1,0,2,3),r)
        self.assertFalse(m['passed']);self.assertEqual(m['T_covered'],7)

    def test_ready_equality_not_available(self):
        m=s.make_model(('n',1,0,2,3),samples())
        self.assertEqual(s.visible(m,57,60000),'WAITING_NEXT8_HOLDOUT')
        self.assertEqual(s.visible(m,58,60000),'SUPPORTED')

    def test_age_inclusive_then_expired(self):
        m=s.make_model(('n',1,0,2,3),samples())
        self.assertEqual(s.visible(m,10+60000000000,60000),'SUPPORTED')
        self.assertEqual(s.visible(m,11+60000000000,60000),'EXPIRED')

    def test_unknown_cell_and_insufficient_fit(self):
        self.assertEqual(s.visible(None,100,60000),'UNOBSERVED_CELL')
        self.assertEqual(s.visible(s.make_model(('n',1),samples()[:7]),100,60000),'WAITING_FIRST8_FIT')

    def test_strict_D_and_inclusive_zero_T(self):
        a=dict(TMS=Decimal(10),DMS=Decimal(10),ErrorTMS=Decimal(1),ErrorDMS=Decimal(1))
        b=dict(TMS=Decimal(8),DMS=Decimal(7),ErrorTMS=Decimal(1),ErrorDMS=Decimal(1))
        self.assertTrue(s.bounds(a,b)[2]);b['DMS']=Decimal(8);self.assertFalse(s.bounds(a,b)[2])

    def test_client_economics_zero_K_not_zero_requirement(self):
        r=[dict(request_id='a',client_tpot=Decimal(20)),dict(request_id='b',client_tpot=Decimal(10))]
        e=s.economics(r,set(),set());self.assertEqual(e['three_percent_total_target'],Decimal('.9'))
        self.assertIsNone(e['required_average_client_saving_if_only_strict_markers_change'])

    def test_ASCII_breaks_storage_ties_without_assumed_lock_order(self):
        r=[sample('z',1,2),sample('A',1,2)]+[sample('f'+str(i),3+i,10+i) for i in range(6)]
        m=s.make_model(('n',1),r)
        self.assertEqual([r['request_id'] for r in m['fit']][:2],['A','z'])


if __name__=='__main__':unittest.main()
