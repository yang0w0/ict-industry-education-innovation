"""Independent v2 regressions from v1 real-plugin false-accept proofs; no native load."""
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest
from unittest.mock import patch

import record_end_observation_gate_v2 as gate

BASE=Path(__file__).resolve().parent
BUNDLE=BASE/'native-record-end-observer-v1'
FIXTURES=BASE/'record-end-gate-v2-independent-fixtures'

class IndependentV2Gate(unittest.TestCase):
    def setUp(self):
        FIXTURES.mkdir(exist_ok=True)
        self.root=Path(tempfile.mkdtemp(prefix='case-',dir=FIXTURES)).resolve(strict=True)
        self.evidence=self.root/'observer'
        shutil.copytree(BUNDLE/'interop-fixture/artifacts/native-record-end-v1',self.evidence)
        self.expected={r['client_uuid']:r['start_perf_ns'] for r in json.loads((BUNDLE/'interop-fixture/expected.json').read_text(encoding='utf-8'))['expected']}
        self.pid=json.loads((self.evidence/'registry.json').read_text())['writers'][0]['pid']
        self.status=self.evidence/f'native-end-{self.pid}.status.json'
        self.rows=self.evidence/f'native-end-{self.pid}.jsonl'
        self.junctions=[]

    def tearDown(self):
        for p in self.junctions:
            if p.is_junction():p.rmdir()
        absolute,boundary=self.root.resolve(strict=True),FIXTURES.resolve(strict=True)
        if absolute==boundary or not absolute.is_relative_to(boundary):raise RuntimeError('Refuse external fixture cleanup')
        shutil.rmtree(absolute)

    def verify(self):return gate.verify(self.evidence,self.expected,expected_count=2)
    def assert_reject(self):
        try:r=self.verify()
        except (ValueError,FileNotFoundError,OSError):return
        self.assertFalse(r['passed']);self.assertIsNone(r['Gamma_read_marker_total_ns'])
        self.assertIsNone(r['observed_read_marker_concurrency'])
    def rewrite_rows(self,rows):
        raw=''.join(json.dumps(x)+'\n' for x in rows).encode('utf-8');self.rows.write_bytes(raw)
        status=json.loads(self.status.read_text());status['bytes_written']=len(raw);status['records_written']=status['records_seen']=len(rows)
        self.status.write_text(json.dumps(status),encoding='utf-8')

    def test_actual_official_plugin_interop_preserves_scope_and_exact_set(self):
        r=self.verify()
        self.assertTrue(r['passed']);self.assertEqual(r['Gamma_read_marker_total_ns'],600)
        self.assertEqual(r['Gamma_read_marker_mean_ns'],300)
        self.assertEqual(r['observed_read_marker_concurrency']['peak'],2)
        self.assertEqual(r['observed_read_marker_concurrency']['mean'],2)
        self.assertIsNone(r['full_HTTP_call_return_Gamma']);self.assertFalse(r['performance_or_formal_acceptance'])
        self.assertTrue(r['requires_closed_native_processes_and_source_freeze_in_parent_controller'])

    def test_real_registry_change_after_parsing_before_digest_rejects(self):
        path=self.evidence/'registry.json';original=gate.json.loads;fired=[]
        def loads(raw,*a,**kw):
            obj=original(raw,*a,**kw)
            if isinstance(obj,dict) and obj.get('schema')=='native_end_registry_v1' and not fired:
                fired.append(True);bad=dict(obj);bad['valid']=False;path.write_text(json.dumps(bad),encoding='utf-8')
            return obj
        with patch.object(gate.json,'loads',side_effect=loads):
            with self.assertRaisesRegex(ValueError,'changed during'):self.verify()
        self.assertEqual(len(fired),1)

    def test_real_status_change_after_parsing_before_digest_rejects(self):
        original=gate.json.loads;fired=[]
        def loads(raw,*a,**kw):
            obj=original(raw,*a,**kw)
            if isinstance(obj,dict) and obj.get('schema')=='native_end_status_v1' and not fired:
                fired.append(True);bad=dict(obj);bad['closed']=False;bad['accepted']=False;self.status.write_text(json.dumps(bad),encoding='utf-8')
            return obj
        with patch.object(gate.json,'loads',side_effect=loads):
            with self.assertRaisesRegex(ValueError,'changed during'):self.verify()
        self.assertEqual(len(fired),1)

    def test_actual_stream_bytes_digest_not_preparse_path_hash(self):
        valid=self.rows.read_bytes();bad=valid.replace(b'"status":200',b'"status":500')
        self.assertEqual(len(valid),len(bad));self.assertNotEqual(valid,bad)
        original=gate.json.loads;fired=[]
        def loads(raw,*a,**kw):
            obj=original(raw,*a,**kw)
            if isinstance(obj,dict) and obj.get('client_uuid') and not fired:
                fired.append(True);self.rows.write_bytes(bad)
            return obj
        with patch.object(gate.json,'loads',side_effect=loads):
            with self.assertRaisesRegex(ValueError,'changed during'):self.verify()
        self.assertEqual(len(fired),1)

    def test_v1_badrow_ABA_sha_wrapper_cannot_turn_parse_into_success(self):
        valid=self.rows.read_bytes();bad=valid.replace(b'"status":200',b'"status":500');self.rows.write_bytes(bad)
        original=gate.sha;fired=[]
        def sha(path):
            if Path(path)==self.rows:
                if not fired:
                    fired.append(True);digest=original(path);self.rows.write_bytes(valid);return digest
                self.rows.write_bytes(bad)
            return original(path)
        with patch.object(gate,'sha',side_effect=sha):self.assert_reject()
        self.assertEqual(len(fired),1)

    def test_pending_unregistered_status_and_unexpected_file_reject(self):
        for name in (self.status.name+'.pending','native-end-999999.status.json','note.txt'):
            p=self.evidence/name;p.write_text('{}',encoding='ascii')
            try:self.assert_reject()
            finally:p.unlink()

    def test_strict_status_pid_caps_v_and_counter_types(self):
        status=json.loads(self.status.read_text())
        for field,value in (('pid',float(self.pid)),('records_seen',2.0),('records_written',True)):
            bad=dict(status);bad[field]=value;self.status.write_text(json.dumps(bad),encoding='utf-8')
            self.assert_reject()
        bad=dict(status);bad['caps']={**status['caps'],'writers':4.0};self.status.write_text(json.dumps(bad),encoding='utf-8');self.assert_reject()
        self.status.write_text(json.dumps(status),encoding='utf-8')
        rows=[json.loads(x) for x in self.rows.read_text().splitlines()]
        for field,value in (('status',200.0),('v',True),('consumer_sse_loop_finished_perf_ns',None),('last_content_perf_ns',-1)):
            changed=[dict(x) for x in rows];changed[0][field]=value;self.rewrite_rows(changed);self.assert_reject()

    def test_native_uuid_start_not_session_label_controls_population(self):
        rows=[json.loads(x) for x in self.rows.read_text().splitlines()]
        changed=[dict(x) for x in rows];changed[0]['request_client_uuid']='another';self.rewrite_rows(changed);self.assert_reject()
        changed=[dict(x) for x in rows];changed[1]['client_uuid']=changed[0]['client_uuid'];changed[1]['request_client_uuid']=changed[0]['client_uuid']
        self.rewrite_rows(changed);self.assert_reject()

    def test_real_junction_root_alias_and_row_alias_reject(self):
        alias=self.root/'alias'
        subprocess.run(['cmd.exe','/d','/c','mklink','/J',str(alias),str(self.evidence)],capture_output=True,check=True)
        self.junctions.append(alias)
        with self.assertRaisesRegex(ValueError,'reparse'):gate.verify(alias,self.expected,expected_count=2)
        self.rows.rename(self.root/'row-backup.jsonl')
        self.rows.mkdir()
        self.assert_reject()

if __name__=='__main__':unittest.main(verbosity=2)
