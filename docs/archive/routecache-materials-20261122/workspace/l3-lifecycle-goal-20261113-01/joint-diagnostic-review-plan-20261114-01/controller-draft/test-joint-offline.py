"""Joint draft boundary tests only; no actual joint source or binary execution."""
from pathlib import Path
import copy,json,sys,tempfile,unittest
from unittest.mock import patch
ROOT=Path(__file__).resolve().parent
sys.path.insert(0,str(ROOT/'controller-kernel'))
from protocol import sha,read
from joint_contract import verify_package
from diagnostic_metrics import diagnostic_summary

class JointDraftContract(unittest.TestCase):
    def setUp(self):
        base=ROOT/'offline-test-temp';base.mkdir(exist_ok=True)
        self.temp=tempfile.TemporaryDirectory(dir=base);self.root=Path(self.temp.name).resolve()
        assert self.root.is_relative_to(base.resolve());self.addCleanup(self.temp.cleanup)
        self.binding=copy.deepcopy(read(ROOT/'BINDINGS.json'))
        self.binding['metadata_external_files']={}
        self.save('FILES-SHA256.json',{});self.save('BINDINGS.json',self.binding);self.save('PLAN.json',{})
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

if __name__=='__main__':unittest.main()
