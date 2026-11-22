import json
import io
from pathlib import Path
import unittest
from unittest.mock import patch
from collect_sources import ROOT, OLD, R13, R14, read, sha
import resource_window as window


class Boundaries(unittest.TestCase):
    def test_exact_frozen_scanner_request(self):
        self.assertEqual(window.inspect()['limits']['max_attempts'],1)

    def test_real_R14_template_is_not_resource_ticket(self):
        path=R14/'runs/PENDING-APPROVAL-GRANT.json'
        with self.assertRaisesRegex(ValueError,'Only exact owning coordinator'):
            window.validate_ticket(path,sha(path),window.inspect())

    def test_wrong_issuer_rejected_even_if_nonempty(self):
        with self.assertRaisesRegex(ValueError,'Only exact owning coordinator'):
            window.validate_route(dict(issuer_thread_id='someone',recipient_thread_id=window.RECIPIENT))

    def test_wrong_recipient_rejected(self):
        with self.assertRaisesRegex(ValueError,'another execution member'):
            window.validate_route(dict(issuer_thread_id=window.ISSUER,recipient_thread_id='another-member'))

    def test_arbitrary_local_file_does_not_become_authority(self):
        path=ROOT/'POINT-METADATA.json'
        with self.assertRaisesRegex(ValueError,'not the bound owning coordinator message'):
            window.validate_actual_source({'actual_decision_source':{'path':str(path),'sha256':sha(path)}})

    def test_child_exception_retains_bounded_raw_error(self):
        import time
        directory=ROOT/'offline-error-fixtures'/str(time.time_ns())
        directory.mkdir(parents=True)
        self.assertTrue(directory.resolve().is_relative_to(ROOT))
        try:
            raise RuntimeError('OFFLINE_FIXTURE: '+'z'*100000)
        except RuntimeError as error:
            window.save_child_error(directory/'inventory.json',error)
        value=read(directory/'inventory-error.json')
        self.assertEqual(value['error_type'],'RuntimeError')
        self.assertTrue(value['truncated'])
        self.assertEqual(value['captured_prefix_bytes'],65536)
        self.assertLess((directory/'inventory-error.json').stat().st_size,256*1024)
        self.assertFalse((directory/'inventory.json').exists())

    def test_stderr_capture_has_hard_prefix_and_full_digest(self):
        import hashlib
        raw=b'x'*(300*1024)
        box={}
        window.capture_stderr(io.BytesIO(raw),box)
        self.assertEqual(box['captured_prefix_bytes'],65536)
        self.assertEqual(box['original_bytes'],len(raw))
        self.assertEqual(box['original_sha256'],hashlib.sha256(raw).hexdigest())
        self.assertTrue(box['truncated'])

    def test_all_outputs_have_fixed_aggregate_envelope(self):
        self.assertLessEqual(window.TOTAL_CAP,128*1024**2)
        self.assertEqual(window.TOTAL_CAP,sum(window.FILE_CAPS.values())+window.PRIVATE_CLAIM_CAP)
        self.assertLessEqual(max(window.FILE_CAPS.values()),64*1024**2)
        with patch('pathlib.Path.open',side_effect=AssertionError('Must reject before writing')):
            with self.assertRaisesRegex(ValueError,'frozen cap'):
                window.save(ROOT/'RETURN.json',{'raw':'x'*(1024**2)})

    def test_actual_pending_grant_is_rejected_after_route(self):
        path=R14/'runs/PENDING-APPROVAL-GRANT.json'
        with patch.object(window,'validate_route',return_value=None):
            with self.assertRaisesRegex(ValueError,'No issued exclusive resource ticket'):
                window.validate_ticket(path,sha(path),window.inspect())

    def test_wrong_external_ticket_sha_rejected_first(self):
        with self.assertRaisesRegex(ValueError,'byte identity'):
            window.validate_ticket(R14/'runs/PENDING-APPROVAL-GRANT.json','0'*64,window.inspect())

    def test_scope_preserves_every_legacy_root(self):
        scope=read(ROOT/'ROOT-SET.proposed.json')
        old=read(OLD/'review-1794571421138540600/FULLSCOPE-PROPOSAL.json')
        current={row['path'] for row in scope['roots']}
        self.assertTrue(set(old['preserved_legacy_rows']) <= current)
        self.assertTrue(set(old['proposed_additional_roots']) <= current)
        self.assertEqual(scope['exclusions'],['venv','tiktoken-cache','uv-cache'])
        self.assertEqual(len(scope['roots']),33)

    def test_unissued_nonce_no_real_marker_or_root(self):
        proposal=read(ROOT/'NONCE-PROPOSAL.json')
        self.assertEqual(proposal['status'],'UNISSUED_PROPOSAL')
        self.assertIsNone(proposal['official_nonce'])
        self.assertFalse(any(Path(name).exists() for name in proposal['proposed_roots'].values()))
        for row in read(ROOT/'CONSUMPTION-REGISTER-READ.json')['exact_files']:
            self.assertNotIn(proposal['candidate_nonce'].encode(),Path(row['path']).read_bytes())

    def test_new_binding_paths_are_exact_proposed_mounts(self):
        proposal=read(ROOT/'NONCE-PROPOSAL.json')
        bundle=ROOT/'controller-review'
        plan=read(bundle/'PLAN.json')
        self.assertEqual([row['role'] for row in plan['phases'] if row['phase_id'].startswith('c32')],list('DGGDDG'))
        self.assertEqual(sha(bundle/'config/G-full.proposed.json'),'e657f10fe57edbad276153b60684f8d4793944360a0ff9935617de2730e85fe7')
        for row in plan['phases']:
            binding=read(bundle/row['binding'])
            self.assertEqual(binding['session_nonce'],proposal['candidate_nonce'])
            self.assertEqual(binding['data_root'],str(Path(proposal['proposed_roots']['mount'])/row['phase_id']/'data'))
            self.assertEqual(binding['runtime_admission'],'PREP_ONLY')
            self.assertIsNone(binding['actual_owning_authorization'])

    def test_seventeen_original_modules_and_adapter_match(self):
        identity=read(ROOT/'CONTROLLER-IDENTITY-BINDING.json')
        self.assertEqual(len(identity['modules']),17)
        for row in identity['modules']:
            self.assertEqual(sha(row['original']['path']),sha(row['copy']['path']))
        self.assertEqual(sha(identity['wrapper']['path']),'8f4d7dafd9ce43b9c0ea7dcdc043c8dee1cf7e62f6dfe2efb38dcabccabf8a7e')

    def test_actual_protected_manifest_cannot_transfer_authority(self):
        value=read(ROOT/'RETAINED-PROTECTED-MANIFEST.json')
        self.assertFalse(value['transferable_to_new888'])
        self.assertNotEqual(value['summary']['session_nonce'],read(ROOT/'NONCE-PROPOSAL.json')['candidate_nonce'])
        self.assertEqual(len(value['summary']['volumes']),18)

    def test_pending_execution_and_internal_child_have_no_scan(self):
        with patch('sys.argv',['resource_window.py','--execute']),patch.object(window,'inventory_child',side_effect=AssertionError('Scan forbidden')):
            with self.assertRaisesRegex(ValueError,'Actual ticket'):
                window.main()
        with patch('sys.argv',['resource_window.py','--inventory-child','--out',str(ROOT/'forbidden.json')]),patch.object(window,'inventory_child',side_effect=AssertionError('Scan forbidden')):
            with self.assertRaisesRegex(ValueError,'requires actual ticket'):
                window.main()


if __name__=='__main__':
    unittest.main(verbosity=2)
