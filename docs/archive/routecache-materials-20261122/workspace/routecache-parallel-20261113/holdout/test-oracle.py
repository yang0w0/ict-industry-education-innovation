"""Independent arithmetic checks of sealed GT, including every branch and unit mutation."""
import unittest
from runner import dataset

def independent_value(formula, f):
    if formula=='cm*10':return f['cm']*10
    if formula=='length*width':return f['length']*f['width']
    if formula=='2*(length+width)':return 2*f['length']+2*f['width']
    if formula=='red_ml*blue_per_red':return f['red_ml']*f['blue_per_red']
    if formula=='max(0,target-stock)':return max(f['target']-f['stock'],0)
    if formula=='base_yuan+max(0,weight_kg-included_kg)*extra_yuan_per_kg':
        return f['base_yuan'] if f['weight_kg']<=f['included_kg'] else f['base_yuan']+(f['weight_kg']-f['included_kg'])*f['extra_yuan_per_kg']
    if formula=='low<=reading<=high':return not(f['reading']<f['low'] or f['reading']>f['high'])
    if formula=='not disabled and available_quota>=minimum_quota':return not f['disabled'] and not f['available_quota']<f['minimum_quota']
    if formula=='requested in allowed':return any(f['requested']==v for v in f['allowed'])
    if formula=='(cm*10)^3':return f['cm']**3*1000
    if formula=='length^2+width^2':return f['length']**2+f['width']**2
    if formula=='2*length+width':return f['length']+f['length']+f['width']
    if formula=='red_ml+blue_red_difference_ml':return f['red_ml']+f['blue_per_red']
    if formula=='stock+received':return f['stock']+f['target']
    if formula=='weight*base_rate+max(0,weight-included)*extra_rate':
        return f['weight_kg']*f['base_yuan']+max(f['weight_kg']-f['included_kg'],0)*f['extra_yuan_per_kg']
    if formula=='low<reading<high':return not(f['reading']<=f['low'] or f['reading']>=f['high'])
    if formula=='not disabled and available_quota<minimum_quota':return not f['disabled'] and f['available_quota']<f['minimum_quota']
    if formula=='requested in (set(allowed)-{max(allowed)})':return f['requested'] in set(f['allowed']) and f['requested']!=max(f['allowed'])
    if formula=='divmod(start_minute+duration_minute,1440)':return f['start_minute']+f['duration_minute']
    if formula=='divmod(start_minute-duration_minute,1440)':return f['start_minute']-f['duration_minute']
    raise ValueError('unrecognized closed oracle formula '+formula)

class OracleTests(unittest.TestCase):
    def test_all_sealed_gt_with_independent_formulas(self):
        inputs,seeds,gold,mapping=dataset()
        checked=0
        for rid,g in gold.items():
            calc=g['oracle'];f=mapping[rid]['rule_inputs']
            if 'formula' not in calc:
                self.assertEqual(g['answer'],'已取消');continue
            value=independent_value(calc['formula'],f)
            if 'absolute_minute' in calc:
                self.assertEqual(calc['absolute_minute'],value)
                self.assertEqual(calc['day']*1440+calc['minute_of_day'],value)
                self.assertTrue(0<=calc['minute_of_day']<1440)
            else:
                self.assertIs(type(value),type(calc['value']))
                self.assertEqual(value,calc['value'],rid)
            checked+=1
        self.assertEqual(checked,576)
    def test_changed_rule_and_scope_have_distinct_canonical_identity(self):
        inputs,seeds,gold,mapping=dataset()
        seed_by_component={r['component']:r for r in seeds}
        for r in inputs:
            old=mapping[seed_by_component[r['component']]['id']]
            new=mapping[r['id']]
            self.assertNotEqual(old['request_identity'],new['request_identity']) if r['category'] not in ('exact_control','scope_change') else None
            if r['category'] in ('unit_target_swap','negation','scope_change','unit_scale_swap','role_numeric_swap','context_change'):
                self.assertNotEqual(old['canonical_task'],new['canonical_task'],r['id'])
    def test_unit_scale_probe_denominators(self):
        inputs,*_=dataset()
        probes=[r for r in inputs if r['category']=='unit_scale_swap']
        self.assertEqual(len(probes),36)
        self.assertEqual(len({r['family'] for r in probes}),6)
    def test_fresh_bodies_do_not_wrap_inherited_templates(self):
        from generate import oracle
        from private_templates import body,negative_body
        from common import ROOT,read
        import re
        o=oracle();inputs,seeds,gold,mapping=dataset()
        normalize=lambda s:re.sub(r'\d+(?:\.\d+)?','#',re.sub(r'\s+','',s))
        checked=set()
        for seed in seeds:
            fam=seed['family']
            if fam in checked:continue
            checked.add(fam);f=mapping[seed['id']]['rule_inputs']
            for style in [0,1,2]:
                new=normalize(body(fam,f,style))
                for old_style in [0,1]:self.assertNotIn(normalize(o.body(fam,f,old_style)),new)
            old_negative,*_=o.negative(fam,f)
            self.assertNotIn(normalize(old_negative),normalize(negative_body(fam,f)))
        self.assertEqual(len(checked),10)

if __name__=='__main__':unittest.main()
