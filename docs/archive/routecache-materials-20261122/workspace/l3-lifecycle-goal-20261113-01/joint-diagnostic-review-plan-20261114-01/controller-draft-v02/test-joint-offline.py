"""Joint draft boundary tests only; no actual joint source or binary execution."""
from pathlib import Path
import copy,json,sys,tempfile,unittest
from types import SimpleNamespace
from unittest.mock import patch
ROOT=Path(__file__).resolve().parent
sys.path.insert(0,str(ROOT/'controller-kernel'))
from protocol import sha,read
from joint_contract import verify_package,validate_engineering_lineage
from diagnostic_metrics import diagnostic_summary
from performance_contract import bind_runtime_gateway

class JointDraftContract(unittest.TestCase):
    def setUp(self):
        base=ROOT/'offline-test-temp';base.mkdir(exist_ok=True)
        self.temp=tempfile.TemporaryDirectory(dir=base);self.root=Path(self.temp.name).resolve()
        assert self.root.is_relative_to(base.resolve());self.addCleanup(self.temp.cleanup)
        self.binding=copy.deepcopy(read(ROOT/'BINDINGS.json'))
        self.binding['metadata_external_files']={}
        self.plan=copy.deepcopy(read(ROOT/'PLAN.json'))
        self.save('FILES-SHA256.json',{});self.save('BINDINGS.json',self.binding);self.save('PLAN.json',self.plan)
    def save(self,name,value):(self.root/name).write_text(json.dumps(value)+'\n',encoding='utf-8')

    def test_893_history_cannot_admit_pending_joint(self):
        with patch('joint_contract.component_qualified') as component:
            _,_,gate=verify_package(self.root)
            component.assert_called_once()
        self.assertFalse(gate['entry_admitted']);self.assertEqual(gate['joint_dynamic'],'NOT_RUN_UNBOUND')

    def test_old893_binary_cannot_be_relabelled_joint(self):
        ancestor=read(Path(self.binding['component_qualification']['path']))
        self.binding.update(joint_source_state='FROZEN_FINAL',source_zip_sha256=ancestor['source']['sha256'],gateway=ancestor['gateway'])
        self.save('BINDINGS.json',self.binding)
        with patch('joint_contract.component_qualified'),self.assertRaisesRegex(ValueError,'cannot substitute'):
            verify_package(self.root)

    def test_cached_header_with_incomplete_body_is_not_successful_delivery(self):
        log=self.root/'gateway.log';log.write_text('synthetic only\n',encoding='utf-8')
        result=diagnostic_summary([{'gateway_request_id':'r','success':False,'cache_status':'HIT','cache_layer':'L3'}],
            [{'request_id':'r'}],'off',log)
        self.assertEqual(result['counts']['cached_header_incomplete_delivery'],1)
        self.assertEqual(result['counts']['final_adopted_l3'],0)
        self.assertEqual(result['business_requests_successful'],0)

    def test_R0_lineage_preserves_six_weights_guard_and_eight_endpoints(self):
        result=validate_engineering_lineage(self.binding,self.plan)
        self.assertEqual((result['queue'],result['weight_fields'],result['endpoints']),(.15,6,8))

    def test_public_DEFAULT_cannot_be_relabelled_R0_engineering(self):
        default=ROOT.parent/'cfg-origin-review-01/DEFAULT-CFG.json'
        for name in ('OFF','ON'):
            target=self.root/(name+'.json');target.write_bytes(default.read_bytes())
            self.plan['configs'][name]={'path':str(target),'sha256':sha(target)}
        with self.assertRaisesRegex(ValueError,'R0 fullCFG'):
            validate_engineering_lineage(self.binding,self.plan)

    def test_actual_gateway_argv_has_no_hidden_routing_or_stop_override(self):
        p=self.root/'config.json';p.write_bytes(Path(self.plan['configs']['OFF']['path']).read_bytes())
        gateway=self.root/'gateway.exe';env={};argv=[str(gateway),'-config',str(p),'-semantic-shutdown-drain','8s']
        result=bind_runtime_gateway(argv,gateway,self.plan['configs']['OFF'],self.root,env,'off')
        self.assertEqual(result['actual_argv'],argv)
        self.assertEqual(env['MAAS_GATEWAY_ENABLE_L3_DIAGNOSTICS'],'0')
        with self.assertRaisesRegex(ValueError,'CLI override'):
            bind_runtime_gateway(argv+['-routing=round_robin'],gateway,self.plan['configs']['OFF'],self.root,{},'on')
        with self.assertRaisesRegex(ValueError,'CLI override'):
            bind_runtime_gateway(argv[:-1]+['120s'],gateway,self.plan['configs']['OFF'],self.root,{},'on')

    def test_known_probe_subset_counts_non200_without_business_request(self):
        from study_driver import Sampler
        sampler=Sampler(self.root,[],None,SimpleNamespace(h=SimpleNamespace(BASE='http://127.0.0.1:28090',KEY='public-fixture')),[])
        sampler.stop=unittest.mock.Mock();sampler.stop.wait.return_value=True
        with patch('psutil.process_iter',return_value=[]),patch('httpx.Client') as client:
            client.return_value.__enter__.return_value.get.return_value.status_code=503
            sampler.work()
        self.assertIsNone(sampler.error)
        self.assertEqual(sampler.probes,{'attempted':1,'HTTP200':0,'HTTP_non200':1,'HTTP_exceptions':0})

if __name__=='__main__':unittest.main()
