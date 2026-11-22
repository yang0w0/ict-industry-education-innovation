"""Counterexamples for observation contracts; no service/Go/load needed."""
import json
from pathlib import Path
import tempfile
import unittest
from health_ledger_v2 import drain_from_log,strict_stop
from local_compare import rows

ROOT=Path(__file__).resolve().parents[1]
class DrainObservationContract(unittest.TestCase):
    def ack(self):
        return dict(msg='semantic_shutdown_drained',worker_joined=True,http_drained=True,
            fanout_cleanup_after_http=True,forced_cancel=False,active_work_after_join=0,
            pending_semantic_tasks=0,queued_tasks_at_request=2,active_work_at_request=1,
            drain_budget_ms=8000,elapsed_ms=10)
    def test_backlog_nonzero_and_fake_counter_never_pass(self):
        self.assertTrue(strict_stop(self.ack()))
        self.assertFalse(strict_stop(dict(self.ack(),pending_semantic_tasks=1)))
        self.assertFalse(strict_stop(dict(self.ack(),pending_semantic_tasks=False)))
        self.assertIsNone(strict_stop(None))
    def test_duplicate_ack_is_not_terminal_evidence(self):
        with tempfile.TemporaryDirectory(dir=ROOT/'runtime/temp') as temp:
            p=Path(temp)/'gateway.log';p.write_text(json.dumps(self.ack())+'\n'+json.dumps(self.ack())+'\n',encoding='utf-8')
            value,_,count=drain_from_log(p);self.assertIsNone(value);self.assertEqual(count,2)
    def test_only_known_console_banner_can_be_skipped(self):
        with tempfile.TemporaryDirectory(dir=ROOT/'runtime/temp') as temp:
            p=Path(temp)/'gateway.log';p.write_text('[startup] config: own.json\n{"msg":"request"}\n',encoding='utf-8')
            self.assertEqual(list(rows(p)),[dict(msg='request')])
            native=Path(temp)/'profile_export.jsonl';native.write_text('{broken\n',encoding='utf-8')
            with self.assertRaises(json.JSONDecodeError):list(rows(native))
if __name__=='__main__':unittest.main()
