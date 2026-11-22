"""Reviewer-owned mocked lifecycle/resource tests; starts no processes."""
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch

BASE=Path(__file__).resolve().parent.parent
sys.path.insert(0,str(BASE))
import miss_diagnostic as driver
import miss_diagnostic_runner as runner

class IndependentMissController(unittest.TestCase):
    def test_before_snapshot_failure_prevents_popen_and_closes_arm(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory);stack=Mock()
            stack.snapshot.side_effect=[RuntimeError("independent before capture failed"),None]
            with patch.object(runner,"stop_benchmark",return_value=[]),patch.object(runner.subprocess,"Popen") as popen:
                with self.assertRaisesRegex(RuntimeError,"stop dispatch"):
                    runner.run_arm(stack,root,"l3",root/"inputs",{},pilot=True)
            popen.assert_not_called();stack.stop_arm.assert_called_once_with()
            window=json.loads((root/"batches/miss-l3/window.json").read_text(encoding="utf-8"))
            self.assertEqual(window["state"],"failed")
            self.assertIn("before capture failed",window["failure"])

    def test_real_runner_after_failure_is_rejected_by_native_gate(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory);inputs=root/"inputs";inputs.write_bytes(b"fixture\n")
            stack=Mock();stack.start_arm.return_value={"endpoint":"http://127.0.0.1:1/v1/chat/completions","api_key":"fixture"}
            stack.snapshot.side_effect=[None,RuntimeError("independent after capture failed")]
            process=Mock(pid=12345);process.poll.return_value=0;process.wait.return_value=0
            def fake_popen(*args,**kwargs):
                out=Path(kwargs["cwd"])
                (out/"artifacts/profile_export_aiperf.json").write_text(json.dumps({"request_count":{"avg":8192},"completed_request_count":{"avg":8192},"request_error_rate":{"avg":0},"is_complete":True,"was_cancelled":False,"error_summary":[]}),encoding="utf-8")
                return process
            with patch.object(runner,"stop_benchmark",return_value=[]),patch.object(runner.subprocess,"Popen",side_effect=fake_popen):
                result=runner.run_arm(stack,root,"l3",inputs,{},pilot=True)
            self.assertEqual(result["state"],"complete")
            self.assertEqual(result["exit_code"],0)
            self.assertIn("after capture failed",result["snapshot_failure"])
            with self.assertRaisesRegex(RuntimeError,"incomplete/failed"):
                driver.bench.native_complete(root/"batches/miss-l3",8192)
            stack.stop_arm.assert_called_once_with()

    def test_preflight_does_not_precredit_budget_or_recovery(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory)
            snap={"logical_bytes":1000,"allocated_bytes":2000,"errors":[]}
            with patch.object(driver,"verify_identity",return_value={}),patch.object(driver,"scalar_schema_bindings"),patch.object(driver,"collection_sources"),patch.object(driver,"inventory",return_value=snap),patch.object(driver.bench,"charged",return_value=29612),patch.object(driver,"check",return_value={"admitted":True}) as gate:
                result=driver.preflight(root)
            fields=gate.call_args.kwargs
            self.assertEqual(fields["projected_bytes"],2*384*1024**2)
            self.assertEqual(fields["charged_seconds"],29612)
            self.assertEqual(fields["reserved_seconds"],14640+500)
            self.assertEqual((fields["logical_bytes"],fields["allocated_bytes"]),(1000,2000))
            self.assertFalse(result["score_eligible"]);self.assertFalse(result["formal_acceptance"])
            self.assertEqual(result["prediction_bytes_per_arm"],384*1024**2)
            self.assertEqual(result["audit_finish_included_bytes"],driver.LIMITS["audit_reserve_bytes"]+driver.LIMITS["finish_reserve_bytes"])

if __name__=="__main__": unittest.main(verbosity=2)
