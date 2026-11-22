"""Real closed C1 log replay, plus reader-negative cases; no synthetic success window."""
import copy
from pathlib import Path
import unittest
from unittest.mock import patch
import matrix_timed_verify_v1 as old
import matrix_timed_verify_v2 as new

BASE=Path(__file__).resolve().parent
BATCH=BASE/'matrix-001/batches/c001-direct'
LOG=BATCH/'artifacts/logs/aiperf.log'


class ActualClosedNotice(unittest.TestCase):
    def test_actual_artifact108_v1_failure_and_v2_full_pass(self):
        before=old.strict.sha256(LOG)
        old_result=old.verify(BATCH,BASE/'matrix-001/data/c001/labels.jsonl',cap=600,concurrency=1,arm='baseline',protocol=BASE/'matrix-001/protocol-c001.json')
        self.assertFalse(old_result['passed']);self.assertEqual(old_result['issues'],['ValueError: Missing/ambiguous native profiling NOTICE events'])
        result=new.verify(BATCH,BASE/'matrix-001/data/c001/labels.jsonl',cap=600,concurrency=1,arm='baseline',protocol=BASE/'matrix-001/protocol-c001.json')
        self.assertTrue(result['passed'],result['issues']);self.assertEqual(result['issued_count'],108)
        self.assertEqual(result['actual_issued_cohorts'],{'NEW':54,'REPEAT':54});self.assertEqual(result['unused_master_count'],492)
        self.assertEqual(result['native_NOTICE_source']['sha256'],before);self.assertEqual(old.strict.sha256(LOG),before)
    def test_real_log_duplicates_or_missing_final_cannot_pass(self):
        text=LOG.read_text(encoding='utf-8');self.assertEqual(new.notices(text,600)['issued'],108)
        with self.assertRaisesRegex(ValueError,'ambiguous'):new.notices(text+text,600)
        truncated='\n'.join(line for line in text.splitlines() if ' complete | completed=' not in line)
        with self.assertRaisesRegex(ValueError,'ambiguous'):new.notices(truncated,600)
    def test_late_changed_actual_log_hash_is_invalid_without_mutation(self):
        actual=new.strict
        class Proxy:
            def __getattr__(self,name):return getattr(actual,name)
            def sha256(self,path):return '0'*64 if Path(path).resolve()==LOG.resolve() else actual.sha256(path)
        with patch.object(new,'strict',Proxy()):
            result=new.verify(BATCH,BASE/'matrix-001/data/c001/labels.jsonl',cap=600,concurrency=1,arm='baseline',protocol=BASE/'matrix-001/protocol-c001.json')
        self.assertFalse(result['passed']);self.assertTrue(any('changed during read' in i for i in result['issues']))
    def test_v1_frozen_byte_identity_unchanged(self):
        self.assertEqual(old.strict.sha256(BASE/'matrix_timed_verify_v1.py'),'876d188c74be1ca8baba3f14cfb33e780344d17adfd120e84449388fe64c226e')


if __name__=='__main__':unittest.main(verbosity=2)
