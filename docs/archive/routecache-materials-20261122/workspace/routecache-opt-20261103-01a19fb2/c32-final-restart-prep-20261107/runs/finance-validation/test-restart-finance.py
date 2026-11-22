"""Only temporary ledgers; no real grant, process, volume or service activation."""
from pathlib import Path
import copy
import hashlib
import json
import sys
import tempfile
import unittest
from unittest import mock
import io
from contextlib import redirect_stdout

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'executor'))
import financial_provider as fp
import restart_authorization as ra


class RestartFinanceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.canonical_before=fp.CANONICAL_LEDGER.read_bytes()
        cls.base=cls.canonical_before[:ra.BASE_BYTES]
        assert hashlib.sha256(cls.base).hexdigest()==ra.BASE_SHA
        cls.old_seal=fp.read(ra.OLD/'runs/recovery-20261107/package-seal.json')
        cls.files={}
        for relative in set(cls.old_seal['files'])|ra.ADDED:
            path=ROOT/relative
            cls.files[relative]=dict(bytes=path.stat().st_size,sha256=fp.sha(path))

    @classmethod
    def tearDownClass(cls):
        assert fp.CANONICAL_LEDGER.read_bytes()==cls.canonical_before,'Test wrote canonical ledger'

    def setUp(self):
        self.temp=tempfile.TemporaryDirectory(prefix='routecache-restart-only-temporary-ledger-')
        self.addCleanup(self.temp.cleanup)
        self.root=Path(self.temp.name)
        seal=dict(schema='final_acceptance_preparation_package_seal_v1',status='PREPARED_NOT_ADMITTED',
            files=self.files,identity=fp.read(ROOT/'INPUT-IDENTITY.json'))
        self.seal=self.save('fixture-package-seal.json',seal)
        inherited=fp.reference(ra.OLD/'runs/approved-r2/actual-user-decision-record.json')
        self.grant=dict(schema='routecache-explicit-financial-authorization-v1',origin='explicit_user_message',
            is_template=False,test_only=True,user_reply='TEMPORARY_FIXTURE_ONLY: no live approval recorded',
            session_nonce=ra.NONCE,package_sha256=self.seal['sha256'],package_seal_ref=self.seal,
            initial_ledger_sha256=ra.BASE_SHA,budget_plan_sha256=fp.sha(ROOT/'plans/budget.json'),
            provider_sha256=fp.sha(fp.__file__),volume_plan_sha256=fp.sha(ROOT/'volume/volume-plan.json'),
            quota_proposal_sha256=fp.sha(ROOT/'revision-20261107-finance-quota/QUOTA-PROPOSAL.md'),
            inherited_authorization=inherited,inherited_decisions=fp.read(inherited['path'])['decisions'],
            old_group_closure=fp.reference(ra.OLD/'runs/recovery-20261107/FAILED-GROUP-CLOSURE.json'),
            decisions=dict(protected_transfer_seconds=230,one_new_provision_attempt=True),
            initial_balances=fp.INITIAL,phase_fees=fp.FEES)
        self.auth=self.save('temporary-not-live-authorization.json',self.grant)
        self.ledger=self.root/'temporary-ledger.jsonl';self.ledger.write_bytes(self.base)
        self.owner=dict(pid=2147483647,creation_filetime_100ns=18446744073709551615,sid='S-1-5-21-9999999999-9999999999-9999999999-9999999999')
        self.provider=self.make_provider()
        self.addCleanup(self.provider.release_dispatch)

    def save(self,name,value):
        path=self.root/name;path.write_bytes(fp.encoded(value));return fp.reference(path)

    def make_provider(self,**kwargs):
        return fp.FinancialProvider(ledger=self.ledger,base_bytes=self.base,authorization=self.auth,
            approved_user_decision_sha256=self.auth['sha256'],seal_sha=self.seal['sha256'],
            budget_ref=fp.reference(ROOT/'plans/budget.json'),state_root=self.root/'state',scope_root=self.root,
            receipt_root=self.root/'receipts',owner=kwargs.pop('owner',self.owner),**kwargs)

    def proof_dir(self,phase):
        return self.provider.state_root/'provision-receipts' if phase=='provision' else self.provider.receipt_root/phase/'report/host-resource'

    def test_exact_restart_transfers_only230_and_rejects_repeated_activation_owner(self):
        first=self.provider.ensure_stage('provision',self.proof_dir('provision'))
        charged=self.ledger.read_bytes()
        self.assertEqual(first,self.provider.ensure_stage('provision',self.proof_dir('provision')))
        self.assertEqual(self.ledger.read_bytes(),charged)
        event=[json.loads(line) for line in charged[len(self.base):].splitlines()]
        self.assertEqual([e['event'] for e in event],['PROTECTED_BUDGET_TRANSFER','GROUP_RESERVED','LOAD_CHARGED_BEFORE_ACTIVATION'])
        self.assertEqual(event[0]['transfer_seconds'],230)
        self.assertEqual(event[0]['protected_after'],11623)
        changed=dict(self.owner,pid=123)
        other=self.make_provider(owner=changed)
        self.addCleanup(other.release_dispatch)
        self.provider.release_dispatch()
        with self.assertRaisesRegex(RuntimeError,'owner changed'):
            other.ensure_stage('provision',self.proof_dir('provision'))
        self.assertEqual(self.ledger.read_bytes(),charged)
        other.close_session('fixture interrupted; never activate')
        state=other._state(self.ledger.read_bytes())
        self.assertEqual(state['charged'],65372)
        self.assertEqual(state['active_reserved'],0)
        with self.assertRaisesRegex(RuntimeError,'terminal'):
            other.ensure_stage('provision',self.proof_dir('provision'))

    def test_crash_after_committed_charge_closes_without_refund_or_next_phase(self):
        count=[0]
        def crash(point):
            if point=='after_replace':
                count[0]+=1
                if count[0]==3:raise RuntimeError('FIXTURE crash after charge')
        self.provider.fault=crash
        with self.assertRaisesRegex(RuntimeError,'FIXTURE crash'):
            self.provider.ensure_stage('provision',self.proof_dir('provision'))
        self.provider.release_dispatch()
        recovered=self.make_provider();self.addCleanup(recovered.release_dispatch)
        state=recovered.recover()
        self.assertEqual(state['balances']['charged'],65372)
        self.assertTrue(state['stages']['provision']['charged'])
        recovered.close_session('fixture restart closes interrupted charge')
        final=recovered.recover()
        self.assertEqual(final['balances'],dict(charged=65372,unreserved=8405,protected=11623,C64_reserved=1000,active_reserved=0))
        self.assertEqual(final['stages']['provision']['outcome'],'INTERRUPTED')
        self.assertTrue(final['terminal'])
        self.assertEqual(set(final['stages']),{'provision'})

    def test_crash_after_transfer_before_reserve_closes_without_refunding_transfer(self):
        self.provider.fault=lambda point: (_ for _ in ()).throw(RuntimeError('FIXTURE transferred before reserve')) if point=='after_replace' else None
        with self.assertRaisesRegex(RuntimeError,'FIXTURE transferred before reserve'):
            self.provider.ensure_stage('provision',self.proof_dir('provision'))
        self.provider.release_dispatch()
        recovered=self.make_provider();self.addCleanup(recovered.release_dispatch)
        state=recovered.recover()
        self.assertEqual(state['stages'],{})
        self.assertTrue(recovered.started)
        recovered.close_session('fixture closes transferred-only interrupted group')
        final=recovered.recover()
        self.assertEqual(final['balances'],dict(charged=65142,unreserved=8635,protected=11623,C64_reserved=1000,active_reserved=0))
        self.assertTrue(final['terminal'])
        self.assertEqual(final['stages'],{})
        events=[json.loads(line) for line in self.ledger.read_bytes()[len(self.base):].splitlines()]
        self.assertEqual([e['event'] for e in events],['PROTECTED_BUDGET_TRANSFER','FINANCE_SESSION_CLOSED'])
        self.assertEqual(events[-1]['state'],'FAIL')
        with self.assertRaisesRegex(RuntimeError,'terminal'):
            recovered.ensure_stage('provision',self.proof_dir('provision'))

    def test_partial_receipt_recovery_retains_failed_bytes_and_charges_once(self):
        self.provider.fault=lambda point: (_ for _ in ()).throw(RuntimeError('FIXTURE partial receipt')) if point=='partial_receipt' else None
        with self.assertRaisesRegex(RuntimeError,'FIXTURE partial receipt'):
            self.provider.ensure_stage('provision',self.proof_dir('provision'))
        before=self.ledger.read_bytes();self.provider.fault=lambda point:None
        proof=self.provider.ensure_stage('provision',self.proof_dir('provision'))
        self.assertEqual(self.ledger.read_bytes(),before)
        self.assertEqual(fp.read(proof['path'])['phase_payment']['charged_seconds'],230)
        retained=list(self.proof_dir('provision').glob('*.pending.interrupted-*'))
        self.assertEqual(len(retained),1)
        self.provider.close_session('fixture failed output retained')

    def test_wrong_nonce_old_grant_template_extra_scope_and_live_fixture_rejected(self):
        args=dict(expected_sha=self.auth['sha256'],raw=Path(self.auth['path']).read_bytes(),nonce=ra.NONCE,
            seal_sha=self.seal['sha256'],base_sha=ra.BASE_SHA,budget_sha=self.grant['budget_plan_sha256'],provider_sha=fp.sha(fp.__file__))
        cases=[('nonce',dict(session_nonce=ra.OLD_NONCE)),('template',dict(is_template=True)),
               ('old transfer',dict(decisions=dict(protected_transfer_seconds=2787,one_new_provision_attempt=True))),
               ('inherited scope',dict(inherited_decisions=dict(self.grant['inherited_decisions'],aggregate_early_bytes=32*1024**3)))]
        for name,changes in cases:
            with self.subTest(name=name):
                grant=dict(self.grant,**changes);raw=fp.encoded(grant)
                with self.assertRaises(RuntimeError):
                    fp.validate_grant(grant,**dict(args,expected_sha=hashlib.sha256(raw).hexdigest(),raw=raw))
        with self.assertRaisesRegex(RuntimeError,'Temporary grant'):
            self.make_provider(mode='live')
        with self.assertRaisesRegex(RuntimeError,'closed old-group'):
            fp.validate_grant(self.grant,**dict(args,derived_authorization={'path':'NO_FILE','sha256':'0'*64}))

    def test_real_reply_source_is_required_and_bound_to_exact_decision_and_nonce(self):
        grant=dict(self.grant,test_only=False)
        def validate(value):
            raw=fp.encoded(value)
            return fp.validate_grant(value,expected_sha=hashlib.sha256(raw).hexdigest(),raw=raw,nonce=ra.NONCE,
                seal_sha=self.seal['sha256'],base_sha=ra.BASE_SHA,budget_sha=self.grant['budget_plan_sha256'],provider_sha=fp.sha(fp.__file__))
        with self.assertRaisesRegex(RuntimeError,'Actual new incremental user reply'):
            validate(grant)
        # These are local input-validation fixtures only. No live provider is
        # constructed and no file is retained as an actual approval record.
        decision=self.save('temporary-fixture-decision.json',{'not_an_actual_user_decision':True})
        reply={'source':'actual_user_message','answer':'不批准本项','session_nonce':ra.NONCE,'decision_sha256':decision['sha256']}
        def bind(value):
            reply_ref=self.save('temporary-fixture-reply.json',value)
            return dict(grant,actual_user_reply_file=reply_ref,user_reply=Path(reply_ref['path']).read_text(encoding='utf8'),decision_document=decision)
        with self.assertRaisesRegex(RuntimeError,'not explicitly approved'):
            validate(bind(reply))
        with self.assertRaisesRegex(RuntimeError,'another prepared group'):
            validate(bind(dict(reply,answer='批准本项',session_nonce=ra.OLD_NONCE)))
        with self.assertRaisesRegex(RuntimeError,'another decision document'):
            validate(bind(dict(reply,answer='批准本项',decision_sha256='0'*64)))
        self.assertTrue(validate(bind(dict(reply,answer='批准本项'))))

    def validate_current_fixture(self):
        return fp.validate_grant(self.grant,expected_sha=self.auth['sha256'],raw=Path(self.auth['path']).read_bytes(),
            nonce=ra.NONCE,seal_sha=self.seal['sha256'],base_sha=ra.BASE_SHA,
            budget_sha=self.grant['budget_plan_sha256'],provider_sha=fp.sha(fp.__file__))

    def test_source_directory_observations_are_deduplicated_only_within_each_validation(self):
        targets=[ROOT/'executor',ROOT/'plans',ROOT/'executor/financial_provider.py',ROOT/'executor/restart_authorization.py']
        counts=dict.fromkeys(targets,0);original=Path.lstat
        def observed(path,*args,**kwargs):
            if path in counts:counts[path]+=1
            return original(path,*args,**kwargs)
        with mock.patch.object(Path,'lstat',observed):
            self.assertTrue(self.validate_current_fixture())
            self.assertEqual(list(counts.values()),[1,1,1,1])
            self.assertTrue(self.validate_current_fixture())
            self.assertEqual(list(counts.values()),[2,2,2,2])

    def test_diagnostic_business_change_is_rejected_without_mutating_shared_files(self):
        original=ra.read
        def altered(path):
            value=original(path)
            if Path(path)==ROOT/'plans/diagnostic-plan.json':value=dict(value,charge_seconds=604)
            return value
        with mock.patch.object(ra,'read',altered):
            with self.assertRaisesRegex(RuntimeError,'frozen diagnostic business plan'):
                self.validate_current_fixture()

    def test_direct_finance_cli_cannot_write_and_default_stays_dry(self):
        with mock.patch.object(sys,'argv',['financial_provider.py','prepare-provision','--packet','MUST_NOT_READ.json','--execute-authorized']):
            with self.assertRaisesRegex(RuntimeError,'single source-bound restart_entry.py'):
                fp.main()
        path=self.save('dry-packet.json',{})['path'];output=io.StringIO()
        with mock.patch.object(sys,'argv',['financial_provider.py','prepare-provision','--packet',path]),redirect_stdout(output):
            fp.main()
        self.assertEqual(json.loads(output.getvalue())['ledger_writes'],0)

    def test_full_ten_stage_capacity_and_final_balances(self):
        peak=[0];original=self.provider._usage
        def usage(extra=0):
            files=list(self.provider.state_root.rglob('*'))+list(self.ledger.parent.glob(self.ledger.name+'.finance-'+ra.NONCE+'-*.next'))
            amount=sum(((p.stat().st_size+4095)//4096)*4096 for p in files if p.is_file())+extra
            amount+=((max(0,self.ledger.stat().st_size-len(self.base))+4095)//4096)*4096
            peak[0]=max(peak[0],amount);return original(extra)
        self.provider._usage=usage
        for phase in fp.PHASES:
            self.provider.ensure_stage(phase,self.proof_dir(phase));self.provider.complete_phase(phase,'PASS')
        self.provider.close_session()
        state=self.provider.recover()
        self.assertEqual(state['balances'],dict(charged=74777,unreserved=0,protected=11623,C64_reserved=0,active_reserved=0))
        self.assertTrue(state['terminal'])
        self.assertLessEqual(peak[0],fp.FINANCE_CAP)
        events=[json.loads(line) for line in self.ledger.read_bytes()[len(self.base):].splitlines()]
        self.assertEqual(sum(e['event']=='PROTECTED_BUDGET_TRANSFER' for e in events),1)
        self.assertEqual(sum(e['event']=='LOAD_CHARGED_BEFORE_ACTIVATION' for e in events),10)
        result=dict(status='PASS_TEMPORARY_ONLY',max_usage_with_pending_allocation=peak[0],finance_cap_bytes=fp.FINANCE_CAP,
            final_balances=state['balances'],stage_count=10,real_ledger_sha256=fp.sha(fp.CANONICAL_LEDGER),real_financial_writes=0)
        (Path(__file__).parent/'capacity-result.json').write_bytes(fp.encoded(result))


if __name__=='__main__':unittest.main(verbosity=2)
