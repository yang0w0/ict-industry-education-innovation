"""Offline admission tests. No processes, networking, services or load."""
import base64
import datetime
import json
import multiprocessing
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
import extreme_load as E

class FakeReached(Exception):
    pass


def _offline_process(root_text, name, public, entered, release, output, first):
    root = Path(root_text)
    def fake_plan(*args, **kwargs):
        entered.set()
        if first:
            release.wait(15)
        raise FakeReached()
    try:
        with mock.patch.object(E, 'C_ED25519_PUBLIC_KEY_HEX', public), \
             mock.patch.object(E, 'check_frozen'), mock.patch.object(E, 'make_plan', side_effect=fake_plan):
            E.run_cell(root, name, 'D', 1, 60, 'miss', 7, 'screen', None)
    except Exception as exc:
        output.put(type(exc).__name__)


class AdmissionTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        for name in ('main/finite-windows', 'c', 'batches'):
            (self.root/name).mkdir(parents=True)
        self.name = 'f1-test-d'
        self.args = (self.root, self.name, 'D', 1, 60, 'miss', 7, 'screen', None)
        self.key = Ed25519PrivateKey.generate()
        public = self.key.public_key().public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw).hex()
        self.pub = mock.patch.object(E, 'C_ED25519_PUBLIC_KEY_HEX', public); self.pub.start(); self.addCleanup(self.pub.stop)
        self.frozen = mock.patch.object(E, 'check_frozen'); self.frozen.start(); self.addCleanup(self.frozen.stop)
        self.write('source-manifest.json', {'sources': []})
        self.write('frozen-input-bindings.json', {'files': {}})
        self.write('main/controller-identity-v1.json', {'test': True})
        trace = self.root/'trace.jsonl'; trace.write_bytes(b'{}\n')
        self.write('workload.json', {'input_materialized': True, 'formal_seconds': 60,
            'profile': 'steady', 'cache_state': 'warm', 'real_input_length': 'short',
            'hit_condition': 'all-miss', 'planned_denominators': {'source':4,'warmup':64,'formal':60}, 'files': {'trace': {'path': str(trace), 'sha256': E.sha(trace)}}})
        entry = {'execution_id': 'x', 'case_id': 'case', 'stage': 'screen', 'arm': 'D', 'round': 1, 'seed': 7, 'seconds': 60, 'order': ['D','O'], 'status': 'planned_pending_individual_admission'}
        self.write('main/execution.json', {'runs': [entry]})
        self.write('main/finite-policy.json', {'protocol_id': 'p', 'candidate_id': 'candidate', 'prior_reserved_load_seconds':0, 'execution_manifest_path': str(self.root/'main/execution.json'), 'execution_manifest_sha256': E.sha(self.root/'main/execution.json')})
        self.write('main/observer-budget.json', {'protocol_id':'p', 'caps_by_seconds':{'60':18*E.MIB}})
        self.write('c/observer-budget-review.json', {'approved':True, 'budget_sha256':E.sha(self.root/'main/observer-budget.json')})
        self.write('protocol.json', {'finite': {'policy_sha256': E.sha(self.root/'main/finite-policy.json'), 'protocol_id':'p', 'observer_budget_sha256':E.sha(self.root/'main/observer-budget.json')}})
        self.write('c/protocol-review.json', {'protocol_sha256': E.sha(self.root/'protocol.json'), 'qualification_admitted': True, 'frozen_bindings_sha256': E.sha(self.root/'frozen-input-bindings.json')})
        future = (datetime.datetime.now(datetime.timezone.utc) + datetime.timedelta(days=3)).isoformat()
        self.write('main/ten-day-timebox-v1.json', {'last_new_load_at_asia_shanghai': future, 'deadline_asia_shanghai': future})
        window = dict(entry, name=self.name, cell_id='case', peak_rps='1', scenario='miss', tier=1, candidate_id='candidate', workload_manifest=str(self.root/'workload.json'), workload_manifest_sha256=E.sha(self.root/'workload.json'), protocol_sha256=E.sha(self.root/'protocol.json'), finite_policy_sha256=E.sha(self.root/'main/finite-policy.json'), execution_manifest_sha256=E.sha(self.root/'main/execution.json'))
        self.write('main/finite-windows/'+self.name+'.json', window)
        self.write('c/finite-admission.json', {'approved':True, 'finite_policy_sha256':E.sha(self.root/'main/finite-policy.json'), 'protocol_sha256':E.sha(self.root/'protocol.json'), 'execution_manifest_sha256':E.sha(self.root/'main/execution.json'), 'allowed_windows':{self.name:E.sha(self.root/'main/finite-windows'/(self.name+'.json'))}})
        self.growth_scope = {'window_name':self.name, 'window_sha256':E.sha(self.root/'main/finite-windows'/(self.name+'.json')), 'arm':'D', 'seconds':60, 'profile':'steady', 'cache_state':'warm', 'input_length':'short', 'hit_condition':'all-miss'}
        self.growth_path = 'main/growth-budget-v2-'+self.name+'.json'
        self.growth_review_path = 'c/growth-budget-review-v2-'+self.name+'.json'
        self.growth = {'schema':'finite_window_growth_v2', 'model_kind':'observed_growth_v2', 'protocol_sha256':E.sha(self.root/'protocol.json'), 'scope':self.growth_scope, 'components_bytes':{k:100 for k in E.GROWTH_COMPONENTS}, 'fixed_bytes':100, 'per_request_bytes':10, 'decoded_per_request_bytes':10, 'basis':'fixture only'}
        self.growth['components_bytes']['runtime_observer'] = 18*E.MIB
        self.growth['components_bytes']['finish_reserve'] = 64*E.MIB
        self.write(self.growth_path, self.growth)
        self.review = {'schema':'finite_window_growth_review_v2', 'approved':True, 'model_sha256':E.sha(self.root/self.growth_path), 'scope':self.growth_scope, 'protocol_sha256':E.sha(self.root/'protocol.json')}
        self.write(self.growth_review_path, self.review)
        self.payload = {'schema':'finite_controller_approval_v1', 'key_id':E.C_KEY_ID, 'controller_identity_sha256':E.sha(self.root/'main/controller-identity-v1.json'), 'historical_manifest_sha256':E.sha(self.root/'source-manifest.json'), 'finite_admission_sha256':E.sha(self.root/'c/finite-admission.json'), 'window_name':self.name, 'window_sha256':E.sha(self.root/'main/finite-windows'/(self.name+'.json')), 'growth_model_sha256':E.sha(self.root/self.growth_path), 'growth_review_sha256':E.sha(self.root/self.growth_review_path), 'not_before_unix':int(time.time())-5, 'expires_unix':int(time.time())+600}
        self.sign()
        (self.root/'main/execution-ledger.jsonl').write_text('')

    def write(self, path, data):
        (self.root/path).write_text(json.dumps(data), encoding='utf-8')

    def sign(self):
        payload = self.payload
        message = b'routecache-finite-controller-approval-v1\x00' + json.dumps(payload, sort_keys=True, separators=(',', ':'), ensure_ascii=False, allow_nan=False).encode()
        self.write('c/controller-approval-v1-'+self.name+'.json', {'payload':payload, 'signature_base64':base64.b64encode(self.key.sign(message)).decode()})

    def preflight(self): return E._signed_window_preflight(*self.args)

    def test_real_plan_and_resource_receipt_use_signed_growth(self):
        # Full filesystem-only run_cell through the real make_plan and resource
        # receipt; the inventory deliberately denies activation before a stack exists.
        v9 = self.root/'v9'; (v9/'main').mkdir(parents=True)
        (v9/'main/pdh901-plan.json').write_text(json.dumps({
            'mock_argv':['mock','-addr','unused','-rng-seed','0'],
            'source_limits':{'max_artifact_bytes':512*E.MIB}, 'capture_limits':{}}))
        self.write('budget-plan.json', {'aggregate_early_bytes':32*E.GIB})
        protocol = json.loads((self.root/'protocol.json').read_text())
        protocol.update(v9_root=str(v9), ports={'mock':41001, 'gateway':41002})
        self.write('protocol.json', protocol)
        self.write('c/protocol-review.json', {'protocol_sha256':E.sha(self.root/'protocol.json'),
            'qualification_admitted':True, 'frozen_bindings_sha256':E.sha(self.root/'frozen-input-bindings.json')})
        workload = json.loads((self.root/'workload.json').read_text())
        trace = self.root/'trace.jsonl'
        workload.update(cell_input_status='supported_pending_runtime_qualification',
            segments=[{'id':'steady','start':0,'end':60}], files={
                phase+'-trace.jsonl':{'path':str(trace), 'sha256':E.sha(trace), 'rows':n}
                for phase,n in (('source',4), ('warmup',64), ('formal',60))})
        self.write('workload.json', workload)
        window_path = 'main/finite-windows/'+self.name+'.json'
        window = json.loads((self.root/window_path).read_text())
        window.update(protocol_sha256=E.sha(self.root/'protocol.json'),
                      workload_manifest_sha256=E.sha(self.root/'workload.json'))
        self.write(window_path, window)
        finite_path = 'c/finite-admission.json'
        finite = json.loads((self.root/finite_path).read_text())
        finite.update(protocol_sha256=E.sha(self.root/'protocol.json'),
                      allowed_windows={self.name:E.sha(self.root/window_path)})
        self.write(finite_path, finite)
        self.growth_scope['window_sha256'] = E.sha(self.root/window_path)
        self.growth.update(protocol_sha256=E.sha(self.root/'protocol.json'), scope=self.growth_scope,
                           fixed_bytes=3*E.MIB, per_request_bytes=1234, decoded_per_request_bytes=2345)
        self.write(self.growth_path, self.growth)
        self.review.update(protocol_sha256=E.sha(self.root/'protocol.json'), scope=self.growth_scope,
                           model_sha256=E.sha(self.root/self.growth_path))
        self.write(self.growth_review_path, self.review)
        self.payload.update(finite_admission_sha256=E.sha(self.root/finite_path),
                            window_sha256=E.sha(self.root/window_path),
                            growth_model_sha256=E.sha(self.root/self.growth_path),
                            growth_review_sha256=E.sha(self.root/self.growth_review_path))
        self.sign()
        with mock.patch.object(E, 'gateway_overrides', return_value={}), \
             mock.patch.object(E.P, 'storage_inventory', return_value={'logical_bytes':None,'allocated_bytes':None}), \
             mock.patch.object(E, 'ExtremeStack', side_effect=AssertionError('stack forbidden')):
            result = E.run_cell(*self.args)
        self.assertTrue(result['resource_limited'])
        folder = self.root/'batches'/self.name
        plan = json.loads((folder/'plan.json').read_text())
        receipt = json.loads((folder/'resource-admission.json').read_text())
        self.assertEqual(plan['growth_forecast']['per_request_bytes'], 1234)
        self.assertEqual(plan['growth_calibration']['sha256'], self.payload['growth_model_sha256'])
        self.assertEqual(receipt['growth_model']['sha256'], self.payload['growth_model_sha256'])
        self.assertEqual(receipt['growth_model']['review_sha256'], self.payload['growth_review_sha256'])
        self.assertEqual(plan['business_chat_cap'], 128)
        self.assertEqual(receipt['projected_batch_with_full_audit_and_finish_bytes'],
                         (3+18+112+64)*E.MIB + 128*1234)
        self.assertEqual(receipt['projected_decoded_audit_bytes'], 128*2345)
        self.assertFalse((folder/'run').exists())

    def test_actual_identity_binding_reaches_fake_plan(self):
        fake_repo = self.root/'repo'; changes = {}; records = []; added = {}
        for name in E.CONTROLLER_CHANGED:
            path = fake_repo/name; path.parent.mkdir(parents=True, exist_ok=True); path.write_text('new')
            old = '0'*64; records.append({'path':str(path), 'sha256':old})
            changes[name] = {'old_sha256':old, 'new_sha256':E.sha(path)}
        for name in E.CONTROLLER_ADDED:
            path = fake_repo/name; path.parent.mkdir(parents=True, exist_ok=True); path.write_text('test')
            added[name] = E.sha(path)
        self.write('source-manifest.json', {'sources':records})
        self.write('main/controller-identity-v1.json', {'schema':'finite_controller_identity_v1', 'historical_manifest_sha256':E.sha(self.root/'source-manifest.json'), 'changes':changes, 'added':added})
        self.payload['historical_manifest_sha256'] = E.sha(self.root/'source-manifest.json')
        self.payload['controller_identity_sha256'] = E.sha(self.root/'main/controller-identity-v1.json'); self.sign()
        self.frozen.stop()
        with mock.patch.object(E, 'REPO', fake_repo), mock.patch.object(E, 'make_plan', side_effect=FakeReached), \
             mock.patch.object(E, 'ExtremeStack', side_effect=AssertionError('real stack forbidden')):
            with self.assertRaises(FakeReached): E.run_cell(*self.args)

    def test_actual_run_cell_reaches_fake_plan_after_valid_signature(self):
        with mock.patch.object(E, 'make_plan', side_effect=FakeReached), \
             mock.patch.object(E, 'ExtremeStack', side_effect=AssertionError('real stack forbidden')):
            with self.assertRaises(FakeReached): E.run_cell(*self.args)
        self.assertTrue((self.root/('main/controller-reservation-v1-'+self.name+'.json')).exists())
        self.assertFalse((self.root/'main/controller-dispatch-v1.lock').exists())

    def test_unknown_rejected_and_old_approval_do_not_dispatch(self):
        path = self.root/('c/controller-approval-v1-'+self.name+'.json')
        for state in ('missing', 'unknown', 'rejected'):
            if state == 'missing':
                path.unlink()
            else:
                self.sign()
                obj = json.loads(path.read_text()); obj['payload']['schema'] = state
                path.write_text(json.dumps(obj))
            before = set(self.root.rglob('*'))
            with self.assertRaises((ValueError, FileNotFoundError)): E.run_cell(*self.args)
            self.assertEqual(before, set(self.root.rglob('*')))
            self.assertFalse((self.root/'main/load-time-ledger.jsonl').exists())

    def test_valid_signature_cannot_override_denied_finite_approval(self):
        path = self.root/'c/finite-admission.json'
        finite = json.loads(path.read_text()); finite['approved'] = False
        path.write_text(json.dumps(finite))
        self.payload['finite_admission_sha256'] = E.sha(path); self.sign()
        with self.assertRaises(ValueError): E.run_cell(*self.args)
        self.assertFalse((self.root/'main/controller-dispatch-v1.lock').exists())
        self.assertFalse((self.root/'main/load-time-ledger.jsonl').exists())

    def test_valid_signature_cannot_override_denied_growth_review(self):
        self.review['approved'] = False; self.write(self.growth_review_path, self.review)
        self.payload['growth_review_sha256'] = E.sha(self.root/self.growth_review_path); self.sign()
        with self.assertRaises(ValueError): E.run_cell(*self.args)
        self.assertFalse((self.root/'main/controller-dispatch-v1.lock').exists())

    def test_consumed_or_cancelled_ledger_entry_never_dispatches(self):
        for kind in ('CELL_ACTIVATED', 'CELL_CLOSED', 'CELL_CANCELLED'):
            (self.root/'main/execution-ledger.jsonl').write_text(json.dumps({'event':kind,'name':self.name})+'\n')
            with self.assertRaises(ValueError): E.run_cell(*self.args)
            self.assertFalse((self.root/'main/load-time-ledger.jsonl').exists())

    def test_checked_then_drift_rejected_at_consumption(self):
        original = E._signed_window_preflight
        calls = []
        def drift_after_check(*args):
            result = original(*args); calls.append(1)
            if len(calls) == 2:
                (self.root/self.growth_path).write_text('{}')
            return result
        with mock.patch.object(E, '_signed_window_preflight', side_effect=drift_after_check), \
             mock.patch.object(E, 'make_plan', side_effect=AssertionError('drift reached plan')):
            with self.assertRaises(ValueError): E.run_cell(*self.args)
        self.assertTrue((self.root/('main/controller-reservation-v1-'+self.name+'.json')).exists())

    def test_candidate_or_trace_change_blocks_real_entry(self):
        window = self.root/'main/finite-windows'/(self.name+'.json')
        obj = json.loads(window.read_text()); obj['candidate_id'] = 'other'
        window.write_text(json.dumps(obj))
        with self.assertRaises(ValueError): E.run_cell(*self.args)
        self.assertFalse((self.root/'main/load-time-ledger.jsonl').exists())

    def test_two_processes_compete_for_same_window(self):
        ctx = multiprocessing.get_context('spawn')
        entered, release, output = ctx.Event(), ctx.Event(), ctx.Queue()
        public = self.key.public_key().public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw).hex()
        args = (str(self.root), self.name, public, entered, release, output)
        first = ctx.Process(target=_offline_process, args=(*args, True))
        second = ctx.Process(target=_offline_process, args=(*args, False))
        first.start()
        try:
            self.assertTrue(entered.wait(15))
            second.start(); second.join(15)
            self.assertFalse(second.is_alive())
            self.assertEqual(output.get(timeout=5), 'ValueError')
        finally:
            release.set(); first.join(15)
            if first.is_alive(): first.terminate(); first.join(5)
            if second.is_alive(): second.terminate(); second.join(5)
        self.assertEqual(output.get(timeout=5), 'FakeReached')
        self.assertEqual(first.exitcode, 0)

    def test_reserves_and_observer_are_independent(self):
        components = {k:0 for k in E.GROWTH_COMPONENTS}
        components.update(fixed_native=700*E.MIB, runtime_observer=18*E.MIB,
                          decoded_audit=900*E.MIB, finish_reserve=64*E.MIB)
        prediction, decoded = E._growth_prediction({'fixed_bytes':1, 'per_request_bytes':1,
            'decoded_per_request_bytes':1}, components, 1, 18*E.MIB)
        self.assertEqual(prediction, (700+18+112+64)*E.MIB)
        self.assertEqual(decoded, 900*E.MIB)
        components['finish_reserve'] -= 1
        with self.assertRaises(ValueError):
            E._growth_prediction({'fixed_bytes':1, 'per_request_bytes':1, 'decoded_per_request_bytes':1}, components, 1, 18*E.MIB)
        components['finish_reserve'] = 64*E.MIB
        components['runtime_observer'] -= 1
        with self.assertRaises(ValueError):
            E._growth_prediction({'fixed_bytes':1, 'per_request_bytes':1, 'decoded_per_request_bytes':1}, components, 1, 18*E.MIB)

    def test_observer_below_cap_fails_before_side_effects(self):
        self.growth['components_bytes']['runtime_observer'] = 18*E.MIB - 1
        self.write(self.growth_path, self.growth)
        with self.assertRaises(ValueError): E.run_cell(*self.args)
        self.assertFalse((self.root/'main/load-time-ledger.jsonl').exists())
        self.assertEqual(list((self.root/'batches').iterdir()), [])

    def test_growth_missing_replaced_and_no_legacy_fallback(self):
        self.preflight()
        (self.root/self.growth_path).unlink()
        # An old aggregate model must never substitute for the required per-window one.
        self.write('main/growth-budget.json', {'arms':{'D':{'fixed_bytes':1}}})
        with self.assertRaises(FileNotFoundError): E.run_cell(*self.args)
        self.assertFalse((self.root/'main/load-time-ledger.jsonl').exists())
        self.assertEqual(list((self.root/'batches').iterdir()), [])

    def test_growth_review_and_model_drift_rejected(self):
        self.preflight()
        self.review['approved'] = False; self.write(self.growth_review_path, self.review)
        with self.assertRaises(ValueError): self.preflight()
        self.review['approved'] = True; self.write(self.growth_review_path, self.review)
        self.growth['fixed_bytes'] += 1; self.write(self.growth_path, self.growth)
        with self.assertRaises(ValueError): self.preflight()

    def test_growth_cross_window_or_missing_component_rejected(self):
        self.preflight()
        self.growth['scope'] = dict(self.growth_scope, window_name='different')
        self.write(self.growth_path, self.growth)
        with self.assertRaises(ValueError): self.preflight()
        self.growth['scope'] = self.growth_scope
        del self.growth['components_bytes']['native_capture']
        self.write(self.growth_path, self.growth)
        with self.assertRaises(ValueError): self.preflight()

    def test_supplement_rejects_unlisted_or_changed_source(self):
        fake_repo = self.root/'repo'
        records = []
        changes = {}
        for name in E.CONTROLLER_CHANGED:
            path = fake_repo/name; path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text('new')
            old = '0'*64
            records.append({'path':str(path), 'sha256':old})
            changes[name] = {'old_sha256':old, 'new_sha256':E.sha(path)}
        added = {}
        for name in E.CONTROLLER_ADDED:
            path = fake_repo/name; path.parent.mkdir(parents=True, exist_ok=True); path.write_text('test')
            added[name] = E.sha(path)
        self.write('source-manifest.json', {'sources':records})
        ident = {'schema':'finite_controller_identity_v1', 'historical_manifest_sha256':E.sha(self.root/'source-manifest.json'), 'changes':changes, 'added':added}
        self.write('main/controller-identity-v1.json', ident)
        with mock.patch.object(E, 'REPO', fake_repo):
            E._controller_identity(self.root)
            (fake_repo/E.CONTROLLER_CHANGED[0]).write_text('drift')
            with self.assertRaises(ValueError): E._controller_identity(self.root)

    def test_signed_window_and_drift(self):
        self.preflight()
        (self.root/'trace.jsonl').write_bytes(b'changed')
        with self.assertRaises(ValueError): self.preflight()
        self.assertEqual(list((self.root/'batches').iterdir()), [])
        self.assertFalse((self.root/'main/load-time-ledger.jsonl').exists())

    def test_bad_signature_expiry_and_wrong_window(self):
        self.payload['expires_unix'] = int(time.time()) - 1; self.sign()
        with self.assertRaises(ValueError): self.preflight()
        self.payload['expires_unix'] = int(time.time()) + 600; self.sign()
        path = self.root/('c/controller-approval-v1-'+self.name+'.json')
        v = json.loads(path.read_text()); v['payload']['window_name'] = 'other'; path.write_text(json.dumps(v))
        with self.assertRaises(ValueError): self.preflight()

    def test_input_and_window_identity_cannot_change(self):
        self.preflight(); self.write('workload.json', {'altered':True})
        with self.assertRaises(ValueError): self.preflight()

    def test_concurrent_dispatch_lock_is_exclusive(self):
        entered = threading.Event(); release = threading.Event(); failures = []
        calls = {}
        def preflight(*args):
            ident = threading.get_ident(); calls[ident] = calls.get(ident, 0) + 1
            if threading.current_thread().name == 'first' and calls[ident] == 2:
                entered.set(); release.wait(3)
                raise ValueError('stop before reservation')
        def first():
            try: E.run_cell(*self.args)
            except Exception as exc: failures.append(type(exc))
        with mock.patch.object(E, '_signed_window_preflight', side_effect=preflight):
            t = threading.Thread(target=first, name='first'); t.start()
            try:
                self.assertTrue(entered.wait(3))
                with self.assertRaises(FileExistsError): E.run_cell(*self.args)
            finally:
                release.set(); t.join(3)
        self.assertFalse(t.is_alive())
        self.assertEqual(failures, [ValueError])
        self.assertFalse((self.root/'main/load-time-ledger.jsonl').exists())

    def test_lock_and_reservation_fail_closed(self):
        (self.root/'main/controller-dispatch-v1.lock').write_text('held')
        with self.assertRaises(FileExistsError): E.run_cell(*self.args)
        (self.root/'main/controller-dispatch-v1.lock').unlink()
        (self.root/('main/controller-reservation-v1-'+self.name+'.json')).write_text('{}')
        with self.assertRaises(ValueError): E.run_cell(*self.args)
        self.assertFalse((self.root/'main/load-time-ledger.jsonl').exists())

    def test_missing_approval_has_no_side_effect(self):
        (self.root/('c/controller-approval-v1-'+self.name+'.json')).unlink()
        before = set(self.root.rglob('*'))
        with self.assertRaises(FileNotFoundError): E.run_cell(*self.args)
        self.assertEqual(before, set(self.root.rglob('*')))

if __name__ == '__main__': unittest.main()
