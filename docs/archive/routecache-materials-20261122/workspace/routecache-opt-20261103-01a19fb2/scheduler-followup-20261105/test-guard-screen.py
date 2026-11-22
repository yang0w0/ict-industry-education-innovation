"""Narrow tests of the single registered guard, with synthetic facts only."""
import importlib.util
from pathlib import Path
import unittest

SPEC=importlib.util.spec_from_file_location('guard_screen',Path(__file__).with_name('guard-screen.py'))
g=importlib.util.module_from_spec(SPEC);SPEC.loader.exec_module(g)
P={'width':4,'fit_min':8,'cal_min':8,'prompt_bounds':[128,512,2048,8192],
   'output_bounds':[128,256,1024],'max_age_ns':60*g.NS,'ratio':22.2,
   'support_gate':.8,'change_gate':1}


def row(name,at,completed,node='a',t=100,d=20):
    return {'request_id':name,'decision_ns':int(at*g.NS),'decision_start_ns':int((at-.001)*g.NS),
            'completion_ns':int(completed*g.NS),'base_chosen':node,'base_reconstructed':True,
            'prompt_tokens':32,'expected_output':96,
            'candidates':[{'id':'a','effective_inflight':3,'active_decode':1,'valid':True},
                          {'id':'b','effective_inflight':3,'active_decode':3,'valid':True}],
            'observation':{'t_ms':t,'d_ms':d,'t_valid':True,'d_valid':True,
                           'unit':g.UNIT,'source':'measured_completed_diagnostic'}}


def training():
    out=[]
    for node,t,d in [('a',100,20),('b',150,10)]:
        for i in range(8):
            out.append(row(f'fit-{node}-{i}',i/20,1+i/20,node,t,d))
            out.append(row(f'cal-{node}-{i}',10+i/20,11+i/20,node,t,d))
    return out


def supported_model():
    model,_=g.fit_model(training(),0,P);g.calibrate(training(),0,model,P);return model


class GuardTests(unittest.TestCase):
    def test_total_projected_occupancy_and_length_boundaries(self):
        r=row('x',21,22);n=r['candidates'][0]
        self.assertEqual(g.cell(r,n,P),('a',0,0,0))
        n['effective_inflight']=4
        self.assertEqual(g.cell(r,n,P),('a',0,0,1))
        n['active_decode']=999
        self.assertEqual(g.cell(r,n,P),('a',0,0,1))
        r['prompt_tokens']=128;r['expected_output']=128
        self.assertEqual(g.cell(r,n,P),('a',1,1,1))

    def test_fit_and_calibration_do_not_use_future_or_cut_crossings(self):
        rows=training()+[row('late-fit',9,11,t=1e6,d=1e6),row('late-cal',19,21,t=1e6,d=1e6),row('future',25,26,t=1e6,d=1e6)]
        model,_=g.fit_model(rows,0,P);g.calibrate(rows,0,model,P)
        a=model[('a',0,0,0)]
        self.assertEqual(a['fit_n'],8);self.assertEqual(a['cal_n'],8)
        self.assertEqual((a['T'],a['D'],a['E_T'],a['E_D']),(100,20,0,0))
        self.assertNotIn('late-fit',a['cal_request_ids'])

    def test_nearest_rank_95_and_self_node_errors(self):
        self.assertEqual(g.nearest_rank(list(range(1,21))),19)
        rows=training()
        for r in rows:
            if r['request_id'].startswith('cal-a'):
                r['observation']['d_ms']+=3
        model,_=g.fit_model(rows,0,P);g.calibrate(rows,0,model,P)
        self.assertEqual(model[('a',0,0,0)]['E_D'],3)
        self.assertEqual(model[('b',0,0,0)]['E_D'],0)

    def test_strict_error_test_and_closed_tradeoff_boundary(self):
        model=supported_model();a=model[('a',0,0,0)];b=model[('b',0,0,0)]
        a['E_D']=5;b['E_D']=5
        d=g.guard(row('x',21,22),model,P)
        self.assertFalse(d['changed']);self.assertEqual(d['reason'],'decode_difference_within_calibrated_error')
        a['E_D']=2;b['E_D']=1;a['E_T']=5;b['E_T']=5;b['T']=245.4
        d=g.guard(row('x',21,22),model,P)
        self.assertTrue(d['changed']);self.assertEqual(d['upper_first_body_loss'],155.4)
        b['T']=245.400001
        self.assertFalse(g.guard(row('x',21,22),model,P)['changed'])

    def test_missing_error_or_support_preserves_actual_choice(self):
        model=supported_model();r=row('x',21,22)
        model[('b',0,0,0)]['cal_n']=7
        d=g.guard(r,model,P)
        self.assertEqual(d['chosen'],'a');self.assertFalse(d['fully_supported'])
        r['base_chosen']='b';r['base_reconstructed']=False
        self.assertEqual(g.guard(r,model,P)['chosen'],'b')

    def test_original_choice_is_not_score_argmin_and_only_one_redirect(self):
        model=supported_model();r=row('x',21,22)
        d=g.guard(r,model,P);self.assertTrue(d['changed']);self.assertEqual(d['chosen'],'b')
        r['base_chosen']='b'
        d=g.guard(r,model,P);self.assertFalse(d['changed']);self.assertEqual(d['chosen'],'b')

    def test_expired_or_mixed_units_do_not_supply_support(self):
        model=supported_model()
        self.assertFalse(g.guard(row('x',62,63),model,P)['fully_supported'])
        r=row('bad',1,2);r['observation']['unit']='ms/model_token'
        self.assertFalse(g.observation_valid(r))

    def test_complete_denominator_and_no_feedback(self):
        rows=training()+[row('eligible',21,22),row('unknown',21.1,22.1)]
        rows[-1]['candidates'][1]['effective_inflight']=100
        result,ds,_=g.screen_arm(2,rows,0,P)
        self.assertEqual(result['evaluation_requests_including_unknown'],2)
        self.assertEqual(result['fully_supported'],1)
        self.assertEqual(result['redirects'],1)
        self.assertFalse(result['admission_signal_gate_pass'])
        self.assertEqual(ds[1]['chosen'],'a')
        self.assertEqual(rows[-2]['base_chosen'],'a')

    def test_order_ambiguity_and_window_denominators(self):
        ds=[{'request_id':str(i),'decision_ns':g.NS,'decision_start_ns':g.NS-1,
             'chosen':node,'decision_uncertainty_ns':1000} for i,node in enumerate(['a','b','a'])]
        c=g.concentration(ds,'chosen',0)
        self.assertEqual(c['requests'],3);self.assertEqual(c['same_clock_adjacent_pairs'],2)
        self.assertEqual(len(c['ambiguous_adjacent_pairs']),2)
        self.assertEqual([w['requests'] for w in c['windows']],[3,3])

    def test_missing_validity_and_uncertain_cut_remain_unknown(self):
        r=row('x',21,22);del r['candidates'][0]['valid']
        self.assertIsNone(g.cell(r,r['candidates'][0],P))
        r=row('edge',20,21);r['decision_uncertainty_ns']=1000
        result,ds,_=g.screen_arm(2,training()+[r],0,P)
        self.assertEqual(result['boundary_or_clock_unknown'],1)
        self.assertEqual(result['evaluation_requests_including_unknown'],1)
        self.assertEqual(ds[0]['reason'],'evaluation_boundary_or_clock_UNKNOWN')


if __name__=='__main__':unittest.main(verbosity=2)
