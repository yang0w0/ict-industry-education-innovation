"""Pure/simulated dry-run tests; no application affinity is ever changed."""
from contextlib import contextmanager
from dataclasses import replace
import json
import os
from pathlib import Path
import struct
import sys
import unittest
from unittest import mock

sys.dont_write_bytecode = True
import affinity


def core_record(mask, efficiency, *, group=0):
    data = bytearray(48)
    struct.pack_into("<II", data, 0, 0, 48)
    struct.pack_into("<BB", data, 8, int(mask.bit_count() > 1), efficiency)
    struct.pack_into("<H", data, 30, 1)
    struct.pack_into("<QH", data, 32, mask, group)
    return bytes(data)


def topology():
    data = b"".join(core_record(mask, efficiency) for mask, efficiency in
                    [(3, 2), (12, 2), (16, 0), (32, 0)])
    return {"api": "GetLogicalProcessorInformationEx(RelationProcessorCore)",
            "pointer_bits": 64, "active_processor_groups": 1,
            "system_affinity_mask": 63, "cores": affinity.parse_core_records(data)}


OWNER = affinity.ProcessIdentity(101, 1000, 100)
ROOT = affinity.ProcessIdentity(201, 2000, OWNER.pid)
CHILD = affinity.ProcessIdentity(301, 3000, ROOT.pid)
GRANDCHILD = affinity.ProcessIdentity(401, 4000, CHILD.pid)
FOREIGN = affinity.ProcessIdentity(501, 5000, OWNER.pid)


class FakeAPI:
    def __init__(self):
        self.identities = {item.pid: item for item in (OWNER, ROOT, CHILD, GRANDCHILD, FOREIGN)}
        self.opened_pids = []
        self.writable_requests = []
        self.closed_pids = []
        self.set_calls = []

    def process_snapshot(self):
        return {pid: item.parent_pid for pid, item in self.identities.items()}

    @contextmanager
    def opened(self, pid, writable=False):
        self.opened_pids.append(pid)
        self.writable_requests.append(writable)
        if pid not in self.identities:
            raise affinity.AffinityError("fake missing PID")
        try:
            yield pid
        finally:
            self.closed_pids.append(pid)

    def handle_identity(self, handle, parent_pid):
        item = self.identities[handle]
        return replace(item, parent_pid=parent_pid)

    def affinity(self, handle):
        return 63, 63

    def set_affinity(self, handle, mask):
        self.set_calls.append((handle, mask))
        raise AssertionError("dry-run must never invoke SetProcessAffinityMask, even on fake targets")


def authorization():
    return affinity.OwnedTree(OWNER, ROOT, (ROOT, CHILD, GRANDCHILD))


class TopologyTests(unittest.TestCase):
    def test_physical_core_smt_efficiency_parsing(self):
        cores = topology()["cores"]
        self.assertEqual([c["smt_count"] for c in cores], [2, 2, 1, 1])
        self.assertEqual([c["efficiency_class"] for c in cores], [2, 2, 0, 0])
        self.assertEqual(cores[0]["logical_processors"], [0, 1])

    def test_new_relative_fields_do_not_shift_group_count(self):
        record = bytearray(core_record(3, 1))
        struct.pack_into("<HH", record, 10, 600, 200)
        self.assertEqual(affinity.parse_core_records(record)[0]["mask"], 3)

    def test_balanced_classes_and_whole_smt_pairs(self):
        source = topology()
        plan = affinity.build_balanced_plan(source)
        a, b = plan["groups"]["A"], plan["groups"]["B"]
        self.assertEqual(a["classes"], b["classes"])
        self.assertEqual(a["physical_cores"], b["physical_cores"])
        self.assertEqual(a["logical_processors"], b["logical_processors"])
        self.assertEqual(a["mask"] | b["mask"], source["system_affinity_mask"])
        self.assertEqual(a["mask"] & b["mask"], 0)
        for core in source["cores"]:
            self.assertIn(a["mask"] & core["mask"], (0, core["mask"]))
            self.assertIn(b["mask"] & core["mask"], (0, core["mask"]))
        self.assertFalse(plan["exclusive_host_cpu_claim"])

    def test_no_fixed_cpu_count_or_core_type(self):
        for masks in [(1, 2), (3, 12, 48, 192), (1, 2, 4, 8, 16, 32)]:
            cores = affinity.parse_core_records(b"".join(core_record(mask, 7) for mask in masks))
            union = sum(masks)
            source = {"pointer_bits": 64, "active_processor_groups": 1, "system_affinity_mask": union, "cores": cores}
            plan = affinity.build_balanced_plan(source)
            self.assertEqual(plan["groups"]["A"]["physical_cores"], len(masks) // 2)

    def test_odd_efficiency_class_fails_closed(self):
        source = topology()
        source["cores"][0]["efficiency_class"] = 3
        with self.assertRaisesRegex(affinity.AffinityError, "cannot balance"):
            affinity.build_balanced_plan(source)

    def test_odd_smt_signature_fails_closed(self):
        cores = affinity.parse_core_records(core_record(3, 0) + core_record(4, 0) + core_record(8, 0))
        with self.assertRaisesRegex(affinity.AffinityError, "cannot balance"):
            affinity.build_balanced_plan({"pointer_bits": 64, "active_processor_groups": 1,
                                          "system_affinity_mask": 15, "cores": cores})

    def test_wow64_multigroup_overlap_and_partial_topology_refused(self):
        for change in ({"pointer_bits": 32}, {"active_processor_groups": 2}, {"system_affinity_mask": 31}):
            source = topology()
            source.update(change)
            with self.assertRaises(affinity.AffinityError):
                affinity.build_balanced_plan(source)
        source = topology()
        source["cores"][1]["mask"] = source["cores"][0]["mask"]
        with self.assertRaises(affinity.AffinityError):
            affinity.build_balanced_plan(source)

    def test_truncated_zero_and_unsupported_core_records_refused(self):
        for data in (b"x", b"\0" * 8, core_record(3, 1)[:-1], core_record(0, 1)):
            with self.assertRaises(affinity.AffinityError):
                affinity.parse_core_records(data)
        record = bytearray(core_record(3, 1))
        record[8] = 0
        with self.assertRaises(affinity.AffinityError):
            affinity.parse_core_records(record)

    def test_profiles_have_equal_role_budgets(self):
        plan = affinity.build_balanced_plan(topology())
        for role in affinity.SEMANTIC_ROLES | affinity.GATEWAY_ROLES:
            shared = affinity.target_group("shared", role)
            separate = affinity.target_group("disjoint", role)
            self.assertEqual(shared, "A")
            self.assertEqual(separate, "A" if role in affinity.SEMANTIC_ROLES else "B")
            self.assertEqual(plan["groups"][shared]["classes"], plan["groups"][separate]["classes"])
        for profile, role in (("auto", "gateway"), ("shared", "unrelated-app")):
            with self.assertRaises(affinity.AffinityError):
                affinity.target_group(profile, role)


class OwnershipDryRunTests(unittest.TestCase):
    def test_dry_run_owned_tree_never_opens_set_rights_or_foreign_process(self):
        api = FakeAPI()
        result = affinity.apply_owned_tree(authorization(), 19, dry_run=True, api=api)
        self.assertEqual(result["set_calls"], 0)
        self.assertEqual(api.set_calls, [])
        self.assertFalse(any(api.writable_requests))
        self.assertNotIn(FOREIGN.pid, api.opened_pids)
        self.assertEqual(set(api.opened_pids), {OWNER.pid, ROOT.pid, CHILD.pid, GRANDCHILD.pid})
        self.assertEqual(sorted(api.opened_pids), sorted(api.closed_pids))
        self.assertTrue(all(row["actual_after_mask"] is None for row in result["members"]))

    def test_unverified_pid_or_missing_tree_is_rejected(self):
        api = FakeAPI()
        for invalid in (ROOT.pid, {"pid": ROOT.pid}, None):
            with self.assertRaises(affinity.AffinityError):
                affinity.apply_owned_tree(invalid, 19, dry_run=True, api=api)
        self.assertFalse(api.opened_pids)
        self.assertFalse(api.set_calls)

    def test_pid_reuse_exact_creation_time_rejected(self):
        for identity in (OWNER, ROOT, CHILD):
            api = FakeAPI()
            api.identities[identity.pid] = replace(identity, created_filetime_100ns=identity.created_filetime_100ns + 1)
            with self.assertRaisesRegex(affinity.AffinityError, "FILETIME mismatch"):
                affinity.apply_owned_tree(authorization(), 19, dry_run=True, api=api)
            self.assertFalse(api.set_calls)

    def test_reparenting_and_foreign_member_fail_closed(self):
        api = FakeAPI()
        api.identities[CHILD.pid] = replace(CHILD, parent_pid=FOREIGN.pid)
        with self.assertRaises(affinity.AffinityError):
            affinity.apply_owned_tree(authorization(), 19, dry_run=True, api=api)
        injected = replace(authorization(), members=authorization().members + (FOREIGN,))
        with self.assertRaises(affinity.AffinityError):
            affinity.apply_owned_tree(injected, 19, dry_run=True, api=FakeAPI())

    def test_unlisted_descendant_is_not_silently_modified(self):
        api = FakeAPI()
        api.identities[601] = affinity.ProcessIdentity(601, 6000, ROOT.pid)
        with self.assertRaisesRegex(affinity.AffinityError, "descendants changed"):
            affinity.apply_owned_tree(authorization(), 19, dry_run=True, api=api)
        self.assertFalse(api.opened_pids)

    def test_child_before_parent_and_runner_target_are_rejected(self):
        api = FakeAPI()
        wrong = replace(CHILD, created_filetime_100ns=ROOT.created_filetime_100ns - 1)
        api.identities[CHILD.pid] = wrong
        tree = replace(authorization(), members=(ROOT, wrong, GRANDCHILD))
        with self.assertRaisesRegex(affinity.AffinityError, "predates"):
            affinity.apply_owned_tree(tree, 19, dry_run=True, api=api)
        with self.assertRaises(affinity.AffinityError):
            affinity.apply_owned_tree(replace(authorization(), members=authorization().members + (OWNER,)), 19, dry_run=True, api=FakeAPI())

    def test_zero_outside_and_oversize_masks_are_rejected(self):
        for mask in (0, 64, 1 << 64, -1):
            api = FakeAPI()
            with self.assertRaises(affinity.AffinityError):
                affinity.apply_owned_tree(authorization(), mask, dry_run=True, api=api)
            self.assertFalse(api.set_calls)

    def test_popen_must_be_registered_real_object(self):
        with self.assertRaisesRegex(affinity.AffinityError, "registered real Popen"):
            affinity.capture_owned_popen(object(), [], FakeAPI())

    def test_arm_triple_identity_args_and_role_are_bound(self):
        # Construct a mock Popen value without invoking Popen/CreateProcess.
        process = affinity.subprocess.Popen.__new__(affinity.subprocess.Popen)
        process._child_created = False
        process.args = ["synthetic-unit-process", "--test"]
        records = [("embedding", process, list(process.args))]
        self.assertIs(affinity.registered_popen_record(process, records, "embedding")[1], process)
        for wrong in ([process], [("embedding", process, ["changed"])], records + records):
            with self.assertRaises(affinity.AffinityError):
                affinity.registered_popen_record(process, wrong, "embedding")
        with self.assertRaises(affinity.AffinityError):
            affinity.registered_popen_record(process, records, "gateway")

    @unittest.skipUnless(os.name == "nt", "read-only Windows API wrapper check")
    def test_live_self_probe_has_no_setter(self):
        with mock.patch.object(affinity.WindowsAPI, "set_affinity", side_effect=AssertionError("setter forbidden")):
            observed = affinity.read_only_self_probe(affinity.WindowsAPI())
        self.assertEqual(observed["pid"], os.getpid())
        self.assertGreater(observed["created_filetime_100ns"], 0)
        self.assertFalse(observed["process_affinity_changed"])

    def test_plan_and_tool_sha_are_mandatory(self):
        plan = affinity.build_balanced_plan(topology())
        for plan_sha, tool_sha in (("wrong", affinity.file_sha(affinity.__file__)), (affinity.digest(plan), "wrong")):
            with self.assertRaisesRegex(affinity.AffinityError, "frozen"):
                affinity.make_start_hook("shared", plan, plan_sha, tool_sha)


def main():
    """Write a machine-readable test receipt, without launching any services."""
    suite = unittest.defaultTestLoader.loadTestsFromModule(sys.modules[__name__])
    result = unittest.TextTestRunner(verbosity=2).run(suite)
    receipt = {"schema": "routecache-affinity-dry-run-tests-v1", "at_utc": affinity.utc_now(),
               "tests_run": result.testsRun, "failures": len(result.failures), "errors": len(result.errors),
               "skipped": len(result.skipped), "status": "PASS" if result.wasSuccessful() else "FAIL",
               "actual_application_affinity_set_calls": 0, "service_or_benchmark_started": False}
    (Path(__file__).parent / "unit-test.json").write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8")
    return 0 if result.wasSuccessful() else 1


if __name__ == "__main__":
    raise SystemExit(main())
