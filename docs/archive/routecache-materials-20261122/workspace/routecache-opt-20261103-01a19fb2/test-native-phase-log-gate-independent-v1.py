"""Independent no-HTTP phase-capture boundary checks, task-owned tiny fixtures."""
import json
from pathlib import Path
import shutil
import tempfile
import unittest
from unittest.mock import patch
import native_phase_log_gate_v1 as gate
from test_native_phase_log_gate_v1 import messages
from archive_replace import reject_reparse

BASE=Path(__file__).resolve().parent

class Component(unittest.TestCase):
    def setUp(self):
        self.parent=BASE/'phase-log-independent-fixtures'
        self.parent.mkdir(exist_ok=True)
        reject_reparse(self.parent)
        self.root=Path(tempfile.mkdtemp(prefix='component-',dir=self.parent)).resolve()
        self.addCleanup(self.cleanup)
        self.pid=123
        self.created=1.0
        self.birth=456
        self.path=self.root/'phase-log-123-456.jsonl'
        self.status=self.path.with_suffix('.status.json')
        self.native=messages()
        self.records=[{'v':1,'pid':self.pid,'create_time':self.created,'creation_filetime':self.birth,
                       'seq':i,'event':gate.EVENTS[i-1],'logger':'PhaseRunner','levelno':25,'msg':msg}
                      for i,msg in enumerate(self.native,1)]
        self.flush()

    def cleanup(self):
        root,parent=self.root.resolve(),self.parent.resolve()
        if root==parent or root.parent!=parent or not parent.is_relative_to(BASE.resolve()):
            raise RuntimeError('Refuse unsafe independent fixture deletion')
        reject_reparse(root)
        shutil.rmtree(root)

    def flush(self):
        raw=''.join(json.dumps(x)+'\n' for x in self.records).encode()
        self.path.write_bytes(raw)
        self.status.write_text(json.dumps({'v':1,'pid':self.pid,'create_time':self.created,
            'creation_filetime':self.birth,'records_seen':3,'records_written':3,'bytes_written':len(raw),
            'errors':[],'ready_for_parent_closed_gate':True,'factory_is_current':True,
            'overhead_ns_sum':4,'overhead_ns_max':2,'caps':gate.CAPS}),encoding='utf-8')

    def parse(self,allowed=None):
        return gate.parse_capture(self.root,[(123,1.0)] if allowed is None else allowed,cap=4,duration=60)

    def test_real_native_formatter_positive(self):
        self.assertTrue(self.parse()['passed'])

    def test_three_native_events_cannot_be_hidden_in_one_record(self):
        self.records[0]['msg']='\n'.join(self.native)
        self.records[1]['msg']='unrelated message'
        self.records[2]['msg']='unrelated message'
        self.flush()
        self.assertFalse(self.parse()['passed'])

    def test_boolean_record_creation_time_cannot_equal_numeric_status(self):
        for row in self.records:row['create_time']=True
        self.flush()
        self.assertFalse(self.parse()['passed'])

    def test_message_event_mismatch_and_duplicate_emitter_refused(self):
        self.records[1]['msg']=self.native[2]
        self.flush()
        self.assertFalse(self.parse()['passed'])
        self.records[1]['msg']=self.native[1]
        self.flush()
        extra=self.root/'phase-log-124-457.jsonl'
        extra.write_bytes(self.path.read_bytes())
        self.assertFalse(self.parse()['passed'])

    def test_unknown_identity_and_invalid_sentinel_refused(self):
        self.assertFalse(self.parse([])['passed'])
        (self.root/'phase-log-123-456.invalid').write_bytes(b'failure')
        self.assertFalse(self.parse()['passed'])

    def test_public_parent_closure_precedes_any_capture_read(self):
        with patch.object(gate.parent,'native_parent_closure',side_effect=ValueError('still active')), \
             patch.object(gate,'parse_capture',side_effect=AssertionError('read before closure')) as parse:
            with self.assertRaisesRegex(ValueError,'still active'):
                gate.verify(self.root,cap=4)
            parse.assert_not_called()

if __name__=='__main__':
    unittest.main(verbosity=2)
