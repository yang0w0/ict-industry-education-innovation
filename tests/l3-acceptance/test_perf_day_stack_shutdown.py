"""Pure shutdown/argv gate tests: no files, sockets, processes or HTTP."""
import copy
from pathlib import Path
import threading
from types import SimpleNamespace
import unittest
from unittest import mock

import perf_day_stack as K
from perf_day_sources import SourceError


def ack():
    return dict(msg="semantic_shutdown_drained", http_drained=True, worker_joined=True,
        fanout_cleanup_after_http=True, forced_cancel=False, queued_tasks_at_request=1024,
        active_work_at_request=1, pending_semantic_tasks=1024, active_work_after_join=0,
        drain_budget_ms=8000, elapsed_ms=12.5)


class SemanticShutdownStackTests(unittest.TestCase):
    def test_only_explicit8_adds_frozen_gateway_cli(self):
        cfg = Path("owned") / "business.yaml"
        self.assertEqual(K.gateway_command("gateway.exe", cfg, 0), ["gateway.exe", "-config", str(cfg)])
        self.assertEqual(K.gateway_command("gateway.exe", cfg, 8),
            ["gateway.exe", "-config", str(cfg), "-semantic-shutdown-drain", "8s"])
        for value in (None, True, False, 1, 7, 9, 8.0, "8", "8s"):
            with self.subTest(value=value), self.assertRaises(SourceError):
                K.gateway_command("gateway.exe", cfg, value)

    def test_actual_group_materializes_only_declared_harness_suffix(self):
        group = K.RegisteredGroup.__new__(K.RegisteredGroup)
        group.commands = {"gateway-helper": K.gateway_command("gateway.exe", "owned-helper.yaml", 8)}
        group.env = {}
        group.diag = SimpleNamespace(lock=threading.RLock(), out=Path("owned"), register_process=mock.Mock(), event=mock.Mock())
        proc = SimpleNamespace(pid=41)
        with mock.patch.object(K.H.ProcessGroup, "spawn", autospec=True, return_value=proc) as spawn:
            self.assertIs(group.spawn("gateway-helper", ["gateway.exe", "-config", "owned-helper.yaml"]), proc)
            self.assertEqual(spawn.call_args.args[2], group.commands["gateway-helper"])
            group.diag.register_process.assert_called_once_with("gateway-helper", proc)
            event = group.diag.event.call_args.kwargs
            self.assertEqual(event["argv"][-2:], ["-semantic-shutdown-drain", "8s"])
            self.assertEqual(event["harness_requested_argv"], ["gateway.exe", "-config", "owned-helper.yaml"])
            with self.assertRaises(SourceError):
                group.spawn("gateway-helper", ["gateway.exe", "-config", "different.yaml"])
            self.assertEqual(spawn.call_count, 1)

    def test_valid_unique_ack_allows_observed_pending_backlog(self):
        row = ack()
        self.assertIs(K.validate_semantic_shutdown_ack([row], 0, 8), row)
        for elapsed in (0, 1, 8000, 1.25):
            changed = dict(row, elapsed_ms=elapsed)
            self.assertEqual(K.validate_semantic_shutdown_ack([changed], 0, 8)["pending_semantic_tasks"], 1024)

    def test_missing_duplicate_failed_exit_or_legacy_shape_rejected(self):
        cases = [([], 0), ([ack(), ack()], 0), ([ack(), {"msg": "semantic_shutdown_failed"}], 0),
                 ([ack()], 1), ([ack()], None), ([ack()], False)]
        for rows, code in cases:
            with self.subTest(rows=len(rows), code=code), self.assertRaises(SourceError):
                K.validate_semantic_shutdown_ack(rows, code, 8)
        for field in ack():
            if field == "msg":
                continue
            row = ack(); row.pop(field)
            with self.subTest(missing=field), self.assertRaises(SourceError):
                K.validate_semantic_shutdown_ack([row], 0, 8)

    def test_typed_counts_force_order_and_deadline_are_hard_gates(self):
        replacements = [("http_drained", 1), ("worker_joined", False), ("fanout_cleanup_after_http", False),
            ("forced_cancel", True), ("active_work_after_join", 1), ("active_work_after_join", False),
            ("pending_semantic_tasks", -1), ("pending_semantic_tasks", True), ("queued_tasks_at_request", None),
            ("drain_budget_ms", 8000.0), ("drain_budget_ms", 30000), ("elapsed_ms", float("nan")),
            ("elapsed_ms", float("inf")), ("elapsed_ms", True), ("elapsed_ms", "12.5"), ("elapsed_ms", 8001)]
        for field, value in replacements:
            row = ack(); row[field] = value
            with self.subTest(field=field, value=value), self.assertRaises(SourceError):
                K.validate_semantic_shutdown_ack([row], 0, 8)

    def stack(self, rows):
        stack = K.NativeStack.__new__(K.NativeStack)
        stack.shutdown_drain_seconds = 8
        stack.gateway_shutdown_receipts = {}
        stack.out = Path("owned")
        state = {"code": None}
        proc = SimpleNamespace(pid=43, poll=lambda: state["code"])
        def stop(original, label):
            self.assertIs(original, proc)
            self.assertEqual(label, "gateway-business")
            state["code"] = 0
        stack.diag = SimpleNamespace(stop=mock.Mock(side_effect=stop), fail=mock.Mock())
        stack._read_gateway_shutdown = mock.Mock(return_value=dict(rows=copy.deepcopy(rows), returncode=0))
        return stack, proc

    def test_original_stop_and_single_ack_are_cached_only_after_proof(self):
        stack, proc = self.stack([ack()])
        with mock.patch.object(K, "save_new") as save:
            proof = stack._stop_gateway(proc, "gateway-business")
            self.assertTrue(proof["valid"])
            self.assertIs(stack._stop_gateway(proc, "gateway-business"), proof)
            self.assertEqual(save.call_count, 1)
        stack.diag.stop.assert_called_once_with(proc, "gateway-business")
        stack.diag.fail.assert_not_called()
        stack._read_gateway_shutdown.assert_called_once_with(proc, "gateway-business")

    def test_bad_ack_and_output_close_failure_permanently_fail(self):
        stack, proc = self.stack([])
        with mock.patch.object(K, "save_new"):
            with self.assertRaises(RuntimeError):
                stack._stop_gateway(proc, "gateway-business")
            self.assertFalse(stack.gateway_shutdown_receipts[id(proc)]["valid"])
            with self.assertRaises(SourceError):
                stack._stop_gateway(proc, "gateway-business")
        self.assertEqual(stack.diag.fail.call_args.args[0], "gateway_semantic_shutdown_unconfirmed")
        stack, proc = self.stack([ack()])
        with mock.patch.object(K, "save_new", side_effect=OSError("synthetic output close error")):
            with self.assertRaises(OSError):
                stack._stop_gateway(proc, "gateway-business")
        self.assertEqual(stack.diag.fail.call_args.args[0], "gateway_shutdown_receipt_write_failed")
        self.assertNotIn(id(proc), stack.gateway_shutdown_receipts)


if __name__ == "__main__":
    unittest.main()
