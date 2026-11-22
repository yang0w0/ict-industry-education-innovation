"""Only new prospective three-target eligibility gate; no HTTP or native services."""
import copy,json,unittest
import replica_stack_v1 as s
class RegistryGate(unittest.TestCase):
    def setUp(self):
        self.model='DeepSeek33BV3';self.ports={'mock':1001,'mock-2':1002,'mock-3':1003};self.config={'routing':{'max_concurrency_per_instance':1024},'models':[{'name':self.model,'max_context':32768,'endpoints':[{'id':node,'url':f'http://127.0.0.1:{self.ports[key]}'} for key,node in s.NODES]}]}
        self.views={'enabled':True,'instances':[{'id':node,'model':self.model,'healthy':True,'breaker':'closed','max_context':32768,'signals':{'inflight':0},'reserved':0} for _,node in s.NODES]+[{'id':'other-'+node,'model':'heldout-model','healthy':True,'breaker':'closed','max_context':32768,'signals':{'inflight':0},'reserved':0} for _,node in s.NODES]}
        self.explain={'model':self.model,'healthy':3,'candidates':[{'instance':node} for _,node in s.NODES]}
    def test_exact_target_alias_three_registered_config_authorities_no_available_fabrication(self):
        r=s.registry_population(self.views,self.explain,self.config,self.ports,self.model);self.assertTrue(r['passed']);self.assertEqual(len(r['target_instance_ids']),3);self.assertEqual(len(set(r['config_id_to_actual_URL'].values())),3);self.assertIsNone(r['public_API_available_field'])
    def test_missing_duplicate_unhealthy_unknown_wrong_alias_and_pool_fail_closed(self):
        for field,value in [('healthy',False),('healthy',None),('breaker','open'),('breaker',None),('max_context',None),('model','heldout-model'),('id','mock-a'),('signals',{'inflight':None}),('reserved',1024)]:
            v=copy.deepcopy(self.views);v['instances'][1][field]=value
            with self.subTest(field=field,value=value),self.assertRaises(ValueError):s.registry_population(v,self.explain,self.config,self.ports,self.model)
        e=copy.deepcopy(self.explain);e['candidates'].pop()
        with self.assertRaises(ValueError):s.registry_population(self.views,e,self.config,self.ports,self.model)
        cfg=copy.deepcopy(self.config);cfg['models'][0]['endpoints'][1]['url']=cfg['models'][0]['endpoints'][0]['url']
        with self.assertRaises(ValueError):s.registry_population(self.views,self.explain,cfg,self.ports,self.model)
if __name__=='__main__':unittest.main()
