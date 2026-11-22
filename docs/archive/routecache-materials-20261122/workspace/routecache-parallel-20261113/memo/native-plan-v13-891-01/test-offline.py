"""Pure offline admission, negative cleanup and metric controls. No native starts."""
import argparse,copy,importlib.util,json,pathlib,sys,unittest
from unittest.mock import patch

R=pathlib.Path(__file__).resolve().parent
spec=importlib.util.spec_from_file_location('memo891_controller',R/'controller.py')
c=importlib.util.module_from_spec(spec);spec.loader.exec_module(c)

class Admission(unittest.TestCase):
    def setUp(self):
        self.b=c.read(R/'BINDINGS.json');self.plan=c.read(R/'PLAN.json');req=c.read(R/'NATIVE-TICKET-REQUEST.json')
        self.now=1800000000;self.m=c.sha(R/'FILES-SHA256.json')
        self.g={k:req[k] for k in ('root','owner_thread','single_use','source_zip_sha256','binary_sha256','mock_binary_sha256','controller_sha256','plan_sha256','external_manifest_sha256','full_cfg_sha256','limits')}
        self.g.update(state='GRANTED',granted_by_thread=c.COORD,nonce='f'*32,scope=req['phases']['pilot2']['scope'],run_id=req['phases']['pilot2']['run_id'],phase='pilot2',order=req['phases']['pilot2']['order'],no_concurrent_heavy_jobs=True,request_sha256=c.sha(R/'NATIVE-TICKET-REQUEST.json'),package_manifest_sha256=self.m,not_before_unix=self.now-1,expires_unix=self.now+1500)
    def check(self):return c.validate_ticket(self.g,self.b,self.plan,'pilot2',self.m,self.now)
    def test_current_complete_ticket(self):self.check()
    def test_draft_wrong_owner_signer_scope_and_frozen_chain_rejected(self):
        original=copy.deepcopy(self.g)
        for k,v in [('state','REQUESTED_NOT_AUTHORIZED'),('granted_by_thread','group-lead'),('owner_thread','other'),('scope','memo-native891-gref2-01'),('phase','gref2'),('run_id','old-pilot'),('nonce','bad'),('controller_sha256','old'),('request_sha256','old'),('external_manifest_sha256','old'),('package_manifest_sha256','old'),('source_zip_sha256','old888'),('binary_sha256','old888'),('mock_binary_sha256','old'),('full_cfg_sha256',{}),('plan_sha256','old'),('order',['memo-only','guard-only']),('limits',{}),('single_use',False),('no_concurrent_heavy_jobs',False)]:
            with self.subTest(key=k):
                self.g=copy.deepcopy(original);self.g[k]=v
                with self.assertRaises(ValueError):self.check()
    def test_missing_infinite_future_or_insufficient_total_window_rejected(self):
        original=copy.deepcopy(self.g)
        for k,v in [('expires_unix',None),('expires_unix',float('inf')),('expires_unix',self.now+1499),('expires_unix',self.now-1),('not_before_unix',self.now+1)]:
            with self.subTest(key=k):
                self.g=copy.deepcopy(original);self.g[k]=v
                with self.assertRaises(ValueError):self.check()
    def test_actual891_receipts_accept_top_level_despite_old_prep_fields(self):
        values=c.gate_check(self.b)
        self.assertEqual(values['public_result']['source']['build'],'NOT_RUN')
        self.assertIsNone(values['public_result']['source']['gateway_sha256'])
        self.assertEqual(values['public_result']['binaries']['gateway.exe'],self.b['binary_sha256'])
    def test_old_binary_cannot_inherit_new_gate(self):
        self.b['binary_sha256']='old888'
        with self.assertRaises(ValueError):c.gate_check(self.b)
    def test_failed_race_or_missing_actual_return_blocks(self):
        original=c.read
        for which,field,value in [('race_result','qualified',False),('public_result','functional_gate_passed',False),('public_return','original_actor_exited',False),('race_return','job_active_processes',1)]:
            with self.subTest(which=which):
                target=self.b[which]['path']
                def fake(p):
                    d=original(p)
                    if str(p)==target:d[field]=value
                    return d
                with patch.object(c,'read',fake),self.assertRaises(ValueError):c.gate_check(self.b)
    def test_default_action_has_no_spawn_or_network_probe(self):
        with patch.object(sys,'argv',['controller.py']),patch.object(c,'verify',return_value=(self.b,self.plan)),patch.object(c,'disk_check',return_value={'offline':True}),patch.object(c.subprocess,'Popen',side_effect=AssertionError('spawn')),patch.object(c.socket,'socket',side_effect=AssertionError('network')):
            self.assertEqual(c.main(),0)
    def test_real_unsigned_request_cannot_reach_process_or_port_admission(self):
        a=argparse.Namespace(ticket=R/'NATIVE-TICKET-REQUEST.json',ticket_sha256=c.sha(R/'NATIVE-TICKET-REQUEST.json'),package_sha256=self.m,phase='pilot2')
        with patch.object(c.subprocess,'Popen',side_effect=AssertionError('spawn')),patch.object(c.socket,'socket',side_effect=AssertionError('network')),self.assertRaises(ValueError):c.execute(a)
    def test_runtime_disk_rejects_below_actual_free_requirement(self):
        class Disk:free=0
        with patch.object(c.shutil,'disk_usage',return_value=Disk()),self.assertRaises(ValueError):c.disk_check(self.plan,True)
    def test_pairs_only_change_memo_switch(self):
        def diff(a,b,p=''):
            if isinstance(a,dict) and isinstance(b,dict):return [v for k in a.keys()|b.keys() for v in diff(a.get(k),b.get(k),p+'/'+k)]
            return [] if a==b else [p]
        for off,on in [('guard-only','memo-only'),('Gref','Gref-memo')]:
            self.assertEqual(diff(c.read(R/'controls'/f'{off}.json'),c.read(R/'controls'/f'{on}.json')),['/cache/l3/query_memo/enabled'])

class TerminalEvidence(unittest.TestCase):
    def test_live_actor_job_member_or_bound_port_cannot_release(self):
        for exited,active,ports in [(False,0,True),(True,1,True),(True,0,False)]:
            self.assertEqual(c.terminal_verdict(exited,active,ports,False,0,'PASS'),('BLOCKED_CLEANUP','FAIL'))
    def test_forced_or_failed_run_can_return_after_cleanup_but_cannot_pass(self):
        for forced,code,status in [(True,0,'PASS'),(False,1,'PASS'),(False,0,'MISSING')]:
            self.assertEqual(c.terminal_verdict(True,0,True,forced,code,status),('RELEASED','FAIL'))
    def test_success_needs_all_terminal_evidence(self):
        self.assertEqual(c.terminal_verdict(True,0,True,False,0,'PASS'),('RELEASED','PASS'))

if __name__=='__main__':unittest.main()
