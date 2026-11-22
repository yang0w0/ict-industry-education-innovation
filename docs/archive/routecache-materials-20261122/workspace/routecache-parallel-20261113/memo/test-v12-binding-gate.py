import copy
import importlib.util
from pathlib import Path
import unittest

path=Path(__file__).resolve().parent/'native-plan-v12-03/execute.py'
spec=importlib.util.spec_from_file_location('v12_prepared_executor',path)
module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)


class V12GateBinding(unittest.TestCase):
    def setUp(self):
        self.b={'source_zip_sha256':'new-source','binary_sha256':'new-gateway','mock_binary_sha256':'new-mock'}
        self.g={'status':'FINAL888_PUBLIC_FUNCTIONAL_PASS','exit_code':0,'all_10_suites_passed':True,'source_zip_sha256':'new-source','binaries':{'gateway.exe':'new-gateway','mock-backend.exe':'new-mock'},'source_all888_post_exact':True,'two_binaries_post_exact':True,'all_resource_handles_terminal':True}

    def test_exact_completed_gate(self):
        self.assertTrue(module.compatible_final_gate(self.g,self.b))

    def test_reject_old_source_or_mock(self):
        for key in ['source','gateway','mock']:
            g=copy.deepcopy(self.g)
            if key=='source':g['source_zip_sha256']='old-source'
            else:g['binaries'][key+'.exe' if key=='gateway' else 'mock-backend.exe']='old-'+key
            self.assertFalse(module.compatible_final_gate(g,self.b))

    def test_reject_incomplete_or_failed_gate(self):
        for key in ['all_10_suites_passed','source_all888_post_exact','two_binaries_post_exact','all_resource_handles_terminal']:
            g=copy.deepcopy(self.g);g[key]=False;self.assertFalse(module.compatible_final_gate(g,self.b))
        g=copy.deepcopy(self.g);g['exit_code']=1;self.assertFalse(module.compatible_final_gate(g,self.b))
        g=copy.deepcopy(self.g);g['status']='FUNCTIONAL_PASS';self.assertFalse(module.compatible_final_gate(g,self.b))
        self.assertFalse(module.compatible_final_gate(None,self.b))


class NativeTicketBinding(unittest.TestCase):
    def setUp(self):
        self.b=module.read(module.PLAN_ROOT/'BINDINGS.json')
        self.plan=module.read(module.PLAN_ROOT/'PLAN.json')
        self.t=module.read(module.PLAN_ROOT/'NATIVE-TICKET-REQUEST.json')
        self.now=1800000000

    def grant(self):
        self.t.update(state='GRANTED',granted_by_thread=self.t['required_signer_thread'],not_before_unix=self.now-10,expires_unix=self.now+100,no_concurrent_heavy_jobs=True)

    def check(self):
        module.validate_ticket(self.t,self.b,self.plan,'v12-pilot4-01','pilot4',self.now)

    def test_pending_request_cannot_authorize(self):
        with self.assertRaises(AssertionError):self.check()

    def test_exact_current_ticket(self):
        self.grant();self.check()

    def test_wrong_identity_binding_or_budget_rejected(self):
        self.grant();valid=copy.deepcopy(self.t)
        for key,value in [('granted_by_thread','group-lead'),('owner_thread','other'),('source_zip_sha256','old'),('binary_sha256','old'),('mock_binary_sha256','old'),('plan_sha256','old'),('full_cfg_sha256',{}),('single_use',False),('no_concurrent_heavy_jobs',False),('arm_limit',8),('concurrency',64),('dispatch_seconds_per_arm',120),('dispatch_seconds_total',480),('scope',['memo-native-v12-confirm8-01'])]:
            with self.subTest(field=key):
                self.t=copy.deepcopy(valid);self.t[key]=value
                with self.assertRaises(AssertionError):self.check()

    def test_missing_expired_future_or_unbounded_window_rejected(self):
        self.grant();valid=copy.deepcopy(self.t)
        for key,value in [('not_before_unix',None),('expires_unix',None),('expires_unix',float('inf')),('expires_unix',self.now-1),('not_before_unix',self.now+1)]:
            with self.subTest(field=key):
                self.t=copy.deepcopy(valid);self.t[key]=value
                with self.assertRaises(AssertionError):self.check()


if __name__=='__main__':unittest.main()
