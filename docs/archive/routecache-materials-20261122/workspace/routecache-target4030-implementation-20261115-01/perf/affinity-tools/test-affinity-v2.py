"""Offline ownership regressions; no real process creation or affinity setter."""
from contextlib import contextmanager
from dataclasses import replace
import json
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest import mock

from . import affinity_v2 as affinity

OWNER = affinity.ProcessIdentity(101, 1000, 100)
ROOT = affinity.ProcessIdentity(201, 2000, OWNER.pid)
CHILD = affinity.ProcessIdentity(301, 3000, ROOT.pid)
OLD = affinity.ProcessIdentity(501, 1500, ROOT.pid)
OLD_DESCENDANT = affinity.ProcessIdentity(601, 2500, OLD.pid)


class FakeAPI:
    def __init__(self):
        self.identities = {item.pid: item for item in (OWNER, ROOT, CHILD, OLD, OLD_DESCENDANT)}
        self.limited_calls, self.open_calls, self.set_calls = [], [], []
        self.masks = {pid: 63 for pid in self.identities}
        self.deny_limited, self.deny_owned = set(), set()
        self.changed_handle_pid = None
        self.inject_on_set = False

    def process_snapshot(self):
        return {pid: item.parent_pid for pid, item in self.identities.items()}

    def limited_identity(self, pid, parent_pid):
        self.limited_calls.append(pid)
        if pid in self.deny_limited:
            raise affinity.OwnershipError("fake AccessDenied", {"pid": pid, "ppid": parent_pid,
                "requested_rights": "0x1000", "win32_error": 5, "created_filetime_100ns": None})
        return self.identities[pid]

    @contextmanager
    def opened(self, pid, writable=False):
        self.open_calls.append((pid, writable))
        if pid in self.deny_owned:
            raise affinity.AffinityError("fake owned handle OpenProcess error=5")
        yield pid

    def handle_identity(self, handle, parent_pid):
        identity = self.identities[handle]
        return replace(identity, created_filetime_100ns=identity.created_filetime_100ns + 1) if handle == self.changed_handle_pid else identity

    def affinity(self, handle):
        return self.masks[handle], 63

    def set_affinity(self, handle, mask):
        # Pure simulated setter; no Windows API or application is touched.
        self.set_calls.append((handle, mask))
        self.masks[handle] = mask
        if self.inject_on_set:
            self.identities[701] = affinity.ProcessIdentity(701, 4000, ROOT.pid)
            self.masks[701] = mask


def authorization():
    return affinity.OwnedTree(OWNER, ROOT, (ROOT, CHILD))


class BirthFenceTests(unittest.TestCase):
    def test_exact_old_ppid_excluded_and_its_branch_never_opened(self):
        api = FakeAPI()
        api.deny_limited.add(OLD_DESCENDANT.pid)
        result = affinity.apply_owned_tree(authorization(), 19, dry_run=True, api=api)
        self.assertNotIn(OLD_DESCENDANT.pid, api.limited_calls)
        self.assertEqual({pid for pid, _ in api.open_calls}, {OWNER.pid, ROOT.pid, CHILD.pid})
        self.assertFalse(api.set_calls)
        excluded = [item for item in result["candidate_evidence"] if item["status"] == "EXCLUDED"]
        self.assertTrue(excluded)
        self.assertTrue(all(item["pid"] == OLD.pid and item["reason"] == "stale_ppid_before_parent" and item["exact_filetime"] for item in excluded))

    def test_simulated_actual_mode_sets_verified_tree_only(self):
        api = FakeAPI()
        result = affinity.apply_owned_tree(authorization(), 19, dry_run=False, api=api)
        self.assertEqual(api.set_calls, [(ROOT.pid, 19), (CHILD.pid, 19)])
        self.assertEqual(result["set_calls"], 2)
        self.assertEqual(api.masks[OLD.pid], 63)
        self.assertEqual(api.masks[OLD_DESCENDANT.pid], 63)

    def test_unknown_candidate_birth_never_skipped(self):
        for pid in (OLD.pid, CHILD.pid):
            api = FakeAPI()
            api.deny_limited.add(pid)
            with self.assertRaises(affinity.OwnershipError) as caught:
                affinity.apply_owned_tree(authorization(), 19, dry_run=False, api=api)
            self.assertIn('"pid": ' + str(pid), str(caught.exception))
            self.assertIn('"ppid": ' + str(ROOT.pid), str(caught.exception))
            self.assertIn('"win32_error": 5', str(caught.exception))
            self.assertFalse(api.set_calls)
            self.assertFalse(api.open_calls)

    def test_genuine_child_handle_denied_fails_before_any_set(self):
        api = FakeAPI()
        api.deny_owned.add(CHILD.pid)
        with self.assertRaises(affinity.OwnershipError) as caught:
            affinity.apply_owned_tree(authorization(), 19, dry_run=False, api=api)
        self.assertIn('"pid": ' + str(CHILD.pid), str(caught.exception))
        self.assertIn("owned_handle_binding", str(caught.exception))
        self.assertFalse(api.set_calls)

    def test_each_parent_edge_is_fenced_not_just_root(self):
        api = FakeAPI()
        api.identities[601] = affinity.ProcessIdentity(601, 2500, CHILD.pid)
        result = affinity.apply_owned_tree(authorization(), 19, dry_run=True, api=api)
        witness = next(item for item in result["candidate_evidence"] if item["pid"] == 601)
        self.assertEqual(witness["status"], "EXCLUDED")
        self.assertGreater(witness["created_filetime_100ns"], ROOT.created_filetime_100ns)
        self.assertLess(witness["created_filetime_100ns"], CHILD.created_filetime_100ns)
        self.assertNotIn(601, [pid for pid, _ in api.open_calls])

    def test_pid_reuse_between_birth_query_and_owned_handle_rejected(self):
        api = FakeAPI()
        api.changed_handle_pid = CHILD.pid
        with self.assertRaises(affinity.OwnershipError):
            affinity.apply_owned_tree(authorization(), 19, dry_run=False, api=api)
        self.assertFalse(api.set_calls)

    def test_new_true_descendant_during_set_fails_and_rolls_back_owned_handles(self):
        api = FakeAPI()
        api.inject_on_set = True
        with self.assertRaises(affinity.OwnershipError):
            affinity.apply_owned_tree(authorization(), 19, dry_run=False, api=api)
        self.assertEqual(api.masks[ROOT.pid], 63)
        self.assertEqual(api.masks[CHILD.pid], 63)
        self.assertNotIn(701, [pid for pid, _ in api.set_calls])
        self.assertNotIn(OLD.pid, [pid for pid, _ in api.set_calls])

    def test_root_birth_or_parent_mismatch_fails_closed(self):
        for changed in (replace(ROOT, created_filetime_100ns=2001), replace(ROOT, parent_pid=999)):
            api = FakeAPI()
            api.identities[ROOT.pid] = changed
            with self.assertRaises(affinity.OwnershipError):
                affinity.apply_owned_tree(authorization(), 19, dry_run=False, api=api)
            self.assertFalse(api.set_calls)

    def test_limited_query_requests_only_limited_information(self):
        class Kernel:
            def __init__(self):
                self.rights, self.closed = [], []
            def OpenProcess(self, rights, inherit, pid):
                self.rights.append(rights)
                return 123
            def GetProcessTimes(self, handle, created, *unused):
                created._obj.dwLowDateTime = 4321
                created._obj.dwHighDateTime = 1
                return True
            def GetProcessId(self, handle):
                return 501
            def CloseHandle(self, handle):
                self.closed.append(handle)
        api = affinity.WindowsAPI.__new__(affinity.WindowsAPI)
        api.kernel = Kernel()
        identity = api.limited_identity(501, 201)
        self.assertEqual(identity.created_filetime_100ns, (1 << 32) + 4321)
        self.assertEqual(api.kernel.rights, [0x1000])
        self.assertEqual(api.kernel.closed, [123])

    def test_capture_failure_is_logged_before_authorization_exists(self):
        topology = {"pointer_bits": 64, "active_processor_groups": 1, "system_affinity_mask": 3,
                    "cores": [{"group": 0, "mask": 1 << i, "core_index": i, "smt_count": 1,
                               "efficiency_class": 0, "logical_processors": [i]} for i in range(2)]}
        plan = affinity.build_balanced_plan(topology)
        failed = affinity.OwnershipError("candidate unknown", {"pid": 999, "ppid": 30812, "win32_error": 5, "stage": "query_limited_creation"})
        folder_root = Path(__file__).resolve().parent
        with tempfile.TemporaryDirectory(prefix="affinity-v2-test-", dir=folder_root) as name:
            folder = Path(name).resolve()
            self.assertTrue(folder.is_relative_to(folder_root))
            with mock.patch.object(affinity, "WindowsAPI", return_value=SimpleNamespace(topology=lambda: topology)), mock.patch.object(affinity, "capture_owned_popen", side_effect=failed):
                hook = affinity.make_start_hook("disjoint", plan, affinity.digest(plan), affinity.file_sha(affinity.__file__),
                    expected_base_tool_sha256=affinity.file_sha(affinity.base.__file__), dry_run=False)
                with self.assertRaises(affinity.OwnershipError):
                    hook(SimpleNamespace(pid=30812), "reranker", SimpleNamespace(folder=folder, processes=[]))
            row = json.loads((folder / "affinity-receipts.jsonl").read_text(encoding="utf-8"))
            self.assertEqual(row["status"], "FAIL_CLOSED")
            self.assertEqual(row["failure_evidence"]["pid"], 999)
            self.assertEqual(row["failure_evidence"]["ppid"], 30812)
            self.assertIsNone(row["root"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
