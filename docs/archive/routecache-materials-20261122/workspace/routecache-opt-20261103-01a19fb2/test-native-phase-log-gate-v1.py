"""No HTTP/services. Actual native formatter and fail-closed capture-component checks."""
from pathlib import Path
import hashlib
import json
import shutil
import tempfile
import unittest
from aiperf.common.models import CreditPhaseStats
from aiperf.timing.phase.runner import PhaseRunner
import native_phase_log_gate_v1 as gate

BASE = Path(__file__).resolve().parent


def messages(cap=4, issued=3, duration=60, cancelled=0):
    end = 61_100_000_000 if duration else 2_000_000_000
    stats = CreditPhaseStats(phase='profiling', phase_index=0, profiling_index=0, phase_name='profiling', phase_kind='profiling',
        start_ns=1_000_000_000, sent_end_ns=end-100_000_000, requests_end_ns=end,
        total_expected_requests=cap, expected_duration_sec=duration, requests_sent=issued,
        requests_completed=issued-cancelled, requests_cancelled=cancelled, request_errors=0,
        final_requests_sent=issued, final_requests_completed=issued-cancelled,
        final_requests_cancelled=cancelled, final_request_errors=0,
        sent_sessions=issued, completed_sessions=issued, final_sent_sessions=issued,
        final_completed_sessions=issued, final_cancelled_sessions=0, timeout_triggered=duration is not None)
    obj = PhaseRunner.__new__(PhaseRunner)
    return [obj._format_phase_started(stats), obj._format_phase_sending_complete(stats), obj._format_phase_complete(stats)]


class GateTests(unittest.TestCase):
    def setUp(self):
        self.parent = BASE/'phase-gate-fixtures'; self.parent.mkdir(exist_ok=True)
        gate.no_reparse(self.parent)
        self.root = Path(tempfile.mkdtemp(prefix='phase-', dir=self.parent)).resolve()
        self.addCleanup(self.cleanup)
        self.path = self.root/'phase-log-123-456.jsonl'
        self.status_path = self.path.with_suffix('.status.json')
        self.status = {'v':1, 'pid':123, 'create_time':1.5, 'creation_filetime':456,
            'records_seen':3, 'records_written':3, 'bytes_written':0, 'errors':[],
            'ready_for_parent_closed_gate':True, 'factory_is_current':True, 'overhead_ns_sum':0,
            'overhead_ns_max':0, 'caps':dict(gate.CAPS)}
        self.write(messages())

    def cleanup(self):
        assert self.root.is_relative_to(self.parent.resolve()) and self.root.parent == self.parent.resolve()
        assert self.root.name.startswith('phase-') and self.root != BASE
        shutil.rmtree(self.root)

    def write(self, msgs):
        values = [{'v':1, 'pid':123, 'create_time':1.5, 'creation_filetime':456, 'logger':'PhaseRunner',
                   'levelno':25, 'seq':i, 'msg':m, 'event':gate.EVENTS[i-1]} for i,m in enumerate(msgs,1)]
        self.path.write_text(''.join(json.dumps(r)+'\n' for r in values), encoding='utf-8')
        self.status['bytes_written'] = self.path.stat().st_size
        self.status_path.write_text(json.dumps(self.status), encoding='utf-8')

    def check(self, **kwargs):
        return gate.parse_capture(self.root, [(123,1.5)], cap=kwargs.pop('cap',4), **kwargs)

    def test_actual_timed_formatter_and_unchanged_inputs(self):
        before = {p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in self.root.iterdir()}
        result = self.check()
        self.assertTrue(result['passed'], result['failures'])
        self.assertEqual((result['native_counters']['issued'], result['native_counters']['cancelled']), (3,0))
        self.assertEqual(before, {p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in self.root.iterdir()})

    def test_actual_fixed_count_functional_formatter(self):
        self.write(messages(cap=8,issued=8,duration=None))
        result = self.check(cap=8,duration=None)
        self.assertTrue(result['passed'], result['failures'])
        self.assertIsNone(result['native_counters']['duration_seconds'])
        self.assertFalse(self.check(cap=8)['passed'])

    def test_missing_duplicate_fragment_or_cancel_never_recovers(self):
        source = messages()
        for values in (source[:2], [source[0],source[1],source[1]],
                       source[:2]+[' completed=3, cancelled=0 | elapsed=60.1s'], messages(cancelled=1)):
            self.write(values)
            self.assertFalse(self.check()['passed'])

    def test_status_identity_replaced_factory_cap_and_io_errors_rejected(self):
        original = dict(self.status)
        for field,value in (('v',True),('pid',999),('creation_filetime',789),('create_time',2.5),
                            ('records_seen',4),('records_written',2),('bytes_written',0),
                            ('factory_is_current',False),('ready_for_parent_closed_gate',False),
                            ('errors',['injected I/O failure'])):
            self.status = dict(original); self.status[field] = value
            self.status_path.write_text(json.dumps(self.status),encoding='utf-8')
            with self.subTest(field=field): self.assertFalse(self.check()['passed'])

    def test_partial_extra_and_oversize_rejected(self):
        original = self.path.read_bytes()
        self.path.write_bytes(original[:-1]); self.assertFalse(self.check()['passed'])
        self.path.write_bytes(original)
        extra = self.root/'unknown.pending'; extra.write_bytes(b'')
        self.assertFalse(self.check()['passed']); extra.unlink()
        self.write(messages()[:2]+['X'*8192]); self.assertFalse(self.check()['passed'])

    def test_embedded_events_and_boolean_row_creation_time_rejected(self):
        source = messages()
        for first in ('\n'.join(source), ' '.join(source)):
            self.write([first, 'unrelated', 'unrelated'])
            self.assertFalse(self.check()['passed'])
        self.write(source)
        rows = [json.loads(v) for v in self.path.read_text().splitlines()]
        self.status['create_time'] = 1.0
        for row in rows:
            row['create_time'] = True
        self.path.write_text(''.join(json.dumps(r)+'\n' for r in rows),encoding='utf-8')
        self.status['bytes_written'] = self.path.stat().st_size
        self.status_path.write_text(json.dumps(self.status),encoding='utf-8')
        self.assertFalse(gate.parse_capture(self.root,[(123,1.0)],cap=4)['passed'])


if __name__ == '__main__':
    unittest.main(verbosity=2)
