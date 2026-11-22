"""Pure contract/fault cases; no Go, services, HTTP or native study."""
import copy,json,sys,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
ROOT=Path(__file__).resolve().parent
sys.path.insert(0,str(ROOT/'controller-kernel'))
sys.path.insert(0,str(ROOT/'controller-kernel/support'))
import sync_contract as c
from origin_load import origin_load
from partition_metrics import partition_metrics
from protocol import read,sha,validate_ticket

class SyncContracts(unittest.TestCase):
    def setUp(self):
        self.plan=read(ROOT/'PLAN.json');self.binding=read(ROOT/'BINDINGS.json')

    def test_exact_G0_single_factor(self):
        self.assertEqual(c.validate_comparison(self.plan)['changed_paths'],[c.FACTOR])

    def test_refuse_second_factor_and_wrong_budget(self):
        control=read(self.plan['configs']['CONTROL']['path'])
        experiment=read(self.plan['configs']['EXPERIMENT']['path'])
        base=read(self.plan['engineering_input_base']['path'])
        for key,value in [('query_budget_ms',400),('acquire_timeout_ms',10),('sync_budget_ms',300)]:
            changed=copy.deepcopy(experiment);changed['cache']['l3'][key]=value
            with self.subTest(key=key),patch.object(c,'checked',lambda ref:ref['path']),patch.object(c,'read',side_effect=[control,changed]):
                with self.assertRaises(ValueError):c.validate_comparison(self.plan,base)

    def test_refuse_common_hidden_routing_drift(self):
        a=read(self.plan['configs']['CONTROL']['path']);b=read(self.plan['configs']['EXPERIMENT']['path'])
        for x in (a,b):x['routing']['weights']['queue']=.1
        with patch.object(c,'checked',lambda ref:ref['path']),patch.object(c,'read',side_effect=[a,b]):
            with self.assertRaisesRegex(ValueError,'exact G0'):c.validate_comparison(self.plan,read(self.plan['engineering_input_base']['path']))

    def test_policy_independent_from_diagnostics(self):
        self.assertEqual([c.runtime_arm_binding(self.plan,i) for i in range(4)],
            [('CONTROL','off'),('EXPERIMENT','off'),('EXPERIMENT','off'),('CONTROL','off')])
        for i in (-1,4,True):
            with self.assertRaises(ValueError):c.runtime_arm_binding(self.plan,i)

    def test_actual_cfg_policy_env_and_argv(self):
        fixtures=ROOT/'validation-fixtures';fixtures.mkdir(exist_ok=True)
        with tempfile.TemporaryDirectory(dir=fixtures) as folder:
            owned=Path(folder);cfg=owned/'config.json';gateway=owned/'gateway.exe'
            argv=[str(gateway),'-config',str(cfg),'-semantic-shutdown-drain','8s']
            for policy,value in [('CONTROL',1000),('EXPERIMENT',400)]:
                cfg.write_bytes(Path(self.plan['configs'][policy]['path']).read_bytes())
                env={'MAAS_GATEWAY_ENABLE_L3_DIAGNOSTICS':'1'}
                result=c.bind_runtime_policy(argv,gateway,self.plan,policy,owned,env)
                self.assertEqual(result['effective_sync_budget_ms'],value)
                self.assertEqual(result['full_cfg_sha256'],self.plan['configs'][policy]['sha256'])
                self.assertEqual(env['MAAS_GATEWAY_ENABLE_L3_DIAGNOSTICS'],'0')
            with self.assertRaisesRegex(ValueError,'CLI override'):
                c.bind_runtime_policy(argv+['-routing=round_robin'],gateway,self.plan,'EXPERIMENT',owned,{})
            cfg.write_bytes(Path(self.plan['configs']['CONTROL']['path']).read_bytes())
            with self.assertRaisesRegex(ValueError,'changed full runtime CFG'):
                c.bind_runtime_policy(argv,gateway,self.plan,'EXPERIMENT',owned,{})

    def test_missing_actual_gate_does_not_admit(self):
        self.assertFalse(c.validate_qualification(self.binding,self.plan)['entry_admitted'])

    def test_old_source_cannot_inherit_same_binary(self):
        binding=copy.deepcopy(self.binding);binding['gateway']['sha256']='same-reproducible-binary'
        old={'source_zip_sha256':self.binding['historical_failed_build']['source90001'],
            'binaries':{'gateway.exe':'same-reproducible-binary'}}
        with self.assertRaisesRegex(ValueError,'source mismatch'):c.actual_identity(old,binding)

    def test_public_FAIL_stops_before_candidate_gate(self):
        binding=copy.deepcopy(self.binding);binding['gateway']={'path':'unit-only','sha256':'unit-binary'}
        binding['sync_qualification']={'path':'unit-certificate','sha256':'unit'}
        cert={'state':'QUALIFIED_SYNC400_SCOPE','granted_by_thread':c.SIGNER,
            'source_zip_sha256':binding['source_zip_sha256'],'source_map_sha256':binding['source_map_sha256'],
            'gateway_sha256':'unit-binary','full_cfg_sha256':{k:v['sha256'] for k,v in self.plan['configs'].items()},
            'inputs_sha256':binding['public_inputs']['sha256'],'labels_sha256':binding['public_labels']['sha256'],
            'bank_manifest_sha256':binding['bank_manifest']['sha256'],'factor':self.plan['factor'],
            'actual_public_result':{'path':'unit-public','sha256':'unit'}}
        public={'status':'FAIL','source_zip_sha256':binding['source_zip_sha256'],
            'binaries':{'gateway.exe':'unit-binary'}}
        with patch.object(c,'checked',lambda x:x['path']),patch.object(c,'read',side_effect=[cert,public]):
            with self.assertRaisesRegex(ValueError,'public FAIL'):c.validate_qualification(binding,self.plan)

    def test_old_ticket_not_reused(self):
        request=read(ROOT/'NATIVE-TICKET-REQUEST.json')
        old=dict(request,state='GRANTED',granted_by_thread=c.SIGNER,
            source_zip_sha256=self.binding['historical_failed_build']['source90001'])
        with self.assertRaisesRegex(ValueError,'source_zip_sha256'):validate_ticket(old,request,ROOT,0)

    def test_origin_auxiliary_work_not_primary_error(self):
        rows=[{'gateway_request_id':'hit','success':True},{'gateway_request_id':'miss','success':True}]
        backend={'records':[{'classification':'speculative_discarded','status':'canceled','output_work_units':3,'decode_wall_ms':30},
            {'classification':'visible_origin','status':'completed','output_work_units':128,'decode_wall_ms':1000}]}
        result=origin_load(backend,rows,[{'request_id':'hit','semantic_overlap_do_start_elapsed_ns':1}])
        self.assertEqual(result['primary_HTTP_failures'],0)
        self.assertEqual(result['classification_status_counts']['speculative_discarded/canceled'],1)
        self.assertEqual(result['observed_work']['output_work_units']['sum'],131)
        self.assertIsNone(result['observed_work']['prefill_wall_ms']['sum'])
        self.assertIn('UNKNOWN',result['Do_attempts_total'])

    def test_initial32_sparse_hit_quantiles_and_replay_zero(self):
        def hit(seq,ttft):
            return {'sequence':seq,'success':True,'cache_status':'HIT','cache_layer':'L3','cohort':'REPEAT',
                'answer':'a','gold_answer':'a','correct_l3_hit':True,'wrong_reuse':False,
                'native_ttft_ms':ttft,'l3_ms':ttft-1,'receive_tpot_ms':None,'mock_decode_wall_per_work_unit_ms':None}
        result=partition_metrics([hit(1,10),hit(33,20)])['partitions']
        self.assertEqual(result['INITIAL32']['requests_started'],1)
        self.assertEqual(result['STEADY']['correct_L3_hits'],1)
        self.assertIsNone(result['INITIAL32']['correct_hit_TTFT_ms']['quantiles']['p99']['value_ms'])
        self.assertEqual(result['ALL']['correct_hit_TTFT_ms']['quantiles']['p50']['value_ms'],15)
        self.assertEqual(result['ALL']['receive_full_request_TPOT']['mean_ms'],0)

    def test_reject_false_correctness_and_duplicate_sequence(self):
        row={'sequence':0,'success':True,'cache_status':'HIT','cache_layer':'L3','cohort':'NEW',
            'answer':'a','gold_answer':'a','correct_l3_hit':True,'wrong_reuse':False}
        with self.assertRaisesRegex(ValueError,'correctness flags'):partition_metrics([row])
        with self.assertRaisesRegex(ValueError,'duplicate'):partition_metrics([row,row])

if __name__=='__main__':unittest.main(verbosity=2)
