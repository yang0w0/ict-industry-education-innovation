"""New synchronous host handoff only; temporary ledgers and fake services/APIs."""
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
import hashlib
import json
import threading
import time
import unittest

import admit
import core
import host_controller as host
from test_host_controller import FakeBackend, HostAssembly


REVISION=Path(__file__).resolve().parents[1]/'revision-20261107-finance-quota'


class PublishedFixtureProvider:
    """A handoff fixture, not a ledger writer or financial provider substitute."""
    def __init__(self,root,events,*,denied=False,wrong_hash=False):
        self.root,self.events=root,events;self.denied=denied;self.wrong_hash=wrong_hash
        self.ensure_calls=[];self.complete_calls=[];self.close_calls=[]
        transfer=dict(event='PROTECTED_BUDGET_TRANSFER',session_nonce='0'*32,transfer_seconds=2787,
            from_bucket='protected',protected_before=14640,protected_after=11853,
            unreserved_before=5848,unreserved_after=8635,total_ceiling=86400)
        charge=dict(event='LOAD_CHARGED_BEFORE_ACTIVATION',phase_id='diag01',session_nonce='0'*32,charged_seconds=605)
        a=json.dumps(transfer).encode();b=json.dumps(charge).encode()
        self.ledger=root/'canonical-temporary-ledger.jsonl';self.ledger.write_bytes(a+b'\n'+b+b'\n')
        self.transfer_sha=hashlib.sha256(a).hexdigest();self.charge_sha=hashlib.sha256(b).hexdigest()
    def ensure_phase(self,item):
        self.ensure_calls.append(item['phase_id']);self.events.append('ensure-start')
        if self.denied:raise PermissionError('actual user financial authorization missing')
        target=Path(item['proof_inputs']['path']);target.parent.mkdir(parents=True,exist_ok=False)
        snapshot=target.parent/'ledger-snapshot.jsonl';snapshot.write_bytes(self.ledger.read_bytes())
        proof=dict(decision='GO',phase_id=item['phase_id'],session_nonce='0'*32,transfer_seconds=2787,
            protected_after_transfer=11853,remaining_growth_bytes=184549376,
            transfer_event_ledger_line_sha256=self.transfer_sha,
            post_precharge_ledger=dict(path=str(snapshot),sha256=core.sha(snapshot)),
            phase_payment=dict(phase_id=item['phase_id'],session_nonce='0'*32,charged_seconds=605,ledger_line_sha256=self.charge_sha))
        # The fixture publishes only after its complete temporary snapshot.
        temporary=target.with_suffix('.pending');temporary.write_bytes(json.dumps(proof).encode());temporary.rename(target)
        self.events.append('ensure-complete')
        return dict(path=str(target),sha256='f'*64 if self.wrong_hash else core.sha(target))
    def complete_phase(self,phase,outcome,evidence=None):
        self.complete_calls.append((phase,outcome,evidence));self.events.append(('finance-complete',phase,outcome))
    def close_session(self,reason=None):
        self.close_calls.append(reason);self.events.append('finance-close')


class LifecycleBackend(FakeBackend):
    finance_complete=host.NativeBackend.finance_complete
    finance_close=host.NativeBackend.finance_close
    def __init__(self,root,provider,**kwargs):
        super().__init__(root,**kwargs);self.financial_provider=provider;self.events=provider.events
    def finalize_phase(self,binding,closed,native,attestation,stop,outcome):
        self.events.append(('finalize',binding['phase_id']));return super().finalize_phase(binding,closed,native,attestation,stop,outcome)


class HostFinancialHandoff(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        for index in range(1,1000):
            cls.root=REVISION/('host-handoff-fixtures-run%02d'%index)
            try:cls.root.mkdir(parents=True);break
            except FileExistsError:continue
        else:raise RuntimeError('No fresh retained fixture run')
    def setup_native(self,name,**kwargs):
        root=self.root/name;root.mkdir();events=[];provider=PublishedFixtureProvider(root,events,**kwargs)
        report=root/'diag01/report';report.mkdir(parents=True)
        template=dict(report_root=str(report),write_probe_baseline={'expected_parent':'unused-fake-parent'})
        template_path=root/'template.json';template_path.write_text(json.dumps(template),encoding='utf8')
        item=dict(phase_id='diag01',template=dict(path=str(template_path),sha256=core.sha(template_path)),
            proof_inputs=dict(mode='DEFERRED_EXACT_PATH',path=str(report/'host-resource/precharge-input.json'),sha256=None))
        clock=[1000*10**9]
        def sleep(seconds):clock[0]+=int(seconds*10**9);time.sleep(.001)
        backend=host.NativeBackend(wall=lambda:clock[0],sleep=sleep,financial_provider=provider)
        backend.session=dict(session_nonce='0'*32,deadline_unix_ns=clock[0]+100*10**9)
        backend.manifest={'volumes':[dict(phase_id='diag01',kind=kind,mount_path=str(report),restricted_sid='S-1-5-21-1') for kind in ('data','report')]}
        backend.baseline={'path':'fake-preexisting-baseline','sha256':'a'*64}
        backend.protect_owned_readonly=lambda *args,**kwargs:events.append('ACL-FAKE-ONLY')
        backend.inventory=lambda template:(events.append('inventory-FAKE-ONLY') or dict(complete=True,integrity_passed=True,errors=[]))
        return root,backend,provider,item,events
    def test_host_waits_for_provider_return_then_reads_exact_published_proof_once(self):
        root,backend,provider,item,events=self.setup_native('ordered')
        target=Path(item['proof_inputs']['path']);original=Path.read_bytes;reads=[]
        def guarded_read(path):
            if path==target:
                self.assertIn('ensure-complete',events);self.assertNotIn('inventory-FAKE-ONLY',events)
                reads.append(1);events.append('host-proof-read')
            return original(path)
        with patch.object(host,'CANONICAL_LEDGER',provider.ledger),patch.object(admit,'CANONICAL_LEDGER',provider.ledger),patch.object(Path,'read_bytes',guarded_read),patch('psutil.virtual_memory',return_value=SimpleNamespace(available=16*1024**3)):
            _,proof=backend.prearm(item)
        self.assertEqual(provider.ensure_calls,['diag01']);self.assertEqual(reads,[1])
        self.assertLess(events.index('ensure-complete'),events.index('host-proof-read'))
        self.assertLess(events.index('host-proof-read'),events.index('inventory-FAKE-ONLY'))
        self.assertEqual(proof['host_precharge_input']['sha256'],core.sha(target))
        self.assertEqual(provider.ledger.read_bytes(),Path(proof['post_precharge_ledger']['path']).read_bytes())
    def test_denied_provider_prevents_proof_read_baseline_inventory_and_APIs(self):
        root,backend,provider,item,events=self.setup_native('denied',denied=True)
        target=Path(item['proof_inputs']['path']);original=Path.read_bytes
        def no_early_read(path):
            if path==target:raise AssertionError('Host tried to read before authorized provider publication')
            return original(path)
        with patch.object(Path,'read_bytes',no_early_read),patch.object(backend,'module',side_effect=AssertionError('No API helper')):
            with self.assertRaisesRegex(PermissionError,'authorization missing'):backend.prearm(item)
        self.assertEqual(provider.ensure_calls,['diag01']);self.assertFalse(target.exists())
        self.assertEqual(events,['ensure-start'])
    def test_tampered_return_ref_stops_before_any_prearm_activity(self):
        root,backend,provider,item,events=self.setup_native('tampered-return',wrong_hash=True)
        with self.assertRaisesRegex(RuntimeError,'Published financial proof changed'):backend.prearm(item)
        self.assertEqual(provider.ensure_calls,['diag01']);self.assertNotIn('inventory-FAKE-ONLY',events)
        self.assertNotIn('ACL-FAKE-ONLY',events)
    def packet(self):
        return dict(session=dict(session_nonce='0'*32,deadline_unix_ns=time.time_ns()+1000*10**9),
            plan={'phase_inputs':[{'phase_id':p} for p in host.PHASES]})
    def test_complete_follows_each_finalized_phase_and_close_follows_end_session_once(self):
        root=self.root/'lifecycle';root.mkdir();events=[];provider=PublishedFixtureProvider(root,events)
        backend=LifecycleBackend(root,provider);result=host.HostController(self.packet(),backend).run()
        self.assertEqual(result['state'],'PASS_EXECUTION_ONLY')
        self.assertEqual([(p,o) for p,o,_ in provider.complete_calls],[(p,'PASS') for p in host.PHASES])
        for phase in host.PHASES:self.assertLess(events.index(('finalize',phase)),events.index(('finance-complete',phase,'PASS')))
        end_index=next(i for i,row in enumerate(events) if isinstance(row,tuple) and row[0]=='rpc' and row[1]['type']=='end_session')
        self.assertLess(end_index,events.index('finance-close'));self.assertEqual(provider.close_calls,[None])
    def test_failed_phase_keeps_first_error_calls_FAIL_complete_and_stops_later_phases(self):
        root=self.root/'failed-lifecycle';root.mkdir();events=[];provider=PublishedFixtureProvider(root,events)
        backend=LifecycleBackend(root,provider,failure='scan');result=host.HostController(self.packet(),backend).run()
        self.assertEqual(result['state'],'FAIL');self.assertEqual(result['first_error']['error'],'original scanner failure')
        self.assertEqual([(p,o) for p,o,_ in provider.complete_calls],[('diag01','FAIL')])
        self.assertEqual(provider.close_calls,[result['first_error']]);self.assertEqual(events.count('finance-close'),1)
        self.assertTrue(all(result['phase_results'][p]['state']=='NOT_RUN' for p in host.PHASES[1:]))
    def test_reduced_ordinary_quota_retains_full_nine_phase_fixture(self):
        root=self.root/'new-quota';helper=HostAssembly();backend=helper.backend(root);backend.store.total=3276800;results={}
        for phase in host.PHASES:results[phase]=helper.phase(backend,root,phase)[0]
        for name in ('actual-session','session-bootstrap','ordinary-write-probe-baseline','end-session'):
            backend.record(name,dict(fake_only=True,source_table={str(i):'a'*64 for i in range(60)}))
        backend.record('host-result',dict(phase_results=results,fake_only=True))
        self.assertEqual(backend.store.files,48);self.assertEqual(backend.store.used,3145728)
        self.assertLessEqual(backend.store.used,3276800)
        (root/'sizing.json').write_text(json.dumps(dict(fake_only=True,files=48,allocated_bound_bytes=backend.store.used,
            ordinary_limit_bytes=3276800,headroom_bytes=3276800-backend.store.used,production_capacity_proven=False)),encoding='utf8')


if __name__=='__main__':unittest.main(verbosity=2)
