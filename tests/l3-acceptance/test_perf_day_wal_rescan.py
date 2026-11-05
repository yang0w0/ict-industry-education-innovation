"""Window46 only: observed-zero policy; synthetic identities, no HTTP/processes."""
import copy
import json
import os
from pathlib import Path
import tempfile
import threading
import time
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import semantic_perf as P
import storage_diagnostic as D
from perf_day_stack import NativeStack


class ObservedZeroWalRescan(unittest.TestCase):
    fixture_budget_lock = threading.RLock()
    fixture_receipts = []

    def setUp(self):
        self.fixture_budget_lock.acquire()
        self.addCleanup(self.fixture_budget_lock.release)
        self.started = time.monotonic_ns()
        parent = Path(os.environ["PERF_DAY_WAL_TEST_ROOT"]).absolute()
        self.root = Path(tempfile.mkdtemp(prefix="observed-zero-", dir=parent))
        self.plan = dict(run_id="observed-zero-unit", group="wal-create", collection="owned",
                        registered_shards=["0"], qdrant_wal_open_tmp_rescan=True,
                        compact_inventory=True, finish_reserve_bytes=67108864)
        self.out = self.root / "out"
        self.out.mkdir()
        (self.out / "inventory").mkdir()
        self.wal = self.out / "runtime/qdrant-storage/collections/owned/0/wal"
        self.wal.mkdir(parents=True)
        self.d = D.Diagnostic(P, self.root, self.out, self.plan)
        self.d.collection = "owned"
        self.d.resources = lambda: {}
        self.d.save(self.out / "runtime" / D.MARKER, self.d.owner)
        self.proc = SimpleNamespace(pid=1234567, creation=111, exit=None)
        self.proc.poll = lambda: self.proc.exit
        identity = patch.object(D, "popen_creation_time", side_effect=lambda proc: (proc.creation, None))
        identity.start()
        self.addCleanup(identity.stop)
        self.current_creation = 111
        current = patch.object(D, "resource_observation", side_effect=lambda rows: dict(processes=[
            dict(label=label, pid=pid, creation_filetime=self.current_creation) for label, pid, alive in rows]))
        current.start()
        self.addCleanup(current.stop)
        self.d.register_process("qdrant-unit", self.proc)
        self.path = self.wal / "TMP-OPEN-1.tmp"
        self.path.write_bytes(b"")

    def tearDown(self):
        self.fixture_receipts.append(dict(test=self.id(), root=str(self.root),
            temporary_directory_retained_for_guard_scan=self.root.exists(),
            synthetic_process_identity=True, actual_process_count=0, actual_http_count=0,
            elapsed_under_fixture_budget_lock_ns=time.monotonic_ns() - self.started))

    def arm(self):
        self.d.begin_wal_open_tmp_create_scope()

    def missing(self):
        now = time.time_ns()
        item = dict(path=str(self.path), operation="file_allocation", kind="disappeared", errno=2,
                    winerror=2, allocation_error="open_failed_2", lstat_observed_type="regular_file",
                    lstat_nlink=1, lstat_started_unix_ns=now, lstat_finished_unix_ns=now + 1)
        row = dict(path=self.path.relative_to(self.root).as_posix(), logical_bytes=0,
                   allocated_bytes=None, attributes=32, st_nlink=1, allocation_error="open_failed_2")
        data = dict(files=[row], logical_bytes=None, allocated_bytes=None, partial_logical_bytes=123,
                    partial_allocated_bytes=None, scan_start_unix_ns=now, scan_end_unix_ns=now + 2,
                    scan_errors=["synthetic witnessed allocation disappearance"], scan_error_details=[item])
        return item, data

    def test_real_zero_file_unlink_after_lstat_persists_null_then_complete(self):
        self.arm()
        original = P.allocated_file_bytes
        removed = []
        def allocation(path):
            if path == self.path and not removed:
                path.unlink()
                removed.append(str(path))
                return None, "open_failed_2"
            return original(path)
        with patch.object(P, "allocated_file_bytes", side_effect=allocation):
            measured = self.d.sample("create_empty_collection", full=True)
        self.assertIsInstance(measured["logical_bytes"], int)
        samples = [json.loads(line) for line in (self.out / "samples.jsonl").read_text(encoding="utf-8").splitlines()]
        self.assertEqual(len(samples), 2)
        self.assertIsNone(samples[0]["logical_bytes"])
        self.assertIsNone(samples[0]["allocated_bytes"])
        self.assertEqual(samples[0]["scan_error_details"][0]["operation"], "file_allocation")
        first = D.read_inventory(self.out / self.d.result["inventories"][0]["path"])
        row = next(row for row in first["files"] if row["path"] == self.path.relative_to(self.root).as_posix())
        self.assertEqual(type(row["logical_bytes"]), int)
        self.assertEqual(row["logical_bytes"], 0)
        retry = next(json.loads(line) for line in (self.out / "events.jsonl").read_text(encoding="utf-8").splitlines()
                     if json.loads(line)["event"] == "NONATOMIC_SCAN_RETRY")
        self.assertEqual(retry["retry_kind"], "owned_observed_wal_zero_tmp")
        self.assertIn("unknown", retry["expected_layout"])
        self.assertTrue(retry["already_dispatched_server_action_may_continue"])
        self.assertIsNone(self.d.first_failure)
        self.d.end_wal_open_tmp_create_scope(False)

    def test_default_false_and_nonbool_are_rejected_without_arming(self):
        for flag in (None, 0, 1, "true", [], {}):
            with self.subTest(flag=flag), self.assertRaises(ValueError):
                D.Diagnostic(P, self.root, self.out, {**self.plan, "qdrant_wal_open_tmp_rescan": flag})
        plan = {key: value for key, value in self.plan.items() if key != "qdrant_wal_open_tmp_rescan"}
        d = D.Diagnostic(P, self.root, self.out, plan)
        self.assertIs(d.qdrant_wal_open_tmp_rescan, False)
        with self.assertRaisesRegex(RuntimeError, "disabled"):
            d.begin_wal_open_tmp_create_scope()
        item, data = self.missing()
        self.assertFalse(d.owned_wal_open_tmp_zero_disappearance(item, data))

    def test_exact_name_operation_error_and_path_matrix(self):
        self.arm()
        item, data = self.missing()
        self.assertTrue(self.d.owned_wal_open_tmp_zero_disappearance(item, data))
        variants = [dict(path=str(self.wal / name)) for name in
                    ("tmp-open-1", "tmp-open-1.tmp", "TMP-OPEN-0.tmp", "TMP-OPEN-01.tmp",
                     "TMP-OPEN-2.tmp", "TMP-OPEN-1.TMP", "TMP-OPEN-1.tmp.child")]
        variants += [dict(path=str(path)) for path in
            (self.path / "child", self.wal.parent / "TMP-OPEN-1.tmp",
             self.wal.parents[1] / "1/wal/TMP-OPEN-1.tmp",
             self.wal.parents[2] / "other/0/wal/TMP-OPEN-1.tmp",
             self.root / "TMP-OPEN-1.tmp", self.wal / "../wal/TMP-OPEN-1.tmp")]
        variants += [dict(operation=op) for op in ("file_lstat", "directory_lstat", "directory_walk")]
        variants += [dict(errno=13), dict(errno=True), dict(winerror=5), dict(winerror=None),
                     dict(kind="permission"), dict(allocation_error="open_failed_5"),
                     dict(lstat_observed_type="directory"), dict(lstat_nlink=2),
                     dict(lstat_started_unix_ns=None), dict(lstat_finished_unix_ns=data["scan_end_unix_ns"] + 1)]
        for change in variants:
            with self.subTest(change=change):
                self.assertFalse(self.d.owned_wal_open_tmp_zero_disappearance({**item, **change}, data))
        for key in ("lstat_nlink", "lstat_observed_type", "lstat_started_unix_ns", "lstat_finished_unix_ns"):
            with self.subTest(missing=key):
                self.assertFalse(self.d.owned_wal_open_tmp_zero_disappearance({k: v for k, v in item.items() if k != key}, data))
        changed = copy.deepcopy(data)
        changed["scan_start_unix_ns"] = item["lstat_finished_unix_ns"] + 1
        self.assertFalse(self.d.owned_wal_open_tmp_zero_disappearance(item, changed))

    def test_same_scan_zero_row_and_allocation_error_are_required(self):
        self.arm()
        item, data = self.missing()
        for change in (dict(logical_bytes=1), dict(logical_bytes=False), dict(logical_bytes=None),
                       dict(st_nlink=2), dict(st_nlink=True), dict(allocated_bytes=0),
                       dict(allocation_error="open_failed_3"), dict(attributes=32 | 0x400), dict(attributes=None),
                       dict(path="other/TMP-OPEN-1.tmp")):
            changed = copy.deepcopy(data)
            changed["files"][0].update(change)
            with self.subTest(change=change):
                self.assertFalse(self.d.owned_wal_open_tmp_zero_disappearance(item, changed))
        for rows in ([], data["files"] * 2):
            self.assertFalse(self.d.owned_wal_open_tmp_zero_disappearance(item, {**data, "files": rows}))
        third = copy.deepcopy(data)
        third["files"][0]["allocation_error"] = "open_failed_3"
        self.assertTrue(self.d.owned_wal_open_tmp_zero_disappearance({**item, "winerror": 3, "allocation_error": "open_failed_3"}, third))

    def test_live_original_actor_owner_and_stable_parents_are_required(self):
        self.arm()
        item, data = self.missing()
        self.proc.creation = 222
        self.assertFalse(self.d.owned_wal_open_tmp_zero_disappearance(item, data))
        self.proc.creation = 111
        self.current_creation = 222
        self.assertFalse(self.d.owned_wal_open_tmp_zero_disappearance(item, data))
        self.current_creation = 111
        self.proc.exit = 0
        self.assertFalse(self.d.owned_wal_open_tmp_zero_disappearance(item, data))
        self.proc.exit = None
        self.d.save(self.out / "runtime" / D.MARKER, {"unknown": "owner"})
        self.assertFalse(self.d.owned_wal_open_tmp_zero_disappearance(item, data))
        self.d.save(self.out / "runtime" / D.MARKER, self.d.owner)
        self.assertTrue(self.d.owned_wal_open_tmp_zero_disappearance(item, data))
        self.path.unlink()
        prior = self.wal.with_name("wal-prior")
        self.wal.rename(prior)
        self.wal.mkdir()
        self.assertFalse(self.d.owned_wal_open_tmp_zero_disappearance(item, data))

    def test_arm_refuses_business_instances_multiple_qdrant_and_reuse(self):
        for label in ("gateway-helper", "gateway-business", "loadgen", "client-source"):
            other = SimpleNamespace(pid=7654321, poll=lambda: None)
            self.d.procs.append((label, other))
            with self.subTest(label=label), self.assertRaisesRegex(RuntimeError, "pre-business"):
                self.arm()
            self.d.procs.pop()
        self.d.procs.append(("qdrant-extra", SimpleNamespace(pid=2, poll=lambda: None)))
        with self.assertRaisesRegex(RuntimeError, "one original"):
            self.arm()
        self.d.procs.pop()
        self.arm()
        self.d.end_wal_open_tmp_create_scope(False)
        with self.assertRaisesRegex(RuntimeError, "already used"):
            self.arm()

    def test_reparse_and_actual_hardlink_are_refused(self):
        self.arm()
        item, data = self.missing()
        target = self.root / "ordinary-target"
        target.write_bytes(b"")
        self.path.unlink()
        os.link(target, self.path)
        try:
            self.assertEqual(self.path.stat().st_nlink, 2)
            self.assertFalse(self.d.owned_wal_open_tmp_zero_disappearance(item, data))
        finally:
            self.path.unlink()
        self.assertEqual(target.stat().st_nlink, 1)
        self.path.write_bytes(b"")
        original = D.reject_links
        def reparse(path):
            if path == self.wal:
                raise RuntimeError("synthetic reparse parent")
            return original(path)
        with patch.object(D, "reject_links", side_effect=reparse):
            self.assertFalse(self.d.owned_wal_open_tmp_zero_disappearance(item, data))
        # The reparse case is synthetic; no claim that this test made a junction.

    def test_persistent_missing_mixed_unknown_and_scan_time_limit_still_stop(self):
        self.arm()
        item, data = self.missing()
        for mode, expected in (("persistent", 8), ("mixed", 1), ("permission", 1), ("slow_io", 1)):
            missing = copy.deepcopy(data)
            if mode == "mixed":
                missing["scan_error_details"].append({**item, "path": str(self.wal / "unknown")})
            if mode == "permission":
                missing["scan_error_details"][0].update(errno=13, winerror=5, allocation_error="open_failed_5")
            clock = iter((100., 102.)) if mode == "slow_io" else None
            with self.subTest(mode=mode), patch.object(P, "storage_inventory", side_effect=lambda *args: copy.deepcopy(missing)) as scans, \
                    patch.object(self.d.finished, "wait") as waits, \
                    patch.object(D.time, "monotonic", side_effect=(lambda: next(clock)) if clock else lambda: 100.):
                with self.assertRaisesRegex(RuntimeError, "incomplete whole-root"):
                    self.d.sample("create_empty_collection")
            self.assertEqual(scans.call_count, expected)
            self.assertEqual(waits.call_count, expected - 1)
            if expected > 1:
                self.assertTrue(all(call.args == (.25,) for call in waits.call_args_list))
        self.assertIsNone(self.d.maximum)
        self.d.fail("monitor_exception", "original missing sample")
        before = copy.deepcopy(self.d.first_failure)
        self.d.end_wal_open_tmp_create_scope(False)
        self.d.fail("later_failure", {})
        self.assertEqual(self.d.first_failure, before)

    def test_partial_at_either_line_permanently_stops_before_retry(self):
        self.arm()
        for value in (D.EARLY_STOP, D.HARD_LIMIT):
            item, data = self.missing()
            data["partial_logical_bytes"] = value
            with self.subTest(partial=value), patch.object(P, "storage_inventory", return_value=data) as scans, \
                    patch.object(self.d.finished, "wait") as waits:
                with self.assertRaisesRegex(RuntimeError, "partial file sum"):
                    self.d.sample("create_empty_collection")
            self.assertEqual(scans.call_count, 1)
            waits.assert_not_called()
            self.assertEqual(self.d.first_failure["reason"], "incomplete_scan_partial_limit_observation")
            self.assertFalse(self.d.first_failure["detail"]["actual_instantaneous_hard_crossing_proven"])
        self.assertIsNone(self.d.maximum)
        self.d.end_wal_open_tmp_create_scope(False)

    def test_scope_requires_complete_action_aftercheck_and_always_clears(self):
        self.arm()
        with self.assertRaisesRegex(RuntimeError, "aftercheck"):
            self.d.end_wal_open_tmp_create_scope(True)
        self.assertIsNone(self.d.wal_open_tmp_create_scope)
        self.assertEqual(self.d.first_failure["reason"], "wal_create_scope_aftercheck_unconfirmed")

    def test_scope_survives_real_action_aftercheck_then_closes(self):
        self.arm()
        self.assertEqual(self.d.action("create_empty_collection", 1024, lambda: "created"), "created")
        self.assertIsNotNone(self.d.wal_open_tmp_create_scope)
        self.d.end_wal_open_tmp_create_scope(True)
        self.assertIsNone(self.d.wal_open_tmp_create_scope)
        self.assertFalse(self.d.owned_wal_open_tmp_zero_disappearance(*self.missing()))

    def test_stack_scope_wraps_aftercheck_and_failed_create_closes_false(self):
        for flag, stage, failing, expected in ((False, "create_empty_collection", False, []),
                (True, "source", False, []), (True, "create_empty_collection", False, [True]),
                (True, "create_empty_collection", True, [False])):
            calls = []
            def action(name, estimate, callback, *, full):
                calls.append(("action", name, full))
                if failing:
                    raise RuntimeError("synthetic aftercheck failed")
                value = callback()
                calls.append(("complete_aftercheck", name))
                return value
            diag = SimpleNamespace(action=action,
                begin_wal_open_tmp_create_scope=lambda: calls.append(("arm",)),
                end_wal_open_tmp_create_scope=lambda complete: calls.append(("end", complete)),
                fail=lambda *args: calls.append(("failed",)))
            stack = NativeStack.__new__(NativeStack)
            stack.prepared = {}; stack.actions = []; stack.diag = diag
            stack.plan = dict(estimates={"create": 1024}, qdrant_wal_open_tmp_rescan=flag)
            stack.resource_floor = lambda name: calls.append(("floor",))
            with self.subTest(flag=flag, stage=stage, failing=failing):
                if failing:
                    with self.assertRaisesRegex(RuntimeError, "aftercheck"):
                        stack._action(stage, "create", lambda: "done")
                else:
                    self.assertEqual(stack._action(stage, "create", lambda: "done"), "done")
                self.assertEqual([call[1] for call in calls if call[0] == "end"], expected)
                if expected:
                    self.assertEqual(calls[0], ("arm",))
                    self.assertEqual(calls[-1], ("end", expected[0]))
                    self.assertTrue(next(call for call in calls if call[0] == "action")[2])


if __name__ == "__main__":
    unittest.main()
