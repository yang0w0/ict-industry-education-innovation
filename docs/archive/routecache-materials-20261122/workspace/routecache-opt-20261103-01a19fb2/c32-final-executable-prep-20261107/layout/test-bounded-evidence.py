"""Small own fixtures remain on disk; no cleanup, service or native call."""
from pathlib import Path
import json
import os
import unittest
from bounded_evidence import FixedSlots, HEADER

HERE = Path(__file__).resolve().parent
FIXTURE = HERE/'slot-fixtures-run02'


class FixedEvidenceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):FIXTURE.mkdir(exist_ok=False)
    def slots(self,name,count=1):
        result=FixedSlots(FIXTURE/name,count=count,slot_bytes=4096)
        result.create();return result
    def test_commit_is_fixed_length_and_write_once(self):
        slots=self.slots('roundtrip');original=slots.path(0).stat().st_size
        self.assertEqual(slots.write_once(0,{'error':'实际失败','cancelled':True}),{'error':'实际失败','cancelled':True})
        self.assertEqual(slots.path(0).stat().st_size,original)
        with self.assertRaises(RuntimeError):slots.write_once(0,{'replacement':True})
    def test_oversize_preserves_unused_slot(self):
        slots=self.slots('overflow');before=slots.path(0).read_bytes()
        with self.assertRaises(ValueError):slots.write_once(0,{'large':'x'*4096})
        self.assertEqual(slots.path(0).read_bytes(),before)
    def test_uncommitted_payload_remains_failed_no_retry(self):
        slots=self.slots('partial')
        with slots.path(0).open('r+b') as stream:stream.seek(HEADER.size);stream.write(b'partial');stream.flush();os.fsync(stream.fileno())
        before=slots.path(0).read_bytes()
        with self.assertRaises(RuntimeError):slots.write_once(0,{'retry':True})
        with self.assertRaises(RuntimeError):slots.read(0)
        self.assertEqual(slots.path(0).read_bytes(),before)
    def test_committed_corruption_is_detected(self):
        slots=self.slots('corrupt');slots.write_once(0,{'ok':True})
        with slots.path(0).open('r+b') as stream:stream.seek(HEADER.size);stream.write(b'!')
        with self.assertRaises(RuntimeError):slots.read(0)
    def test_limits_reject_additional_or_larger_slots(self):
        for count,size in ((5,4096),(1,256*1024+1),(1,HEADER.size)):
            with self.subTest(count=count,size=size):
                with self.assertRaises(ValueError):FixedSlots(FIXTURE/'invalid',count=count,slot_bytes=size)


if __name__=='__main__':unittest.main(verbosity=2)
