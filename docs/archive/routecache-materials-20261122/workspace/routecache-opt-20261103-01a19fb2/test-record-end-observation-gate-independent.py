"""Independent v1 rejection proofs using real official-plugin native-model output."""
import json
from pathlib import Path
import shutil
import tempfile
import unittest
from unittest.mock import patch

import record_end_observation_gate as gate

BASE=Path(__file__).resolve().parent
BUNDLE=BASE/'native-record-end-observer-v1'
FIXTURES=BASE/'record-end-gate-independent-fixtures'
PROOFS=BASE/'record-end-gate-independent-v1-proofs'

class IndependentPostgate(unittest.TestCase):
    def setUp(self):
        FIXTURES.mkdir(exist_ok=True)
        self.root=Path(tempfile.mkdtemp(prefix='case-',dir=FIXTURES)).resolve(strict=True)
        self.evidence=self.root/'observer'
        shutil.copytree(BUNDLE/'interop-fixture/artifacts/native-record-end-v1',self.evidence)
        self.meta=json.loads((BUNDLE/'interop-fixture/expected.json').read_text(encoding='utf-8'))
        self.expected={r['client_uuid']:r['start_perf_ns'] for r in self.meta['expected']}
        self.pid=json.loads((self.evidence/'registry.json').read_text())['writers'][0]['pid']
        self.status=self.evidence/f'native-end-{self.pid}.status.json'
        self.rows=self.evidence/f'native-end-{self.pid}.jsonl'

    def tearDown(self):
        absolute,boundary=self.root.resolve(strict=True),FIXTURES.resolve(strict=True)
        if absolute==boundary or not absolute.is_relative_to(boundary):raise RuntimeError('Unowned fixture cleanup refused')
        shutil.rmtree(absolute)

    def verify(self):return gate.verify(self.evidence,self.expected,expected_count=2)

    def preserve(self,name,result):
        PROOFS.mkdir(exist_ok=True)
        target=PROOFS/name
        target.mkdir(exist_ok=False)
        shutil.copytree(self.evidence,target/'observer')
        (target/'result.json').write_text(json.dumps(result,indent=2),encoding='utf-8')
        (target/'expected.json').write_text(json.dumps(self.expected,indent=2),encoding='utf-8')

    def test_actual_official_plugin_native_model_interop(self):
        result=self.verify()
        self.assertTrue(result['passed'])
        self.assertEqual(result['Gamma_read_marker_total_ns'],600)
        self.assertEqual(result['Gamma_read_marker_mean_ns'],300)
        self.assertEqual(result['observed_read_marker_concurrency']['peak'],2)
        self.assertEqual(result['observed_read_marker_concurrency']['mean'],2)
        self.assertIsNone(result['full_HTTP_call_return_Gamma'])
        self.preserve('actual-official-plugin-interop',result)

    def test_counterexample_registry_changes_between_parse_and_hash_is_accepted(self):
        original=gate.sha;seen=[];path=self.evidence/'registry.json'
        def sha(p):
            if Path(p)==path and not seen:
                seen.append(True);obj=json.loads(path.read_text());obj['valid']=False
                path.write_text(json.dumps(obj),encoding='utf-8')
            return original(p)
        with patch.object(gate,'sha',side_effect=sha):result=self.verify()
        self.assertTrue(result['passed'])
        self.assertIs(json.loads(path.read_text())['valid'],False)
        self.assertEqual(result['source_artifact_sha256'][str(path)],original(path))
        self.preserve('registry-read-then-hash-false-positive',result)

    def test_counterexample_closed_status_changes_after_parse_is_accepted(self):
        original=gate.sha;seen=[]
        def sha(p):
            if Path(p)==self.status and not seen:
                seen.append(True);obj=json.loads(self.status.read_text());obj['closed']=False;obj['accepted']=False
                self.status.write_text(json.dumps(obj),encoding='utf-8')
            return original(p)
        with patch.object(gate,'sha',side_effect=sha):result=self.verify()
        self.assertTrue(result['passed'])
        self.assertIs(json.loads(self.status.read_text())['closed'],False)
        self.preserve('status-read-then-hash-false-positive',result)

    def test_counterexample_row_hash_parse_ABA_is_accepted(self):
        original=gate.sha;valid=self.rows.read_bytes();invalid=valid.replace(b'"status":200',b'"status":500')
        self.assertNotEqual(invalid,valid);self.assertEqual(len(invalid),len(valid))
        self.rows.write_bytes(invalid);seen=[]
        def sha(p):
            if Path(p)==self.rows:
                if not seen:
                    seen.append(True);digest=original(p);self.rows.write_bytes(valid);return digest
                self.rows.write_bytes(invalid)
            return original(p)
        with patch.object(gate,'sha',side_effect=sha):result=self.verify()
        self.assertTrue(result['passed'])
        self.assertTrue(all(json.loads(row)['status']==500 for row in self.rows.read_text().splitlines()))
        self.assertEqual(result['source_artifact_sha256'][str(self.rows)],original(self.rows))
        self.preserve('rows-hash-parse-ABA-false-positive',result)

    def test_counterexample_status_failure_pending_artifact_is_ignored(self):
        pending=self.status.with_name(self.status.name+'.pending');pending.write_bytes(b'failed status fsync or atomic replace')
        result=self.verify();self.assertTrue(result['passed'])
        self.preserve('pending-failure-file-ignored',result)

    def test_counterexample_float_HTTP_status_and_status_PID_are_accepted(self):
        rows=[json.loads(row) for row in self.rows.read_text().splitlines()]
        for row in rows:row['status']=200.0
        encoded=''.join(json.dumps(row)+'\n' for row in rows).encode('utf-8');self.rows.write_bytes(encoded)
        status=json.loads(self.status.read_text());status['pid']=float(self.pid);status['bytes_written']=len(encoded)
        self.status.write_text(json.dumps(status),encoding='utf-8')
        result=self.verify();self.assertTrue(result['passed'])
        self.preserve('float-status-PID-accepted',result)

if __name__=='__main__':unittest.main(verbosity=2)
