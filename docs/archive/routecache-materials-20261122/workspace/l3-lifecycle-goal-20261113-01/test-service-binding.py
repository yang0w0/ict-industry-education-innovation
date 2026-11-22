"""No services: guard against cross-version Mock and incomplete functional proof."""
import json
from pathlib import Path
import tempfile
import unittest
from service_binding import qualified_inputs,sha

class BindingContract(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        self.root=Path(self.temp.name)
        for name,body in [('gateway.exe',b'gateway'),('mock-backend.exe',b'mock'),('tested-source.zip',b'source')]:
            (self.root/name).write_bytes(body)
        self.q=dict(binary_sha256=sha(self.root/'gateway.exe'),mock_binary_sha256=sha(self.root/'mock-backend.exe'),source_zip_sha256=sha(self.root/'tested-source.zip'))
        self.save('QUALIFIED.json',self.q)
        self.result=dict(functional_gate_passed=True,all_expected_suites_passed=True,SDK_13_passed=True,exit_code=0,all_resource_handles_terminal=True,source_zip_sha256=self.q['source_zip_sha256'],binaries={'gateway.exe':self.q['binary_sha256'],'mock-backend.exe':self.q['mock_binary_sha256']})
    def save(self,name,value):
        (self.root/name).write_text(json.dumps(value),encoding='utf-8')
    def gate(self):
        self.save('RESULT.json',self.result)
        self.save('FUNCTIONAL-GATE.json',dict(receipt=str(self.root/'RESULT.json'),receipt_sha256=sha(self.root/'RESULT.json')))
    def test_pending_gate_prevents_launch(self):
        with self.assertRaises(FileNotFoundError):qualified_inputs(self.root)
    def test_matching_gate_binds_both_executables(self):
        self.gate();_,gateway,_,mock=qualified_inputs(self.root)
        self.assertEqual((gateway.name,mock.name),('gateway.exe','mock-backend.exe'))
    def test_stale_mock_is_rejected(self):
        self.gate();(self.root/'mock-backend.exe').write_bytes(b'old mock')
        with self.assertRaisesRegex(AssertionError,'Mock drift'):qualified_inputs(self.root)
    def test_other_mock_functional_receipt_is_rejected(self):
        self.result['binaries']['mock-backend.exe']='old';self.gate()
        with self.assertRaisesRegex(AssertionError,'Mock mismatch'):qualified_inputs(self.root)
    def test_incomplete_cleanup_is_rejected(self):
        self.result['all_resource_handles_terminal']=False;self.gate()
        with self.assertRaisesRegex(AssertionError,'cleanup failed'):qualified_inputs(self.root)
    def test_legacy_single_binary_keeps_its_existing_contract(self):
        self.q.pop('mock_binary_sha256');self.save('QUALIFIED.json',self.q)
        self.assertIsNone(qualified_inputs(self.root)[3])

if __name__=='__main__':unittest.main()
