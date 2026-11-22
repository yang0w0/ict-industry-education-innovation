"""New isolated quota fixtures; no project ledger writes or resource calls."""
import copy
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import shutil
import sys
import tempfile
import unittest
from unittest.mock import patch

PREP=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(PREP/'executor'))
import admit
import financial_provider as provider
import resource_policy as policy
import restart_authorization as ra


def digest(raw):return hashlib.sha256(raw).hexdigest()
def save(path,value):
    path.parent.mkdir(parents=True,exist_ok=True)
    raw=(json.dumps(value,sort_keys=True)+'\n').encode();path.write_bytes(raw)
    return {'path':str(path),'sha256':digest(raw)}


class Fixture:
    def __init__(self,root):
        self.root=root;self.nonce=ra.NONCE;self.base=provider.CANONICAL_LEDGER.read_bytes()
        names=['executor/financial_provider.py','executor/resource_policy.py','plans/budget.json',
               'volume/volume-plan.json',policy.PROPOSAL_RELATIVE]
        for name in names:
            target=root/name;target.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(PREP/name,target)
        # The authorisation validator is anchored on the R12 seal, so the
        # fixture's file table must preserve every R12 member. Using the older
        # R8 table made set(before)<=set(after) fail before any quota logic ran.
        prior=admit.read(ra.R12/'runs/package-seal.json')
        members=set(prior['files'])|set(names)
        table={name:{'bytes':(PREP/name).stat().st_size,'sha256':admit.sha(PREP/name)} for name in sorted(members)}
        self.seal={'schema':'final_acceptance_preparation_package_seal_v1','status':'PREPARED_NOT_ADMITTED',
                   'files':table,'identity':admit.read(PREP/'INPUT-IDENTITY.json')}
        self.seal_ref=save(root/'seal.json',self.seal)
        ref=lambda name:{'path':str(root/name),'sha256':admit.sha(root/name)}
        self.proof={'aggregate_early_bytes':policy.GROUP_PROPOSED_EARLY_BYTES,
                    'budget_plan':ref('plans/budget.json'),'volume_plan':ref('volume/volume-plan.json'),
                    'quota_proposal':ref(policy.PROPOSAL_RELATIVE),'initial_ledger_sha256':digest(self.base),
                    'protected_after_transfer':10528,'transfer_seconds':230}
        decision=save(root/'fixture-decision.json',{'fixture':'decision-only'})
        reply=save(root/'fixture-reply.json',{'source':'actual_user_message','answer':'批准本项',
                    'session_nonce':self.nonce,'decision_sha256':decision['sha256']})
        self.grant={'schema':'routecache-explicit-financial-authorization-v1','origin':'explicit_user_message',
                    'is_template':False,'test_only':False,'user_reply':Path(reply['path']).read_text(encoding='utf8'),
                    'session_nonce':self.nonce,'package_sha256':self.seal_ref['sha256'],
                    'initial_ledger_sha256':digest(self.base),'budget_plan_sha256':self.proof['budget_plan']['sha256'],
                    'provider_sha256':admit.sha(root/'executor/financial_provider.py'),
                    'volume_plan_sha256':self.proof['volume_plan']['sha256'],
                    'quota_proposal_sha256':self.proof['quota_proposal']['sha256'],
                    'phase_fees':provider.FEES,'initial_balances':provider.INITIAL,
                    'decisions':{'protected_transfer_seconds':230,'transfer_destination_unreserved_seconds':230,
                                 'transfer_destination_C64_seconds':0,'one_new_provision_attempt':True},
                    'inherited_decisions':{'container_metering':True,'exact18volumes_and_helpers':True,
                                 'protected_transfer_seconds':2787,'aggregate_early_bytes':policy.GROUP_PROPOSED_EARLY_BYTES},
                    'inherited_authorization':{'path':str(ra.OLD/'runs/approved-r2/actual-user-decision-record.json'),'sha256':ra.OLD_GRANT_SHA},
                    'prior_financial_authorization':{'path':str(ra.PRIOR/'runs/actual-increment-8afe815050d24c739fea115df1f4bdc7/actual-user-decision-record.json'),'sha256':ra.PRIOR_GRANT_SHA},
                    'old_group_closure':{'path':str(ra.OLD/'runs/recovery-20261107/FAILED-GROUP-CLOSURE.json'),'sha256':ra.OLD_CLOSURE_SHA},
                    'prior_group_closure':{'path':str(ra.PRIOR/'runs/live-8afe815050d24c739fea115df1f4bdc7/provision/provision-supervisor-result.json'),'sha256':ra.PRIOR_RESULT_SHA},
                    'package_seal_ref':self.seal_ref,'actual_user_reply_file':reply,'decision_document':decision}
        self.approval={'package_sha256':self.seal_ref['sha256'],'measurement_contract':True,
                       'admin_operations':True,'budget_transfer_seconds':230}
        self.publish_grant()

    def publish_grant(self):
        auth=save(self.root/'fixture-grant.json',self.grant)
        self.proof.update(financial_authorization=auth,approved_user_decision_sha256=auth['sha256'])
        self.approval['financial_authorization']=copy.deepcopy(auth)
        self.publish_ledger()

    def publish_ledger(self,overrides=None):
        self.transfer=dict(event='PROTECTED_BUDGET_TRANSFER',session_nonce=self.nonce,transfer_seconds=230,
            from_bucket='protected',protected_before=10758,protected_after=10528,
            unreserved_before=8540,unreserved_after=8770,C64_reserved_before=1030,C64_reserved_after=1030,
            destinations=[{'bucket':'unreserved','seconds':230,'before':8540,'after':8770}],
            total_ceiling=86400,
            authorization_sha256=self.proof['financial_authorization']['sha256'],package_sha256=self.seal_ref['sha256'])
        self.transfer.update(overrides or {})
        self.payment=dict(event='LOAD_CHARGED_BEFORE_ACTIVATION',session_nonce=self.nonce,phase_id='diag01',charged_seconds=650)
        lines=[json.dumps(v,sort_keys=True).encode() for v in [self.transfer,self.payment]]
        raw=self.base+b'\n'.join(lines)+b'\n';path=self.root/'fixture-ledger.jsonl';path.write_bytes(raw)
        self.proof.update(post_precharge_ledger={'path':str(path),'sha256':digest(raw)},
            transfer_event_ledger_line_sha256=digest(lines[0]),
            phase_payment=dict(self.payment,ledger_line_sha256=digest(lines[1])))

    def finance(self):
        with patch.object(admit,'CANONICAL_LEDGER',Path(self.proof['post_precharge_ledger']['path'])):
            return admit.validate_financial_inputs(self.proof,'diag01',self.nonce)

    def resolve(self,finance=None):
        with patch.object(policy,'ROOT',self.root):
            return policy.resolve_aggregate_early_bytes(self.proof,self.approval,nonce=self.nonce,
                seal_ref=self.seal_ref,finance=self.finance() if finance is None else finance)


class ResourcePolicy(unittest.TestCase):
    def test_default24_and_unrecognized_or_unauthorized_requests(self):
        self.assertEqual(policy.resolve_aggregate_early_bytes({}, {},nonce='a'*32,seal_ref=None,finance=None),24*1024**3)
        for requested in (26*1024**3,25*1024**3,True):
            with self.subTest(requested=requested):
                with self.assertRaises(RuntimeError):policy.resolve_aggregate_early_bytes({'aggregate_early_bytes':requested},{},nonce='a'*32,seal_ref=None,finance=None)

    def test_complete_actual_fixture_chain_allows_only_bound26(self):
        with tempfile.TemporaryDirectory() as directory:
            fixture=Fixture(Path(directory));self.assertEqual(fixture.resolve(),26*1024**3)
            fixture.proof['aggregate_early_bytes']=24*1024**3
            self.assertEqual(fixture.resolve(),24*1024**3)

    def test_actual_grant_decision_and_every_scope_binding_required(self):
        changes={'origin':'template','is_template':True,'test_only':True,'user_reply':'',
                 'session_nonce':'b'*32,'package_sha256':'0'*64,'initial_ledger_sha256':'0'*64,
                 'budget_plan_sha256':'0'*64,'provider_sha256':'0'*64,
                 'volume_plan_sha256':'0'*64,'quota_proposal_sha256':'0'*64}
        for key,value in changes.items():
            with tempfile.TemporaryDirectory() as directory:
                fixture=Fixture(Path(directory));fixture.grant[key]=value;fixture.publish_grant()
                with self.subTest(key=key):
                    with self.assertRaises(RuntimeError):fixture.resolve()
        with tempfile.TemporaryDirectory() as directory:
            fixture=Fixture(Path(directory));fixture.grant['decisions']['aggregate_early_bytes']=24*1024**3;fixture.publish_grant()
            with self.assertRaises(RuntimeError):fixture.resolve()

    def test_ref_outband_actual_file_and_sealed_source_drift_rejected(self):
        for change in ('approval-ref','outband','grant-raw','budget','volume','proposal','provider','resolver-seal'):
            with tempfile.TemporaryDirectory() as directory:
                fixture=Fixture(Path(directory))
                if change=='approval-ref':fixture.approval['financial_authorization']={'path':'other','sha256':'0'*64}
                if change=='outband':fixture.proof['approved_user_decision_sha256']='0'*64
                if change=='grant-raw':Path(fixture.proof['financial_authorization']['path']).write_bytes(b'{}')
                for key,relative in [('budget','plans/budget.json'),('volume','volume/volume-plan.json'),('proposal',policy.PROPOSAL_RELATIVE),('provider','executor/financial_provider.py')]:
                    if change==key:
                        with (fixture.root/relative).open('ab') as stream:stream.write(b'\n')
                if change=='resolver-seal':
                    fixture.seal['files'].pop('executor/resource_policy.py');fixture.seal_ref=save(fixture.root/'seal.json',fixture.seal)
                    fixture.approval['package_sha256']=fixture.seal_ref['sha256'];fixture.grant['package_sha256']=fixture.seal_ref['sha256'];fixture.publish_grant()
                with self.subTest(change=change):
                    with self.assertRaises(RuntimeError):fixture.resolve()

    def test_actual_transfer_grant_package_finance_identity_and_prefix_required(self):
        for change in ('transfer-auth','transfer-package','finance-claim','ledger-prefix'):
            with tempfile.TemporaryDirectory() as directory:
                fixture=Fixture(Path(directory))
                if change=='transfer-auth':fixture.publish_ledger({'authorization_sha256':'0'*64})
                if change=='transfer-package':fixture.publish_ledger({'package_sha256':'0'*64})
                finance=fixture.finance()
                if change=='finance-claim':finance['transfer_event']={}
                if change=='ledger-prefix':
                    path=Path(fixture.proof['post_precharge_ledger']['path']);raw=path.read_bytes()
                    raw=raw[:100]+bytes([raw[100]^1])+raw[101:]
                    path.write_bytes(raw);fixture.proof['post_precharge_ledger']['sha256']=digest(raw);finance['ledger_sha256']=digest(raw)
                with self.subTest(change=change):
                    with self.assertRaises(RuntimeError):fixture.resolve(finance)

    def test_admit_space_gate_uses_finance_then_policy_and_preserves_strict_boundary(self):
        with tempfile.TemporaryDirectory() as directory:
            fixture=Fixture(Path(directory));now=1800000000*10**9;start=now-5*10**9
            fixture.proof.update(decision='GO',phase_id='diag01',session_nonce=fixture.nonce,
                budget_started_unix_ns=now-35*10**9,prearm_completed_unix_ns=start,phase_started_unix_ns=start,
                prearm_memory_samples=[dict(at_ns=now-(35-i)*10**9,available_bytes=14495514624) for i in range(31)],
                remaining_growth_bytes=184549376,all_backings_counted_once=True,resource_receipts={})
            template={'runtime_admission':'PREP_ONLY','phase_id':'diag01','session_nonce':fixture.nonce,
                'package_seal':fixture.seal_ref,'fullscope':{'roots':['fixture-root'],'exclusions':[]},
                'data_root':str(fixture.root/'diag01/data'),'report_root':str(fixture.root/'diag01/report'),'files':[]}
            pair=[dict(phase_id='diag01',kind=k,mount_path=template[k+'_root'],restricted_sid='fixture') for k in ('data','report')]
            path=fixture.root/'manifest.json';fixture.proof['volume_manifest']=save(path,dict(status='MOUNTED_NOT_ACCEPTED',session_nonce=fixture.nonce,authoritative_manifest_path=str(path),volumes=pair))
            fixture.proof['write_probe_baseline']=save(fixture.root/'baseline.json',{})
            (fixture.root/'executor/phase_worker.py').write_text('# isolated fixture')
            def stock(total):
                fixture.proof['full_inventory']=save(fixture.root/'stock.json',dict(complete=True,integrity_passed=True,errors=[],roots=[{'root':'fixture-root'}],exclusions=[],
                    started_at_utc=datetime.fromtimestamp((now-35*10**9)/10**9,timezone.utc).isoformat(),finished_at_utc=datetime.fromtimestamp(start/10**9,timezone.utc).isoformat(),gate_bytes=total-184549376))
            with patch.object(admit,'ROOT',fixture.root),patch.object(policy,'ROOT',fixture.root),patch.object(admit,'validate_package',return_value=True),patch.object(admit,'CANONICAL_LEDGER',Path(fixture.proof['post_precharge_ledger']['path'])):
                stock(26*1024**3-1)
                self.assertEqual(admit.bind(template,fixture.approval,fixture.proof,seal_sha=fixture.seal_ref['sha256'],now_ns=now)['runtime_admission'],'APPROVED')
                stock(26*1024**3)
                with self.assertRaises(RuntimeError):admit.bind(template,fixture.approval,fixture.proof,seal_sha=fixture.seal_ref['sha256'],now_ns=now)
                fixture.proof.pop('aggregate_early_bytes');stock(24*1024**3)
                with self.assertRaises(RuntimeError):admit.bind(template,fixture.approval,fixture.proof,seal_sha=fixture.seal_ref['sha256'],now_ns=now)


if __name__=='__main__':unittest.main()
