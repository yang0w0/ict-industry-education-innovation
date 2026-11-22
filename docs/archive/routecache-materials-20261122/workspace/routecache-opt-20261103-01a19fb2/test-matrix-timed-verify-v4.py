"""Exercise unchanged whole-population rules behind the separately tested native phase gate."""
import copy
import hashlib
from unittest.mock import patch
import unittest
import test_matrix_timed_verify_v1 as fixtures
from test_native_phase_log_gate_v1 import messages
import native_phase_log_gate_v1 as phase
import matrix_timed_verify_v4 as current


class V4Population(fixtures.ClosedPopulation):
    def setUp(self):
        super().setUp()
        msgs = messages()
        self.phase_proof = {'passed':True, 'native_counters':phase.counters(msgs,4,60),
                            'messages':msgs, 'source_artifact_sha256':{}}

    def verify(self, **kwargs):
        with patch.object(current.phase_gate, 'verify', return_value=copy.deepcopy(self.phase_proof)):
            return current.verify(self.batch,self.root/'labels.jsonl',cap=4,concurrency=1,
                                  arm=kwargs.get('arm','baseline'),protocol=self.root/'protocol.json')

    def test_phase_capture_mandatory_no_success_HTTP_fallback(self):
        self.phase_proof = {'passed':False,'failures':['missing complete native LogRecord']}
        result = self.verify()
        self.assertFalse(result['passed']); self.assertIsNone(result['issued_count'])
        self.assertTrue(any('native phase LogRecord' in v for v in result['issues']))

    def test_shared_log_corruption_does_not_replace_direct_phase_proof(self):
        path=self.batch/'artifacts/logs/aiperf.log'; path.parent.mkdir(exist_ok=True)
        path.write_bytes(b' completed=3, cancelled=0 | elapsed=60.1s\n')
        result=self.verify()
        self.assertTrue(result['passed'],result['issues'])
        self.assertEqual(result['issued_count'],3)
        self.assertIn('LogRecord.msg',result['native_NOTICE_source']['source'])

    def test_cancelled_native_credit_still_rejects_successful_HTTP(self):
        self.phase_proof['native_counters']['cancelled']=1
        self.assertFalse(self.verify()['passed'])

    def test_phase_artifact_mutation_during_full_record_verification_rejected(self):
        path=self.root/'synthetic-capture-source.jsonl';path.write_bytes(b'original')
        self.phase_proof['source_artifact_sha256']={str(path):hashlib.sha256(path.read_bytes()).hexdigest()}
        previous=current.prior.rows
        def mutate_after_phase_gate(source):
            if 'profile_export_raw' in str(source):path.write_bytes(b'changed')
            return previous(source)
        with patch.object(current.prior,'rows',side_effect=mutate_after_phase_gate):
            result=self.verify()
        self.assertFalse(result['passed'])
        self.assertIn('native_phase_capture_changed_during_verification',result['issues'])


def load_tests(loader, tests, pattern):
    selected = ['test_three_actual_four_master_odd_tail_unused1_valid',
                'test_raw_error_retained_in_whole_population',
                'test_duplicate_missing_gap_and_bool_ordinal_fail',
                'test_missing_body_times_not_zero_filled',
                'test_phase_capture_mandatory_no_success_HTTP_fallback',
                'test_shared_log_corruption_does_not_replace_direct_phase_proof',
                'test_cancelled_native_credit_still_rejects_successful_HTTP',
                'test_phase_artifact_mutation_during_full_record_verification_rejected']
    return unittest.TestSuite(V4Population(name) for name in selected)


if __name__ == '__main__':
    unittest.main(verbosity=2)
