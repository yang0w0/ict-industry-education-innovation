"""Actual append/recovery logic, isolated temporary ledgers only."""
from pathlib import Path
import copy
import json
import tempfile
import unittest
import probe_finance as f
from record_probe_approval import check_reply

class DiagnosticFinance(unittest.TestCase):
    def setUp(self):
        self.original=f.LEDGER.read_bytes();self.assertEqual(f.digest(self.original),f.BASE_SHA)
        self.temp=tempfile.TemporaryDirectory(prefix='routecache-probe-finance-fixture-');self.addCleanup(self.temp.cleanup)
        self.addCleanup(lambda:self.assertEqual(f.LEDGER.read_bytes(),self.original))
        self.folder=Path(self.temp.name);self.ledger=self.folder/'temporary-ledger.jsonl';self.ledger.write_bytes(self.original)
        (self.folder/'dispatch.global.lock').write_bytes(b'0')
        trusted=f.HERE.parents[3]/'aiperf-mock-c200-60s-20261103-002925-0bb14c/venv/Scripts/python.exe'
        self.plan=dict(schema='routecache-zero-business-probe-plan-v1',nonce=f.NONCE,
            budget=dict(fee_seconds=60,work_seconds=40,observe_seconds=50,account_seconds=60),
            base_ledger=dict(path=str(f.LEDGER),bytes=f.BASE_BYTES,sha256=f.BASE_SHA),output_root=str(f.RUN),trusted_python=f.ref(trusted),
            files={n:f.ref(f.HERE/n) for n in ('probe_parent.py','probe_helper.py','boundary_journal.py','traced_native.py','probe_finance.py','record_probe_approval.py')})
        self.plan_ref=self.save('temporary-plan.json',self.plan)
        self.approval=dict(schema='routecache-zero-business-probe-approval-v1',origin='explicit_user_message',
            is_template=False,test_only=True,user_reply='TEMPORARY_FIXTURE_NOT_AN_ACTUAL_USER_REPLY',nonce=f.NONCE,
            plan_ref=self.plan_ref,decisions=dict(one_RunAs=True,fee_seconds=60,zero_business=True))
        self.auth=self.save('temporary-approval.json',self.approval)
    def save(self,name,value):
        p=self.folder/name;p.write_bytes(f.encoded(value));return f.ref(p)
    def provider(self,**kwargs):
        return f.Finance(self.auth,self.auth['sha256'],self.plan_ref,owner='TEMPORARY_FIXTURE_ONLY',
            ledger=self.ledger,state_root=self.folder/'state',temporary=True,**kwargs)
    def evidence(self):return self.save('temporary-terminal.json',dict(outcome='TIMEOUT',business_calls=0))
    def test_single_charge_no_transfer_and_late_close_cannot_flip_timeout(self):
        provider=self.provider();self.addCleanup(provider.release)
        paid=provider.prepare();self.assertEqual(paid['fee_seconds'],60)
        self.assertEqual(paid['balances'],dict(charged=65432,unreserved=8345,protected=11623,C64_reserved=1000,active_reserved=0))
        closed=provider.complete('TIMEOUT',self.evidence());raw=self.ledger.read_bytes()
        self.assertEqual(closed['outcome'],'TIMEOUT')
        self.assertEqual(provider.complete('PASS',self.evidence())['outcome'],'TIMEOUT');self.assertEqual(self.ledger.read_bytes(),raw)
        other=self.provider();self.addCleanup(other.release)
        with self.assertRaisesRegex(RuntimeError,'already consumed'):other.prepare()
        events=[json.loads(line) for line in raw[f.BASE_BYTES:].splitlines()]
        self.assertEqual([x['event'] for x in events],['GROUP_RESERVED','LOAD_CHARGED_BEFORE_ACTIVATION','GROUP_RESERVATION_CLOSED'])
        self.assertFalse(any('TRANSFER' in row['event'] for row in events));self.assertEqual(raw[:f.BASE_BYTES],self.original)
        self.assertLessEqual(provider.usage(),f.CAP)
    def test_reserve_committed_before_crash_releases_only_uncharged_reserve(self):
        fired=[]
        def fault(point):
            if point=='after_replace' and not fired:fired.append(True);raise OSError('TEMPORARY_CRASH_AFTER_RESERVE')
        provider=self.provider(fault=fault);self.addCleanup(provider.release)
        with self.assertRaisesRegex(OSError,'CRASH_AFTER_RESERVE'):provider.prepare()
        self.assertEqual(provider.state(self.ledger.read_bytes())['active_reserved'],60)
        closer=self.provider();self.addCleanup(closer.release);result=closer.complete('INTERRUPTED',self.evidence())
        self.assertEqual(result['balances'],f.INITIAL)
        self.assertEqual(provider.state(self.ledger.read_bytes())['outcome'],'INTERRUPTED')
    def test_charge_committed_before_crash_is_closed_without_refund(self):
        count=[0]
        def fault(point):
            if point=='after_replace':
                count[0]+=1
                if count[0]==2:raise OSError('TEMPORARY_CRASH_AFTER_CHARGE')
        provider=self.provider(fault=fault);self.addCleanup(provider.release)
        with self.assertRaisesRegex(OSError,'CRASH_AFTER_CHARGE'):provider.prepare()
        closer=self.provider();self.addCleanup(closer.release);closed=closer.complete('INTERRUPTED',self.evidence())
        self.assertEqual(closed['balances']['charged'],65432);self.assertEqual(closed['balances']['unreserved'],8345)
        self.assertEqual(closed['balances']['active_reserved'],0)
    def test_partial_shadow_retained_and_cannot_restart_or_charge(self):
        def fault(point):
            if point=='partial_shadow':raise OSError('TEMPORARY_PARTIAL_SHADOW')
        provider=self.provider(fault=fault);self.addCleanup(provider.release)
        with self.assertRaisesRegex(OSError,'PARTIAL_SHADOW'):provider.prepare()
        shadows=list(self.folder.glob('temporary-ledger.jsonl.probe-*.next'));self.assertEqual(len(shadows),1)
        partial=shadows[0].read_bytes();self.assertEqual(self.ledger.read_bytes(),self.original)
        closer=self.provider();self.addCleanup(closer.release)
        with self.assertRaisesRegex(RuntimeError,'already consumed'):closer.prepare()
        self.assertEqual(closer.complete('INTERRUPTED',self.evidence())['status'],'NO_RESERVATION_NO_CHARGE')
        self.assertEqual(shadows[0].read_bytes(),partial);self.assertEqual(self.ledger.read_bytes(),self.original)
    def test_live_test_grant_wrong_nonce_and_unapproved_scope_refuse(self):
        with self.assertRaises(RuntimeError):
            f.validate_approval(self.auth,self.auth['sha256'],self.plan_ref,temporary=False)
        for field,value in [('nonce','0'*32),('is_template',True),('decisions',dict(one_RunAs=False,fee_seconds=60,zero_business=True))]:
            with self.subTest(field=field):
                approval=copy.deepcopy(self.approval);approval[field]=value;bad=self.save('bad-'+field+'.json',approval)
                with self.assertRaises(RuntimeError):f.validate_approval(bad,bad['sha256'],self.plan_ref,temporary=True)
        with self.assertRaises(RuntimeError):f.validate_approval(self.auth,'0'*64,self.plan_ref,temporary=True)
    def test_actual_reply_binding_is_not_a_template_or_another_plan(self):
        reply=dict(source='actual_user_message',answer='批准本项',nonce=f.NONCE,plan_sha256='a'*64)
        self.assertEqual(check_reply(json.dumps(reply).encode(),'a'*64),reply)
        for key,value in [('source','TEMPLATE'),('answer','不批准本项'),('nonce','0'*32),('plan_sha256','b'*64)]:
            bad=dict(reply);bad[key]=value
            with self.assertRaises(RuntimeError):check_reply(json.dumps(bad).encode(),'a'*64)

if __name__=='__main__':unittest.main(verbosity=2)
